"""회전과 반복 집계를 팀 기본 환경에서 확인한다.

py -3.12 -m experiments.10.노지연.verify_week10 --input-dir C:/영상 --model C:/모델.task
새 세로 영상은 --deep, --shallow로 각각 지정한다.
"""

import argparse
import csv
from importlib import import_module
from pathlib import Path

import cv2
import numpy as np

from src.adapters.pose.pose_landmarker import iter_video_landmarks
from src.adapters.video.camera import Camera
from src.domain.repetition.count_reps import count_reps


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
week09 = import_module("experiments.09.윤재이.run_analyze_squat")


def verify_rotation(path: Path) -> None:
    original = Camera(path)
    try:
        original.open("원본")
        frame = original.read()
        assert frame is not None
        assert frame.image.shape == (720, 1280, 3)
        for angle, turns in ((90, -1), (-90, 1)):
            camera = Camera(path, rotation=angle)
            try:
                camera.open("회전")
                rotated = camera.read()
                assert rotated is not None and rotated.time_ms == frame.time_ms == 0
                assert rotated.image.shape == (1280, 720, 3)
                np.testing.assert_array_equal(rotated.image, np.rot90(frame.image, turns))
            finally:
                camera.close()
    finally:
        original.close()


def verify_landscape() -> list[list]:
    rows = []
    for name, expected in (("01_normal", 4), ("02_shallow", 5), ("03_occluded", 3)):
        landmarks = week09.read_landmarks(week09.OUTPUTS / f"{name}_pose.csv")
        count = sum(r.complete for r in count_reps(landmarks))
        assert count == expected, (name, count)
        rows.append([name, "6주차 가로 영상 좌표 CSV", expected, count, "", "기대 횟수와 일치"])
    return rows


def verify_l09() -> list:
    landmarks = week09.read_landmarks(ROOT / "experiments/10/오윤식/outputs/l09_pose.csv")
    with (ROOT / "experiments/09/서준영/l09_retake_result.csv").open(
        encoding="utf-8-sig", newline="",
    ) as handle:
        ranges = [(int(row["반복 시작(ms)"]), int(row["반복 끝(ms)"]))
                  for row in csv.DictReader(handle)]
    completed = [r for r in count_reps(landmarks) if r.complete]
    matches = sum(any(start <= r.bottom_ms <= end for r in completed) for start, end in ranges)
    extra_bottoms = [r.bottom_ms for r in completed
                     if not any(start <= r.bottom_ms <= end for start, end in ranges)]
    detail = f"구간 일치 {matches}/{len(ranges)}, 구간 밖 최저점(ms): {extra_bottoms}"
    print(f"L09: {len(completed)}회, {detail}")
    return ["L09 재촬영", "오윤식의 세로 영상 좌표 CSV", len(ranges), len(completed), matches, detail]


def verify_portrait(model: Path, label: str, path: Path | None) -> list:
    if path is None:
        return [label, "", 5, "", "", "영상 미제공으로 확인하지 않음"]
    capture = cv2.VideoCapture(str(path))
    try:
        shape = (capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if shape != (720, 1280) or capture.get(cv2.CAP_PROP_FPS) != 30:
            raise ValueError(f"세로 영상이 720×1280·30fps가 아닙니다: {path}")
    finally:
        capture.release()
    landmarks = [point for frame in iter_video_landmarks(path, model) for point in frame]
    count = sum(r.complete for r in count_reps(landmarks))
    with (HERE / f"{label}_pose.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["frame", "time_ms", "landmark", "x", "y", "z", "visibility"])
        writer.writerows((p.frame, p.time_ms, p.landmark, p.x, p.y, p.z, p.visibility)
                         for p in landmarks)
    return [label, path.name, 5, count, "", "새 세로 영상"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--deep", type=Path)
    parser.add_argument("--shallow", type=Path)
    args = parser.parse_args()
    verify_rotation(args.input_dir / "01_normal.mp4")
    rows = verify_landscape()
    rows.append(verify_l09())
    rows.append(verify_portrait(args.model, "세로_깊게", args.deep))
    rows.append(verify_portrait(args.model, "세로_얕게", args.shallow))
    with (HERE / "repetition_comparison.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["영상", "입력", "실제 횟수", "완료 인식 횟수", "구간 일치 횟수", "관찰"])
        writer.writerows(rows)


if __name__ == "__main__":
    main()
