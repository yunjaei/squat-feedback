"""연속 영상 장면의 평균 절대 픽셀 차이 분포와 후보 시각을 출력한다."""

import argparse
from pathlib import Path

import cv2
import numpy as np


# 임시값: L02 여섯 영상에서 중앙값보다 한 자릿수 이상 작은 차이.
CANDIDATE_LIMIT = 0.0100


def check_video(path: Path) -> None:
    capture = cv2.VideoCapture(str(path))
    differences = []
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        if not capture.isOpened() or not np.isfinite(fps) or fps <= 0:
            raise ValueError(f"영상 또는 fps를 읽을 수 없습니다: {path}")
        ok, previous = capture.read()
        if not ok:
            raise ValueError(f"첫 장면을 읽을 수 없습니다: {path}")
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            channels = cv2.mean(cv2.absdiff(frame, previous))[:3]
            differences.append(sum(channels) / 3)
            previous = frame
    finally:
        capture.release()

    if not differences:
        raise ValueError(f"비교하려면 장면이 두 개 이상 필요합니다: {path}")
    percentiles = np.percentile(differences, [0, 1, 5, 50, 95])
    candidates = [f"{round(index * 1000 / fps)}ms ({difference:.4f})"
                  for index, difference in enumerate(differences, 1)
                  if difference <= CANDIDATE_LIMIT]
    print(f"{path.name} · {fps:g}fps · 비교 {len(differences)}쌍")
    print("최솟값 / 하위 1% / 하위 5% / 중앙값 / 하위 95%")
    print(" / ".join(f"{value:.4f}" for value in percentiles))
    print(f"평균 차이 {CANDIDATE_LIMIT:.4f} 이하 후보 {len(candidates)}쌍")
    print(", ".join(candidates) or "없음")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("videos", nargs="+", type=Path, help="비교할 MP4 경로")
    args = parser.parse_args()
    for path in args.videos:
        check_video(path)


if __name__ == "__main__":
    main()
