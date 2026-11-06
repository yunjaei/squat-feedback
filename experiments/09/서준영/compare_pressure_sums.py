"""같은 압력 JSON에서 전체 합계와 실험용 뒤꿈치 셀 합계를 비교합니다."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from src.domain.models.pressure import PressureFrame
from src.domain.pressure.heel_lift import HeelLiftDetector
from src.domain.pressure.pressure_value import calculate_pressure_sum

BASELINE_MS = 2_000
LIFT_RATIO = 0.50  # 임시값: 들림 기준 비율
RECOVERY_RATIO = 0.80  # 임시값: 회복 기준 비율
VIDEO_FPS = 60
SYNC_DROP_RATIO = 0.90  # 임시 동기화값: 기준 합계보다 10% 낮아진 첫 프레임을 압력 하강 시점으로 봅니다.
DEFAULT_JSON = Path(__file__).with_name("pressure_trial.json")

# 실제 뒤꿈치가 닿는 칸 중 스쿼트 중 센서 미끄러짐을 고려해 중앙에 가깝게 고른 부분 영역입니다.
# 압력이 있는 모든 칸을 포함하는 방식이 아니므로 행 11은 이 선택 영역에서 제외했습니다.
# 0부터 세는 행 9-10, 열 0-4 (표시상 10–11행, 1–5열)입니다.
HEEL_CELLS = tuple((row, column) for row in (9, 10) for column in range(5))


def pressure_sum(frame: PressureFrame) -> int:
    """전체 압력 행렬의 원시값 합계를 반환합니다."""
    return calculate_pressure_sum(frame)


def heel_cell_sum(frame: PressureFrame) -> int:
    """뒤꿈치가 실제 닿는 비교 영역의 원시값 합계를 반환합니다."""
    return sum(frame.values[row * frame.columns + column] for row, column in HEEL_CELLS)


def run_detector(
    frames: tuple[PressureFrame, ...], score: Callable[[PressureFrame], int]
) -> tuple[float, list[int]]:
    """기준 구간으로 보정한 뒤 기존 들림 판정기의 감지 시각을 반환합니다."""
    baseline_scores = [score(frame) for frame in frames if frame.time_ms < BASELINE_MS]
    if not baseline_scores:
        raise ValueError("처음 2초 안에 기준 압력 프레임이 없습니다.")

    detector = HeelLiftDetector(lift_ratio=LIFT_RATIO, recovery_ratio=RECOVERY_RATIO)
    baseline = detector.calibrate(baseline_scores)
    events = [
        frame.time_ms
        for frame in frames
        if frame.time_ms >= BASELINE_MS and detector.update(score(frame))
    ]
    return baseline, events


def parse_timecode(value: str, fps: int) -> int:
    """시:분:초:프레임 표기를 영상 시작 기준 밀리초로 변환합니다."""
    parts = value.split(":")
    if len(parts) != 4:
        raise ValueError("시각은 시:분:초:프레임 형식이어야 합니다.")
    hours, minutes, seconds, frame = (int(part) for part in parts)
    if fps <= 0 or not 0 <= frame < fps:
        raise ValueError("프레임 번호는 0부터 FPS보다 작아야 합니다.")
    total_frames = ((hours * 60 + minutes) * 60 + seconds) * fps + frame
    return round(total_frames * 1_000 / fps)


def format_timecode(time_ms: int, fps: int) -> str:
    """영상 시작 기준 밀리초를 가장 가까운 프레임의 시:분:초:프레임으로 바꿉니다."""
    total_frames = round(time_ms * fps / 1_000)
    frames_per_hour = 60 * 60 * fps
    hours, remainder = divmod(total_frames, frames_per_hour)
    frames_per_minute = 60 * fps
    minutes, remainder = divmod(remainder, frames_per_minute)
    seconds, frame = divmod(remainder, fps)
    return f"{hours}:{minutes:02}:{seconds:02}:{frame:02}"


def load_frames(path: Path) -> tuple[PressureFrame, ...]:
    """압력 JSON을 읽고 시간 순서와 프레임 자료형을 확인합니다."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or not payload:
        raise ValueError("JSON 최상위 값은 비어 있지 않은 압력 프레임 배열이어야 합니다.")
    frames = tuple(PressureFrame.from_dict(record) for record in payload)
    if any(left.time_ms > right.time_ms for left, right in zip(frames, frames[1:])):
        raise ValueError("압력 프레임의 time_ms는 오름차순이어야 합니다.")
    if any(row >= frame.rows or column >= frame.columns for frame in frames for row, column in HEEL_CELLS):
        raise ValueError("뒤꿈치 비교 셀이 압력 행렬 범위를 벗어났습니다.")
    return frames


def main() -> None:
    parser = argparse.ArgumentParser(description="압력 합계 기준별 들림 판정 비교")
    parser.add_argument("json_file", nargs="?", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--heel-onset", default="0:00:12:56", help="영상에서 표시한 시작 동작의 뒤꿈치 들림 시작")
    parser.add_argument("--video-fps", type=int, default=VIDEO_FPS)
    args = parser.parse_args()

    frames = load_frames(args.json_file)
    full_baseline, full_events = run_detector(frames, pressure_sum)
    heel_baseline, heel_events = run_detector(frames, heel_cell_sum)

    sync_frames = [frame for frame in frames if frame.time_ms >= BASELINE_MS]
    sync_frame = next(
        (frame for frame in sync_frames if pressure_sum(frame) <= full_baseline * SYNC_DROP_RATIO),
        None,
    )
    if sync_frame is None:
        raise ValueError("기준 합계보다 10% 낮아진 압력 프레임을 찾지 못했습니다.")

    video_sync_ms = parse_timecode(args.heel_onset, args.video_fps)
    video_offset_ms = video_sync_ms - sync_frame.time_ms
    print(f"JSON: {args.json_file}")
    print(f"영상 동기 기준: 뒤꿈치 들림 시작 {args.heel_onset} ({video_sync_ms}ms)")
    print(
        f"압력 하강 기준: 전체 합계가 기준 평균의 {SYNC_DROP_RATIO:.0%} 이하가 된 "
        f"첫 프레임 {sync_frame.time_ms}ms (합계 {pressure_sum(sync_frame)})"
    )
    print(f"압력 시각을 영상 시각에 더할 값: {video_offset_ms}ms")
    print(f"판정 임시값: 들림 {LIFT_RATIO:.0%}, 회복 {RECOVERY_RATIO:.0%}")
    print(f"뒤꿈치 접촉 셀(0부터 셈): 행 9-10, 열 0-4")

    for name, baseline, events in (
        ("센서 전체 합계", full_baseline, full_events),
        ("뒤꿈치 접촉 영역 합계", heel_baseline, heel_events),
    ):
        mapped = [event + video_offset_ms for event in events]
        mapped_timecodes = [format_timecode(value, args.video_fps) for value in mapped]
        print(f"{name}: 기준 평균 {baseline:.1f}; 감지 {len(events)}회")
        print("  압력 JSON time_ms: " + (", ".join(map(str, events)) or "없음"))
        print("  영상 시각: " + (", ".join(mapped_timecodes) or "없음"))
        if events:
            print(f"  첫 감지와 영상 동기 동작 차이: {mapped[0] - video_sync_ms}ms")


if __name__ == "__main__":
    main()
