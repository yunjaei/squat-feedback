"""조정용 영상의 좌표와 입력 식별 정보를 저장한다. 채점용 영상을 넣지 않는다."""

import argparse
import csv
import hashlib
import json
import os
import platform
from dataclasses import asdict, fields
from pathlib import Path

import cv2
import mediapipe

from src.adapters.pose.pose_landmarker import iter_video_landmarks
from src.domain.models.pose import PoseLandmark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    video, model, output = args.video.resolve(), args.model.resolve(), args.output.resolve()
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise RuntimeError("조정용 영상 파일을 열 수 없습니다.")
    width, height, fps, reported = [capture.get(key) for key in
        (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT,
         cv2.CAP_PROP_FPS, cv2.CAP_PROP_FRAME_COUNT)]
    times = []
    try:
        while capture.grab():
            times.append(capture.get(cv2.CAP_PROP_POS_MSEC))
    finally:
        capture.release()
    if not times or times[0] != 0 or any(a >= b for a, b in zip(times, times[1:])):
        raise RuntimeError("영상 프레임 시각이 0부터 증가하는지 확인해야 합니다.")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    previous_directory = Path.cwd()
    processed = detected = rows = 0
    try:
        # Windows MediaPipe 로더에는 한글 절대 경로 대신 모델 파일 이름을 전달한다.
        os.chdir(model.parent)
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=[field.name for field in fields(PoseLandmark)])
            writer.writeheader()
            for index, points in enumerate(iter_video_landmarks(video, model.name)):
                if points[0].frame != index or index >= len(times):
                    raise RuntimeError("영상과 좌표의 프레임 번호가 다릅니다.")
                for point in points:
                    row = asdict(point)
                    row["time_ms"] = round(times[index])
                    writer.writerow(row)
                processed += 1
                detected += len(points) == 33
                rows += len(points)
    finally:
        os.chdir(previous_directory)
    if processed != len(times):
        raise RuntimeError("영상과 좌표의 디코딩 프레임 수가 다릅니다.")
    temporary.replace(output)
    metadata = {
        "python": platform.python_version(), "mediapipe": mediapipe.__version__,
        "opencv": cv2.__version__, "video": video.name,
        "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
        "model": model.name, "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
        "width": int(width), "height": int(height), "reported_fps": fps,
        "reported_frames": int(reported), "decoded_frames": processed,
        "detected_frames": detected, "csv_rows": rows, "last_time_ms": round(times[-1]),
        "inference_clock": "iter_video_landmarks의 평균 fps 시각",
        "csv_clock": "디코더 영상 시각을 정수 ms로 반올림",
        "max_difference_from_average_fps_ms": max(abs(t - i * 1000 / fps) for i, t in enumerate(times)),
    }
    output.with_name(output.stem + "_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
