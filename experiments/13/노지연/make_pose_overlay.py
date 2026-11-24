"""저장 영상에 가까운 쪽 관절선과 완료 횟수를 덧그린다."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from src.adapters.pose.pose_landmarker import SavedVideoPoseReader
from src.application.usecases.preview import build_preview
from src.domain.repetition.count_reps import count_reps


SKELETON_COLOR = (94, 197, 34)  # BGR, 촬영 화면의 #22c55e
JOINT_COLOR = (22, 115, 249)  # BGR, 촬영 화면의 #f97316
TEXT_COLOR = (31, 41, 55)
TEXT_BACKGROUND = (255, 255, 255)


def _draw_overlay(image, frame, time_ms, rows, completed_count, side, font):
    """촬영 화면과 같은 가까운 쪽 관절·연결선을 그리고 완료 횟수를 표시한다."""
    preview = build_preview(frame, time_ms, image, rows, side)
    points = {
        point.landmark: (round(point.x * preview.width), round(point.y * preview.height))
        for point in preview.points
    }
    for start, end in preview.connections:
        if start in points and end in points:
            cv2.line(
                image, points[start], points[end], SKELETON_COLOR,
                max(2, preview.width // 240), cv2.LINE_AA,
            )
    for point in points.values():
        cv2.circle(
            image, point, max(3, preview.width // 120), JOINT_COLOR, -1, cv2.LINE_AA,
        )

    text = f"완료 횟수: {completed_count}회"
    margin = max(12, preview.width // 60)
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    pillow = Image.fromarray(rgb)
    drawer = ImageDraw.Draw(pillow)
    bounds = drawer.textbbox((margin, margin), text, font=font)
    drawer.rectangle(
        (margin - 8, margin - 8, bounds[2] + 8, bounds[3] + 8),
        fill=TEXT_BACKGROUND,
    )
    drawer.text((margin, margin), text, font=font, fill=TEXT_COLOR)
    image[:] = cv2.cvtColor(np.asarray(pillow), cv2.COLOR_RGB2BGR)


def make_overlay(video_path, model_path, output_path, side, font_path):
    """분석하기와 같은 자세 인식·반복 인식 결과로 관절 선 영상을 만든다."""
    poses = SavedVideoPoseReader(model_path).read(str(video_path))
    repetitions = count_reps(poses.landmarks, source="final", side=side)
    completed_end_times = sorted(
        repetition.end_ms
        for repetition in repetitions
        if repetition.complete and repetition.end_ms is not None
    )
    rows_by_frame = defaultdict(list)
    for point in poses.landmarks:
        rows_by_frame[point.frame].append(point)

    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise OSError(f"영상을 열 수 없습니다: {video_path}")
    fps = capture.get(cv2.CAP_PROP_FPS)
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if fps <= 0 or width != poses.width or height != poses.height:
        capture.release()
        raise OSError(f"영상 속성 확인 실패: {video_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(output_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    if not writer.isOpened():
        capture.release()
        raise OSError(f"출력 영상을 만들 수 없습니다: {output_path}")
    if not font_path.is_file():
        capture.release()
        writer.release()
        raise FileNotFoundError(f"한글 글꼴을 찾을 수 없습니다: {font_path}")
    font = ImageFont.truetype(str(font_path), max(24, width // 20))

    try:
        frame = 0
        completed_count = 0
        while True:
            ok, image = capture.read()
            if not ok:
                break
            time_ms = round(frame * 1000 / fps)
            while (
                completed_count < len(completed_end_times)
                and completed_end_times[completed_count] <= time_ms
            ):
                completed_count += 1
            _draw_overlay(
                image,
                frame,
                time_ms,
                rows_by_frame[frame],
                completed_count,
                side,
                font,
            )
            writer.write(image)
            frame += 1
    finally:
        capture.release()
        writer.release()

    return repetitions, frame, fps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--side", choices=("left", "right"), default="left")
    parser.add_argument(
        "--font",
        type=Path,
        default=Path(r"C:\Windows\Fonts\malgun.ttf"),
        help="'완료 횟수' 한글을 그릴 TrueType 글꼴 경로",
    )
    args = parser.parse_args()

    repetitions, frame_count, fps = make_overlay(
        args.video, args.model, args.output, args.side, args.font,
    )
    complete = [repetition for repetition in repetitions if repetition.complete]
    print(f"입력: {args.video}")
    print(f"출력: {args.output}")
    print(f"장면: {frame_count}, fps: {fps:.3f}")
    print(f"완료 반복: {len(complete)}회")
    print(
        "구간(ms): "
        + "; ".join(
            f"{repetition.start_ms}~{repetition.end_ms}" for repetition in complete
        )
    )


if __name__ == "__main__":
    main()
