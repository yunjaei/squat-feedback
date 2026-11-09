"""가짜 카메라·실제 녹화 파일로 촬영→분석→결과 화면을 확인한다.

저장소 맨 위에서 실행:
    python experiments/10/장필규/run_capture_flow.py --scenario auto
    python experiments/10/장필규/run_capture_flow.py --scenario manual
    python experiments/10/장필규/run_capture_flow.py --scenario error

가짜 카메라는 6주차 좌표를 세로 장면으로 흘려보낸다. 영상은 임시 폴더에
실제로 기록하고, 저장된 영상 길이에 맞춰 같은 좌표를 분석한다.
"""

from __future__ import annotations

import argparse
import csv
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.adapters.video.recorder import Recorder
from src.application.policies.stop_policy import StopPolicy
from src.application.ports.analysis import SavedVideoPoses
from src.application.ports.capture import VideoFrame
from src.application.usecases.analyze_squat import AnalyzeSquat
from src.application.usecases.record_squat import RecordSquat
from src.domain.models.pose import PoseLandmark
from src.presentation.capture_screen import AnalysisWorker, CaptureWindow
from src.presentation.result_screen import ResultWindow


WIDTH, HEIGHT = 720, 1280  # 세로 미리보기(D38)
FPS = 30.0  # 임시값: 가짜 카메라와 녹화 파일의 재생률
FRAME_INTERVAL_MS = 33  # 임시값: 가짜 카메라의 장면 간격
POSE_PATH = ROOT / "experiments" / "06" / "노지연" / "outputs" / "02_shallow_pose.csv"
RESULT_PATH = Path(__file__).with_name("촬영_분석_결과.csv")


def _load_frames(path: Path) -> list[list[PoseLandmark]]:
    grouped: dict[int, list[PoseLandmark]] = defaultdict(list)
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            grouped[int(row["frame"])].append(
                PoseLandmark(
                    frame=int(row["frame"]),
                    time_ms=int(row["time_ms"]),
                    landmark=int(row["landmark"]) if row["landmark"] else None,
                    x=float(row["x"]) if row["x"] else None,
                    y=float(row["y"]) if row["y"] else None,
                    z=float(row["z"]) if row["z"] else None,
                    visibility=float(row["visibility"]) if row["visibility"] else None,
                )
            )
    frames = [grouped[number] for number in sorted(grouped)]
    if not frames:
        raise ValueError(f"좌표 장면이 없습니다: {path}")
    return frames


class FakeCamera:
    """6주차 좌표를 가짜 카메라 장면으로 바꾸어 천천히 전달한다."""

    def __init__(
        self,
        frames: list[list[PoseLandmark]],
        *,
        hold_at_end: bool = False,
        fail_open: bool = False,
    ) -> None:
        self._frames = frames
        self._hold_at_end = hold_at_end
        self._fail_open = fail_open
        self.landmarks_by_frame: dict[int, list[PoseLandmark]] = {}
        self._session_id = ""
        self._index = 0
        self._last_time_ms = 0

    def open(self, session_id: str) -> None:
        if self._fail_open:
            raise OSError("가짜 카메라 시작 실패")
        self._session_id = session_id
        self._index = 0
        self._last_time_ms = -FRAME_INTERVAL_MS

    def read(self) -> VideoFrame | None:
        if self._index < len(self._frames):
            source_rows = self._frames[self._index]
            time_ms = source_rows[0].time_ms
        elif self._hold_at_end:
            source_rows = self._frames[0]
            time_ms = self._last_time_ms + FRAME_INTERVAL_MS
        else:
            return None

        frame_number = self._index
        landmarks = [
            replace(row, frame=frame_number, time_ms=time_ms) for row in source_rows
        ]
        self.landmarks_by_frame[frame_number] = landmarks
        image = np.full((HEIGHT, WIDTH, 3), (38, 45, 55), dtype=np.uint8)
        cv2.putText(
            image,
            f"fake camera  {time_ms / 1000:05.2f}s",
            (24, 56),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (220, 220, 220),
            2,
            cv2.LINE_AA,
        )
        time.sleep(FRAME_INTERVAL_MS / 1000)
        self._index += 1
        self._last_time_ms = time_ms
        return VideoFrame(self._session_id, frame_number, time_ms, image)

    def close(self) -> None:
        pass


class FakePoseRecognizer:
    """가짜 카메라가 현재 장면에 보관한 좌표를 돌려준다."""

    def __init__(self, camera: FakeCamera) -> None:
        self._camera = camera

    def recognize(self, frame: VideoFrame) -> list[PoseLandmark] | None:
        return self._camera.landmarks_by_frame.get(frame.frame)


class RecordedCsvReader:
    """녹화된 실제 길이에 해당하는 6주차 좌표를 분석 결과로 돌려준다."""

    def __init__(self, frames: list[list[PoseLandmark]]) -> None:
        self._landmarks = [row for frame in frames for row in frame]

    def read(self, video_path: str) -> SavedVideoPoses:
        capture = cv2.VideoCapture(video_path)
        try:
            if not capture.isOpened():
                raise OSError(f"녹화 영상을 열 수 없습니다: {video_path}")
            fps = capture.get(cv2.CAP_PROP_FPS)
            frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
            if fps <= 0 or frame_count <= 0:
                raise OSError("녹화 영상의 길이를 확인할 수 없습니다.")
            duration_ms = round(frame_count * 1000 / fps)
        finally:
            capture.release()

        landmarks = [row for row in self._landmarks if row.time_ms <= duration_ms]
        return SavedVideoPoses(WIDTH, HEIGHT, landmarks)


def _video_duration_ms(path: str | None) -> int:
    if not path:
        return 0
    capture = cv2.VideoCapture(path)
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        return round(count * 1000 / fps) if fps > 0 else 0
    finally:
        capture.release()


def _save_result(scenario: str, values: dict, path: Path | None, output: Path) -> None:
    fields = (
        "scenario",
        "capture_state",
        "capture_rep_count",
        "capture_elapsed_ms",
        "analysis_state",
        "analysis_rep_count",
        "video_duration_ms",
        "message",
    )
    results: dict[str, dict[str, str]] = {}
    if output.is_file():
        with output.open("r", encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                if row.get("scenario") in {"auto", "manual", "error"}:
                    results[row["scenario"]] = row

    results[scenario] = {
        "scenario": scenario,
        "capture_state": values.get("capture_state", ""),
        "capture_rep_count": str(values.get("capture_rep_count", "")),
        "capture_elapsed_ms": str(values.get("capture_elapsed_ms", "")),
        "analysis_state": values.get("analysis_state", ""),
        "analysis_rep_count": str(values.get("analysis_rep_count", "")),
        "video_duration_ms": str(_video_duration_ms(path)),
        "message": values.get("message") or "",
    }
    with output.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for key in ("auto", "manual", "error"):
            if key in results:
                writer.writerow(results[key])


def main() -> int:
    parser = argparse.ArgumentParser(description="촬영→분석→결과 화면 시연")
    parser.add_argument(
        "--scenario",
        choices=("auto", "manual", "error"),
        default="auto",
        help="auto: 자동 종료, manual: 종료 버튼, error: 카메라 시작 실패",
    )
    args = parser.parse_args()

    frames = _load_frames(POSE_PATH)
    camera = FakeCamera(
        frames,
        hold_at_end=args.scenario == "manual",
        fail_open=args.scenario == "error",
    )
    recorder_dir = tempfile.TemporaryDirectory(prefix="squat-feedback-week10-")
    recorder = Recorder(recorder_dir.name, fps=FPS)
    if args.scenario == "auto":
        # 임시값: 자동 종료와 화면 전환을 빠르게 확인하려고 목표 횟수를 2회로 줄인다.
        policy = StopPolicy(target_reps=2, grace_ms=400)
    elif args.scenario == "manual":
        # 임시값: 종료 버튼을 시험하도록 자동 반복 종료를 늦춘다.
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
    analyze_squat = AnalyzeSquat(RecordedCsvReader(frames), side="left")

    app = QApplication([sys.argv[0]])
    capture_window = CaptureWindow(record_squat)
    result_windows: list[ResultWindow] = []
    analysis_workers: list[AnalysisWorker] = []
    terminal_capture: dict | None = None
    error_saved = False

    def on_progress(progress: dict) -> None:
        nonlocal terminal_capture, error_saved
        if progress["state"] == "error" and not error_saved:
            error_saved = True
            _save_result(
                args.scenario,
                {
                    "capture_state": "error",
                    "capture_rep_count": progress["rep_count"],
                    "capture_elapsed_ms": progress["elapsed_ms"],
                    "analysis_state": "not_started",
                    "analysis_rep_count": 0,
                    "message": progress.get("message"),
                },
                None,
                RESULT_PATH,
            )
        if progress["state"] == "analyzing":
            terminal_capture = progress

    def on_analysis_completed(report: dict, result_window: ResultWindow) -> None:
        progress = report["progress"]
        video_path = report.get("video_path")
        _save_result(
            args.scenario,
            {
                "capture_state": "analyzing",
                "capture_rep_count": terminal_capture["rep_count"] if terminal_capture else 0,
                "capture_elapsed_ms": terminal_capture["elapsed_ms"] if terminal_capture else 0,
                "analysis_state": progress["state"],
                "analysis_rep_count": progress["rep_count"],
                "message": (
                    terminal_capture.get("message") if terminal_capture else None
                ) or progress.get("message"),
            },
            video_path,
            RESULT_PATH,
        )
        if progress["state"] == "done" and video_path:
            result_window.set_analysis_result(
                report["assessments"],
                progress["rep_count"],
                progress["elapsed_ms"],
                video_path,
                progress.get("message"),
            )
        else:
            result_window.set_analysis_error(
                progress.get("message") or "분석 결과를 만들지 못했습니다."
            )

    def on_recording_finished(payload: tuple[dict, str | None]) -> None:
        progress, video_path = payload
        capture_window.hide()
        result_window = ResultWindow(
            {
                "state": "analyzing",
                "rep_count": progress["rep_count"],
                "elapsed_ms": progress["elapsed_ms"],
                "message": "영상을 분석하고 있습니다.",
            },
            [],
        )
        result_window.set_analysis_running(True)
        result_windows.append(result_window)
        result_window.show()
        if video_path is None:
            result_window.set_analysis_error("녹화 영상 경로가 없습니다.")
            return

        worker = AnalysisWorker(analyze_squat, video_path)
        worker.completed.connect(
            lambda report, window=result_window: on_analysis_completed(report, window)
        )
        analysis_workers.append(worker)
        worker.start()

    capture_window.progress_updated.connect(on_progress)
    capture_window.recording_finished.connect(on_recording_finished)
    capture_window.show()
    exit_code = app.exec()
    recorder_dir.cleanup()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
