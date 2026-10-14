"""6주차 자세 좌표 CSV에서 임시 반복 횟수를 계산한다."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path


VIDEO_NAMES = ("01_normal", "02_shallow", "03_occluded")
HIP_LANDMARKS = ("23", "24")
ENTER_Y = 0.60
EXIT_Y = 0.58
CONFIRM_FRAMES = 3


@dataclass(frozen=True)
class Sample:
    time_ms: int
    hip_y: float | None


def read_samples(path: Path) -> list[Sample]:
    """양쪽 엉덩이 관절이 모두 있는 프레임만 평균 높이를 만든다."""
    per_frame: dict[int, dict[str, tuple[int, float]]] = {}
    with path.open(encoding="utf-8-sig", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            if row["landmark"] not in HIP_LANDMARKS or not row["y"]:
                continue
            frame = int(row["frame"])
            per_frame.setdefault(frame, {})[row["landmark"]] = (
                int(row["time_ms"]), float(row["y"])
            )

    samples: list[Sample] = []
    for frame in sorted(per_frame):
        hips = per_frame[frame]
        if all(name in hips for name in HIP_LANDMARKS):
            time_ms = max(hips[name][0] for name in HIP_LANDMARKS)
            hip_y = sum(hips[name][1] for name in HIP_LANDMARKS) / 2
            samples.append(Sample(time_ms, hip_y))
        else:
            samples.append(Sample(0, None))
    return samples


def count_reps(samples: list[Sample]) -> list[int]:
    """내려감·올라옴을 임시 문턱값과 연속 프레임으로 확인한다.

    반환 시점은 올라옴 문턱을 3프레임 연속 통과해 반복을 확정한 프레임이다.
    """
    events: list[int] = []
    down_count = 0
    up_count = 0
    in_down_phase = False

    for sample in samples:
        if sample.hip_y is None:
            down_count = up_count = 0
            continue
        if not in_down_phase:
            down_count = down_count + 1 if sample.hip_y >= ENTER_Y else 0
            if down_count >= CONFIRM_FRAMES:
                in_down_phase = True
                up_count = 0
        else:
            up_count = up_count + 1 if sample.hip_y <= EXIT_Y else 0
            if up_count >= CONFIRM_FRAMES:
                events.append(sample.time_ms)
                in_down_phase = False
                down_count = 0
    return events


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "06" / "노지연" / "outputs",
        help="pose CSV가 있는 폴더",
    )
    args = parser.parse_args()

    print("영상, 프레임 수, 인식 횟수, 반복 확정 시점(ms)")
    for name in VIDEO_NAMES:
        path = args.input_dir / f"{name}_pose.csv"
        samples = read_samples(path)
        events = count_reps(samples)
        print(f"{name}, {len(samples)}, {len(events)}, {events}")


if __name__ == "__main__":
    main()
