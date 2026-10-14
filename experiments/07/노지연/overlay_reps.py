"""기존 관절 표시 영상에 반복 횟수를 덧씌운 시연 영상을 만든다."""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2

from count_reps import VIDEO_NAMES, count_reps, read_samples


def render_video(name: str, input_dir: Path, output_dir: Path) -> Path:
    source = input_dir / f"{name}_pose.mp4"
    csv_path = input_dir / f"{name}_pose.csv"
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"{name}_rep_demo.mp4"

    events = iter(count_reps(read_samples(csv_path)))
    next_event = next(events, None)
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise RuntimeError(f"관절 표시 영상을 열 수 없습니다: {source}")

    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(
        str(target), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        capture.release()
        raise RuntimeError(f"시연 영상을 만들 수 없습니다: {target}")

    frame_number = 0
    rep_count = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            time_ms = round(frame_number * 1000 / fps)
            while next_event is not None and next_event <= time_ms:
                rep_count += 1
                next_event = next(events, None)

            cv2.rectangle(frame, (16, 16), (310, 64), (25, 25, 25), -1)
            cv2.putText(
                frame,
                f"Reps: {rep_count}",
                (28, 50),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            writer.write(frame)
            frame_number += 1
    finally:
        capture.release()
        writer.release()
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "06" / "노지연" / "outputs",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path(__file__).parent / "outputs"
    )
    parser.add_argument("--videos", nargs="+", choices=VIDEO_NAMES, default=VIDEO_NAMES)
    args = parser.parse_args()

    for name in args.videos:
        print(render_video(name, args.input_dir, args.output_dir))


if __name__ == "__main__":
    main()
