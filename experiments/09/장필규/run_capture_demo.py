"""6주차 좌표 파일과 가짜 포트로 촬영 화면 흐름을 확인한다."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.application.policies.stop_policy import StopPolicy
from src.application.ports.capture import VideoFrame
from src.application.usecases.record_squat import RecordSquat
from src.domain.models.pose import PoseLandmark
from src.presentation.capture_screen import CaptureWindow
from src.presentation.result_screen import ResultWindow


SCENARIO_FILES = {
    "auto": "02_shallow_pose.csv",
    "manual": "02_shallow_pose.csv",
    "error": "03_occluded_pose.csv",
}
IDLE_FRAME_MS = 33  # 임시값: 수동 종료 시연에서 가짜 카메라가 이어지는 간격


def _optional_float(value: str) -> float | None:
    return None if value == "" else float(value)


def _load_pose_frames(path: Path) -> list[list[PoseLandmark]]:
    """좌표 CSV를 장면별 관절 행으로 읽는다."""
    grouped: dict[int, list[PoseLandmark]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            frame = int(row["frame"])
            grouped.setdefault(frame, []).append(
                PoseLandmark(
                    frame=frame,
                    time_ms=int(row["time_ms"]),
                    landmark=None if row["landmark"] == "" else int(row["landmark"]),
                    x=_optional_float(row["x"]),
                    y=_optional_float(row["y"]),
                    z=_optional_float(row["z"]),
                    visibility=_optional_float(row["visibility"]),
                )
            )
    if not grouped:
        raise ValueError(f"좌표 장면이 없습니다: {path}")
    return [grouped[index] for index in sorted(grouped)]


class FakeCamera:
    """CSV 좌표를 웹캠 장면처럼 돌려주는 가짜 카메라."""

    def __init__(
        self,
        frames: list[list[PoseLandmark]],
        *,
        hold_at_end: bool = False,
        fail_open: bool = False,
    ) -> None:
        self.frames = frames
        self.hold_at_end = hold_at_end
        self.fail_open = fail_open
        self.landmarks_by_frame: dict[int, list[PoseLandmark]] = {}
        self.frames_read = 0
        self._index = 0
        self._session_id = ""
        self._last_time_ms = 0
        self._image = np.zeros((2, 2, 3), dtype=np.uint8)

    def open(self, session_id: str) -> None:
        if self.fail_open:
            raise OSError("가짜 카메라 시작 실패")
        self._session_id = session_id
        self._index = 0
        self._last_time_ms = 0

    def read(self) -> VideoFrame | None:
        if self._index < len(self.frames):
            source_rows = self.frames[self._index]
            time_ms = source_rows[0].time_ms
        elif self.hold_at_end:
            source_rows = self.frames[0]
            time_ms = self._last_time_ms + IDLE_FRAME_MS
        else:
            return None

        frame_number = self._index
        landmarks = [
            replace(row, frame=frame_number, time_ms=time_ms)
            for row in source_rows
        ]
        self.landmarks_by_frame[frame_number] = landmarks
        self._last_time_ms = time_ms
        self._index += 1
        self.frames_read += 1
        return VideoFrame(
            session_id=self._session_id,
            frame=frame_number,
            time_ms=time_ms,
            image=self._image,
        )

    def close(self) -> None:
        pass


class FakePoseRecognizer:
    """가짜 카메라가 같은 장면에 보관한 좌표 행을 돌려준다."""

    def __init__(self, camera: FakeCamera) -> None:
        self.camera = camera

    def recognize(self, frame: VideoFrame) -> list[PoseLandmark] | None:
        return self.camera.landmarks_by_frame.get(frame.frame)


class FakeRecorder:
    """실제 파일을 쓰지 않고 기존 시험 영상 경로를 돌려준다."""

    def __init__(self, video_path: Path | None) -> None:
        self.video_path = video_path
        self.frames_written = 0

    def start(self, _session_id: str) -> None:
        self.frames_written = 0

    def write(self, _frame: VideoFrame) -> None:
        self.frames_written += 1

    def finish(self) -> str:
        return str(self.video_path) if self.video_path is not None else ""


def _save_result(
    scenario: str, progress: dict, camera: FakeCamera, output_path: Path
) -> None:
    fieldnames = ("scenario", "state", "rep_count", "elapsed_ms", "frames_read", "message")
    results: dict[str, dict[str, str]] = {}
    if output_path.exists():
        with output_path.open("r", encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                if row.get("scenario") in {"auto", "manual", "error"}:
                    results[row["scenario"]] = row

    results[scenario] = {
        "scenario": scenario,
        "state": progress["state"],
        "rep_count": str(progress["rep_count"]),
        "elapsed_ms": str(progress["elapsed_ms"]),
        "frames_read": str(camera.frames_read),
        "message": progress.get("message") or "",
    }

    with output_path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )
        writer.writeheader()
        for key in ("auto", "manual", "error"):
            if key in results:
                writer.writerow(results[key])


def main() -> int:
    parser = argparse.ArgumentParser(description="가짜 카메라로 촬영 화면 확인")
    parser.add_argument(
        "--scenario",
        choices=("auto", "manual", "error"),
        default="auto",
        help="auto: 자동 종료, manual: 종료 버튼, error: 카메라 열기 실패",
    )
    parser.add_argument("--video", type=Path, help="촬영 종료 후 결과 화면에서 재생할 시험 영상")
    args = parser.parse_args()
    if args.scenario != "error":
        if args.video is None:
            parser.error("auto/manual 시나리오는 --video에 시험 영상 경로를 넣어 주세요.")
        if not args.video.is_file():
            parser.error(f"시험 영상을 찾을 수 없습니다: {args.video}")

    coordinate_path = (
        ROOT / "experiments" / "06" / "노지연" / "outputs" / SCENARIO_FILES[args.scenario]
    )
    pose_frames = _load_pose_frames(coordinate_path)
    camera = FakeCamera(
        pose_frames,
        hold_at_end=args.scenario == "manual",
        fail_open=args.scenario == "error",
    )
    recorder = FakeRecorder(args.video)

    if args.scenario == "auto":
        # 임시값: 자동 종료를 빠르게 확인하려고 목표 횟수를 2회로 줄인다.
        policy = StopPolicy(target_reps=2, grace_ms=400)
    elif args.scenario == "manual":
        # 임시값: 버튼 종료를 시험하도록 자동 반복 종료를 늦춘다.
        policy = StopPolicy(target_reps=99, grace_ms=400)
    else:
        policy = StopPolicy()

    record_squat = RecordSquat(
        camera,
        recorder,
        FakePoseRecognizer(camera),
        policy=policy,
        side="left",
    )
    assessments_path = ROOT / "samples" / "assessment.json"
    with assessments_path.open("r", encoding="utf-8") as file:
        assessments = json.load(file)

    app = QApplication([sys.argv[0]])
    capture_window = CaptureWindow(record_squat)
    results_path = Path(__file__).with_name("촬영_결과.csv")
    result_windows: list[ResultWindow] = []
    logged_terminal_state: str | None = None

    def save_numeric_result(progress: dict) -> None:
        nonlocal logged_terminal_state
        state = progress["state"]
        if state == "recording":
            logged_terminal_state = None
        elif state in {"analyzing", "error"} and logged_terminal_state != state:
            _save_result(args.scenario, progress, camera, results_path)
            logged_terminal_state = state

    def show_assessment(payload: tuple[dict, str | None]) -> None:
        progress, video_path = payload
        capture_window.hide()
        result_window = ResultWindow(
            {
                "state": "done",
                "rep_count": progress["rep_count"],
                "elapsed_ms": progress["elapsed_ms"],
                "message": progress.get("message"),
            },
            assessments,
            video_path,
        )
        result_windows.append(result_window)
        result_window.show()

    capture_window.progress_updated.connect(save_numeric_result)
    capture_window.recording_finished.connect(show_assessment)
    capture_window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
