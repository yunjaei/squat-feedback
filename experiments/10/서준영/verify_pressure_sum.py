"""D40 합계 계산을 옮긴 뒤 기존 기준값·감지 시각이 유지되는지 확인합니다."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import runpy
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from src.domain.models.pressure import PressureFrame
from src.domain.pressure.heel_lift import HeelLiftDetector
from src.domain.pressure.pressure_value import calculate_pressure_sum

BASELINE_MS = 2_000
LIFT_RATIO = 0.50  # 임시값: 기존 들림 비율을 유지합니다.
RECOVERY_RATIO = 0.80  # 임시값: 기존 회복 비율을 유지합니다.
OLD_FOLDER = PROJECT_ROOT / "experiments" / "09" / "서준영"


def require(condition: bool, message: str) -> None:
    """최적화 실행에서도 검증 실패를 생략하지 않습니다."""
    if not condition:
        raise ValueError(message)


def load_frames(path: Path) -> tuple[PressureFrame, ...]:
    records = json.loads(path.read_text(encoding="utf-8"))
    frames = tuple(PressureFrame.from_dict(record) for record in records)
    require(bool(frames), "압력 기록이 비어 있습니다.")
    require(
        all(a.time_ms <= b.time_ms for a, b in zip(frames, frames[1:])),
        "압력 시각이 오름차순이 아닙니다.",
    )
    return frames


def replay(frames: tuple[PressureFrame, ...]) -> tuple[float, list[int]]:
    detector = HeelLiftDetector(lift_ratio=LIFT_RATIO, recovery_ratio=RECOVERY_RATIO)
    baseline = detector.calibrate(
        calculate_pressure_sum(frame) for frame in frames if frame.time_ms < BASELINE_MS
    )
    events = [
        frame.time_ms
        for frame in frames
        if frame.time_ms >= BASELINE_MS and detector.update(calculate_pressure_sum(frame))
    ]
    return baseline, events


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).with_name("pressure_sum_result.json")
    )
    args = parser.parse_args()
    paths = [OLD_FOLDER / "pressure_l09_retake.json", OLD_FOLDER / "pressure_trial.json"]
    before_hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    official = json.loads((OLD_FOLDER / "l09_retake_calculation.json").read_text(encoding="utf-8"))
    live = runpy.run_path(str(PROJECT_ROOT / "experiments" / "08" / "서준영" / "run_pressure_json.py"))
    comparison = runpy.run_path(str(OLD_FOLDER / "compare_pressure_sums.py"))

    # 가장자리 압력을 빼지 않고 16×10 이외의 행렬에도 전체 합계를 적용합니다.
    corner_frame = PressureFrame.from_matrix(0, [[3, 0, 5], [7, 0, 11]])
    require(calculate_pressure_sum(corner_frame) == 26, "가장자리 측정점이 합계에서 빠졌습니다.")
    results = []
    for path in paths:
        frames = load_frames(path)
        require(
            all(
                live["pressure_score"](frame) == comparison["pressure_sum"](frame)
                == calculate_pressure_sum(frame)
                for frame in frames
            ),
            "실행 스크립트의 전체 합계가 공통 계산과 다릅니다.",
        )
        baseline, events = replay(frames)
        if path.name == "pressure_l09_retake.json":
            require(baseline == official["baseline"] == 2348.5, "L09 기준값이 달라졌습니다.")
            require(events == official["sensor_events_json_ms"], "L09 감지 시각이 달라졌습니다.")
            require(sum(frame.time_ms < BASELINE_MS for frame in frames) == 8, "L09 기준 프레임 수가 다릅니다.")
        else:
            # 기존 표의 1927.0은 소수 첫째 자리 반올림 표기입니다.
            require(math.isclose(baseline, 1927.0238095238096), "기존 시험 전체 기준값이 달라졌습니다.")
            require(events == [8500, 18526, 25078], "기존 시험 전체 감지가 달라졌습니다.")
            area_baseline, area_events = comparison["run_detector"](frames, comparison["heel_cell_sum"])
            require(math.isclose(area_baseline, 477.14285714285717), "영역 기준값이 달라졌습니다.")
            require(area_events == [8500, 17994, 21598, 24859], "영역 감지가 달라졌습니다.")
        results.append({
            "입력": path.relative_to(PROJECT_ROOT).as_posix(),
            "프레임 수": len(frames),
            "기준 프레임 수": sum(frame.time_ms < BASELINE_MS for frame in frames),
            "기준값": baseline,
            "들림 문턱값": baseline * LIFT_RATIO,
            "회복 문턱값": baseline * RECOVERY_RATIO,
            "감지 시각_JSON_ms": events,
        })

    after_hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    require(before_hashes == after_hashes, "검증 중 원본 압력 JSON이 변경됐습니다.")
    report = {
        "합계 방법": "D40 전체 행렬 합계",
        "기준 구간_JSON_ms_시작포함_끝제외": [0, BASELINE_MS],
        "들림 비율_임시": LIFT_RATIO,
        "회복 비율_임시": RECOVERY_RATIO,
        "결과": results,
        "영역 기준값": area_baseline,
        "영역 감지 시각_JSON_ms": area_events,
        "입력_SHA256": before_hashes,
        "검증": {
            "기존 전체 합계 결과 일치": True,
            "기존 영역 합계 결과 일치": True,
            "두 실행 스크립트의 공통 계산 사용 결과 일치": True,
            "다른 크기 행렬의 가장자리 포함": True,
            "검증 전후 원본 JSON 유지": True,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("전체 합계·기준값·감지 시각과 기존 영역 결과가 모두 일치합니다.")


if __name__ == "__main__":
    main()
