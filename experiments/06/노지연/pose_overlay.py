"""시험 영상에 MediaPipe Pose Landmarker 관절을 표시하고 좌표 CSV를 저장한다."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cv2
import mediapipe as mp


VIDEO_NAMES = ("01_normal", "02_shallow", "03_occluded")
CSV_FIELDS = ("frame", "time_ms", "landmark", "x", "y", "z", "visibility")
VISIBILITY_DRAW_THRESHOLD = 0.2


def format_time(seconds: float) -> str:
    total_ms = round(seconds * 1000)
    return f"{total_ms // 60000:02d}:{(total_ms // 1000) % 60:02d}.{total_ms % 1000:03d}"


def process_video(video_path: Path, model_path: Path, output_dir: Path) -> dict:
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise RuntimeError(f"영상을 열 수 없습니다: {video_path}")

    fps = capture.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        fps = 30.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if width <= 0 or height <= 0:
        capture.release()
        raise RuntimeError(f"영상 크기를 확인할 수 없습니다: {video_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    video_output = output_dir / f"{video_path.stem}_pose.mp4"
    csv_output = output_dir / f"{video_path.stem}_pose.csv"
    writer = cv2.VideoWriter(
        str(video_output), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        capture.release()
        raise RuntimeError(f"출력 영상을 만들 수 없습니다: {video_output}")

    base_options = mp.tasks.BaseOptions(model_asset_path=str(model_path))
    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=base_options,
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_poses=1,
    )

    frame_count = 0
    detected_frames = 0
    missed_frames: list[int] = []
    connections = mp.tasks.vision.PoseLandmarksConnections.POSE_LANDMARKS

    try:
        with mp.tasks.vision.PoseLandmarker.create_from_options(options) as landmarker:
            with csv_output.open("w", newline="", encoding="utf-8-sig") as csv_file:
                rows = csv.writer(csv_file)
                rows.writerow(CSV_FIELDS)

                while True:
                    ok, frame = capture.read()
                    if not ok:
                        break

                    time_ms = round(frame_count * 1000 / fps)
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    result = landmarker.detect_for_video(image, time_ms)

                    if not result.pose_landmarks:
                        missed_frames.append(frame_count)
                        rows.writerow((frame_count, time_ms, "", "", "", "", ""))
                        cv2.putText(
                            frame,
                            "Person not detected",
                            (20, 36),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.8,
                            (0, 0, 255),
                            2,
                            cv2.LINE_AA,
                        )
                    else:
                        detected_frames += 1
                        landmarks = result.pose_landmarks[0]
                        for index, point in enumerate(landmarks):
                            rows.writerow(
                                (
                                    frame_count,
                                    time_ms,
                                    index,
                                    f"{point.x:.6f}",
                                    f"{point.y:.6f}",
                                    f"{point.z:.6f}",
                                    f"{point.visibility:.6f}",
                                )
                            )

                        for connection in connections:
                            start = landmarks[connection.start]
                            end = landmarks[connection.end]
                            if (
                                start.visibility >= VISIBILITY_DRAW_THRESHOLD
                                and end.visibility >= VISIBILITY_DRAW_THRESHOLD
                            ):
                                start_xy = (round(start.x * width), round(start.y * height))
                                end_xy = (round(end.x * width), round(end.y * height))
                                cv2.line(frame, start_xy, end_xy, (60, 220, 60), 2, cv2.LINE_AA)

                        for point in landmarks:
                            if point.visibility >= VISIBILITY_DRAW_THRESHOLD:
                                xy = (round(point.x * width), round(point.y * height))
                                cv2.circle(frame, xy, 4, (0, 80, 255), -1, cv2.LINE_AA)

                    writer.write(frame)
                    frame_count += 1
    finally:
        capture.release()
        writer.release()

    return {
        "source": video_path.name,
        "fps": fps,
        "width": width,
        "height": height,
        "frames": frame_count,
        "detected_frames": detected_frames,
        "missed_frames": missed_frames,
        "video": video_output,
        "csv": csv_output,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path.home() / "Downloads")
    parser.add_argument(
        "--model",
        type=Path,
        default=Path.home() / "Downloads" / "pose_landmarker_full.task",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path(__file__).parent / "outputs"
    )
    args = parser.parse_args()

    if not args.model.is_file():
        raise FileNotFoundError(f"모델 파일을 찾을 수 없습니다: {args.model}")

    print(f"MediaPipe {mp.__version__}")
    print(f"모델 파일: {args.model.name}")
    for name in VIDEO_NAMES:
        result = process_video(args.input_dir / f"{name}.mp4", args.model, args.output_dir)
        print(
            f"{result['source']}: {result['frames']} frames, "
            f"detected {result['detected_frames']}, missed {len(result['missed_frames'])}"
        )
        print(f"  영상: {result['video']}")
        print(f"  CSV: {result['csv']}")
        print(f"  크기: {result['width']}x{result['height']} @ {result['fps']:.3f} fps")
        if result["missed_frames"]:
            spans: list[tuple[int, int]] = []
            start = previous = result["missed_frames"][0]
            for frame in result["missed_frames"][1:]:
                if frame != previous + 1:
                    spans.append((start, previous))
                    start = frame
                previous = frame
            spans.append((start, previous))
            times = ", ".join(
                f"{format_time(start / result['fps'])}–{format_time(end / result['fps'])}"
                for start, end in spans
            )
            print(f"  사람 미검출 구간: {times}")


if __name__ == "__main__":
    main()
