"""팀 자세 인식 어댑터로 L09 좌표를 추출하고 영상 프레임 시각을 보존한다."""

import argparse
import csv
import os
import hashlib
import json
from dataclasses import asdict, fields
from pathlib import Path
import platform

import cv2
import mediapipe

from src.adapters.pose.pose_landmarker import iter_video_landmarks
from src.domain.models.pose import PoseLandmark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    video = args.video.resolve()
    model = args.model.resolve()
    folder = Path(__file__).resolve().parent / "outputs"
    folder.mkdir(exist_ok=True)
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise RuntimeError("L09 영상을 열 수 없습니다.")
    width, height, fps, reported_frames = (
        capture.get(key) for key in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT,
                                     cv2.CAP_PROP_FPS, cv2.CAP_PROP_FRAME_COUNT)
    )
    times = []
    try:
        while capture.grab():
            times.append(capture.get(cv2.CAP_PROP_POS_MSEC))
    finally:
        capture.release()
    if not times or times[0] != 0 or any(a >= b for a, b in zip(times, times[1:])):
        raise RuntimeError("영상 프레임 시각을 확인할 수 없습니다.")

    output = folder / "l09_pose.csv"
    temporary = output.with_suffix(".tmp")
    processed = detected = rows = 0
    original_directory = Path.cwd()
    try:
        # MediaPipe Windows 로더에는 한글 절대 경로 대신 모델 파일 이름을 전달한다.
        os.chdir(model.parent)
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=[field.name for field in fields(PoseLandmark)])
            writer.writeheader()
            for index, points in enumerate(iter_video_landmarks(video, model.name)):
                if points[0].frame != index or index >= len(times):
                    raise RuntimeError("좌표와 영상 프레임 번호가 일치하지 않습니다.")
                for point in points:
                    row = asdict(point)
                    row["time_ms"] = round(times[index])
                    writer.writerow(row)
                processed += 1
                detected += len(points) == 33
                rows += len(points)
    finally:
        os.chdir(original_directory)

    if processed != len(times):
        raise RuntimeError("좌표와 영상 프레임 수가 일치하지 않습니다.")
    temporary.replace(output)

    metadata = {
        "python": platform.python_version(), "mediapipe": mediapipe.__version__, "opencv": cv2.__version__,
        "video": video.name, "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
        "model": model.name, "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
        "width": int(width), "height": int(height), "reported_fps": fps,
        "reported_frames": int(reported_frames), "decoded_frames": processed,
        "detected_frames": detected, "undetected_frames": processed - detected, "csv_rows": rows,
        "last_time_ms": round(times[-1]),
        "max_difference_from_average_fps_ms": max(abs(t - i * 1000 / fps) for i, t in enumerate(times)),
        "inference_clock": "iter_video_landmarks의 평균 fps 기반 시각",
        "csv_clock": "영상 디코더의 프레임 시각을 정수 ms로 반올림",
    }
    summary = json.dumps(metadata, ensure_ascii=False, indent=2)
    (folder / "l09_pose_metadata.json").write_text(summary + "\n", encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
