"""촬영하기 UseCase를 웹캠 없이 가짜 카메라·녹화·자세 인식으로 돌려 보는 실행 스크립트.

저장소 맨 위 폴더에서: python experiments/08/윤재이/run_record_squat.py
6주차 좌표 파일의 장면을 하나씩 카메라 장면처럼 넘기고, 종료 방식별로 결과를 출력한다.
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from src.application.policies.stop_policy import StopPolicy
from src.application.ports.capture import VideoFrame
from src.application.usecases.record_squat import RecordSquat
from src.domain.models.pose import PoseLandmark
from src.domain.repetition.count_reps import count_reps

OUTPUTS = ROOT / "experiments" / "06" / "노지연" / "outputs"


def read_frames(path: Path) -> dict[int, list[PoseLandmark]]:
    """CSV를 장면 번호별 관절 행으로 읽는다. 빈 칸은 None(약속서 1절)."""
    frames: dict[int, list[PoseLandmark]] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            landmark = PoseLandmark(
                frame=int(row["frame"]), time_ms=int(row["time_ms"]),
                landmark=int(row["landmark"]) if row["landmark"] else None,
                **{name: float(row[name]) if row[name] else None
                   for name in ("x", "y", "z", "visibility")},
            )
            frames.setdefault(landmark.frame, []).append(landmark)
    return frames


class FakeCamera:
    """CSV의 장면을 순서대로 내보낸다. cut_at 장면에서 입력이 끊긴 것처럼 None을 돌려준다."""

    def __init__(self, frames, fail_open=False, cut_at=None):
        self._frames = frames
        self._fail_open = fail_open
        self._cut_at = cut_at
        self._order = iter(sorted(frames))
        self._session_id = None
        self.closed = False

    def open(self, session_id):
        if self._fail_open:
            raise OSError("가짜 카메라: 열 수 없음")
        self._session_id = session_id

    def read(self):
        number = next(self._order, None)
        if number is None or number == self._cut_at:
            return None
        return VideoFrame(self._session_id, number, self._frames[number][0].time_ms, image=None)

    def close(self):
        self.closed = True


class FakeRecorder:
    def __init__(self):
        self.written = 0

    def start(self, session_id):
        self.path = f"가짜/{session_id}.mp4"

    def write(self, frame):
        self.written += 1

    def finish(self):
        return self.path


class FakeRecognizer:
    def __init__(self, frames):
        self._frames = frames

    def recognize(self, frame):
        return self._frames[frame.frame]


def run(title, frames, policy=StopPolicy(), stop_after_ms=None, **camera_options):
    camera, recorder = FakeCamera(frames, **camera_options), FakeRecorder()
    usecase = RecordSquat(camera, recorder, FakeRecognizer(frames), policy)
    progress = usecase.start()
    while progress.state == "recording":
        if stop_after_ms is not None and progress.elapsed_ms >= stop_after_ms:
            usecase.request_stop()
        progress = usecase.step()
    print(f"[{title}] {progress.to_dict()}  기록한 장면 {recorder.written}개, "
          f"영상 {usecase.video_path}, 카메라 닫힘 {camera.closed}")
    return progress


def main():
    for name in ("01_normal", "02_shallow", "03_occluded"):
        frames = read_frames(OUTPUTS / f"{name}_pose.csv")
        final = [rep for rep in count_reps([r for rows in frames.values() for r in rows]) if rep.complete]
        last_ms = max(rows[0].time_ms for rows in frames.values())
        print(f"\n== {name}: 영상 길이 {last_ms}ms, 촬영 후 한 번에 센 완전한 반복 {len(final)}회")
        # 끝까지 다 보낸 뒤 사용자가 종료 버튼을 누르는 경우
        run("수동 종료(마지막 장면)", frames, stop_after_ms=last_ms)
        run("60초 제한을 10초로 줄여 시험", frames, policy=StopPolicy(time_limit_ms=10_000))
        # 03_occluded는 3번째 반복이 끝나고 여유 1초가 지나기 전에 영상이 끝나서 카메라 끊김(오류)으로 끝난다
        run("5회 기준을 3회로 줄여 시험", frames, policy=StopPolicy(target_reps=3))

    frames = read_frames(OUTPUTS / "02_shallow_pose.csv")
    print("\n== 02_shallow: 5회 자동 종료와 오류 경우")
    # 6주차 영상은 5번째 반복이 끝나고 0.5초 만에 끝나서, 여유 1초를 기다리는 동안 장면이 떨어진다
    run("5회 자동 종료(여유 1초)", frames)
    run("5회 자동 종료(여유 0.4초)", frames, policy=StopPolicy(grace_ms=400))
    run("카메라를 열지 못함", frames, fail_open=True)
    run("100번째 장면에서 카메라 끊김", frames, cut_at=100)


if __name__ == "__main__":
    main()
