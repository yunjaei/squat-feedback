"""실시간 속도로 영상 파일을 재생하며 촬영 중 자세 인식 시간을 잰다."""

import argparse
import csv
from pathlib import Path
from statistics import median
from time import perf_counter, sleep

import cv2

from src.adapters.pose.live_pose import PoseRecognizer
from src.adapters.video.recorder import Recorder
from src.application.policies.stop_policy import StopPolicy
from src.application.ports.capture import VideoFrame
from src.application.usecases.record_squat import RecordSquat


class RealtimeCamera:
    """소비자가 늦게 읽으면 지난 프레임을 건너뛰고 현재 프레임만 내보낸다."""

    def __init__(self, video_path: Path):
        self.video_path = video_path
        self.capture = None

    def open(self, session_id: str) -> None:
        self.capture = cv2.VideoCapture(str(self.video_path))
        self.fps = self.capture.get(cv2.CAP_PROP_FPS)
        self.frame_count = int(self.capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if not self.capture.isOpened() or self.fps <= 0 or self.frame_count < 2:
            self.close()
            raise OSError(f"시험 영상을 열 수 없습니다: {self.video_path}")
        self.session_id = session_id
        self.frame = -1
        self.started = None

    def read(self) -> VideoFrame | None:
        if self.frame >= self.frame_count - 1:
            return None
        if self.started is None:
            self.started = perf_counter()
        due = self.started + (self.frame + 1) / self.fps
        sleep(max(0, due - perf_counter()))
        target = max(self.frame + 1, int((perf_counter() - self.started) * self.fps))
        target = min(target, self.frame_count - 1)
        while self.frame < target:
            if not self.capture.grab():
                return None
            self.frame += 1
        ok, image = self.capture.retrieve()
        if not ok:
            return None
        return VideoFrame(self.session_id, self.frame, round(1000 * self.frame / self.fps), image)

    def close(self) -> None:
        if self.capture is not None:
            self.capture.release()
            self.capture = None


class TimedRecognizer:
    def __init__(self, recognizer: PoseRecognizer):
        self.recognizer = recognizer
        self.samples = []

    def recognize(self, frame: VideoFrame):
        start = perf_counter()
        landmarks = self.recognizer.recognize(frame)
        self.samples.append((perf_counter() - start) * 1000)
        return landmarks


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    args = parser.parse_args()
    output_dir = Path(__file__).resolve().parent
    camera = RealtimeCamera(args.video)
    camera.open("크기 확인")
    last_ms = round(1000 * (camera.frame_count - 1) / camera.fps)
    camera.close()
    recognizer = PoseRecognizer(args.model)
    timed = TimedRecognizer(recognizer)
    # 5회 자동 종료 대신 파일 끝까지 측정한다.
    policy = StopPolicy(target_reps=camera.frame_count, time_limit_ms=last_ms)
    capture = RecordSquat(camera, Recorder(output_dir / "outputs", fps=camera.fps), timed, policy)
    try:
        progress = capture.start()
        while progress.state == "recording":
            progress = capture.step()
    finally:
        camera.close()
        recognizer.close()
    if progress.state != "analyzing" or not timed.samples:
        raise RuntimeError(f"촬영을 마치지 못했습니다: {progress}")
    count = len(timed.samples)
    over = sum(ms > 33 for ms in timed.samples)
    row = [args.video.name, camera.frame_count, count, camera.frame_count - count,
           round(median(timed.samples), 3), round(100 * over / count, 2), progress.rep_count]
    with (output_dir / "live_pose_timing.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["영상", "입력 장면", "인식 장면", "지나간 장면", "중앙값(ms)", "33ms 초과(%)", "촬영 중 횟수"])
        writer.writerow(row)
    print(row)


if __name__ == "__main__":
    main()
