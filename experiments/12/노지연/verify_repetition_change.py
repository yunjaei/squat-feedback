"""12주차 반복 인식 변경 전후 확인에 쓸 현재 코드의 횟수 표를 만든다."""

import argparse
import csv
from collections import defaultdict
from itertools import groupby
from pathlib import Path
import subprocess

from src.adapters.pose.pose_landmarker import iter_video_landmarks
from src.domain.models.pose import PoseLandmark
from src.domain.repetition.count_reps import REFERENCE_FRAMES, count_reps


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREVIOUS_COMMIT = "686862c"


def read_landmarks(path: Path) -> list[PoseLandmark]:
    """약속서 1절의 신체 위치 CSV를 읽는다."""
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            rows.append(PoseLandmark(
                int(row["frame"]), int(float(row["time_ms"])),
                int(row["landmark"]) if row["landmark"] else None,
                *(float(row[name]) if row[name] else None
                  for name in ("x", "y", "z", "visibility")),
            ))
    return rows


def read_video(path: Path, model: Path) -> list[PoseLandmark]:
    return [point for frame in iter_video_landmarks(path, model) for point in frame]


def replay_live(counter, rows: list[PoseLandmark]):
    """RecordSquat._count와 같이 장면 하나씩 넣어 촬영 중 횟수를 다시 센다."""
    pending, reference, completed = [], [], []
    for index, (_, group) in enumerate(groupby(rows, key=lambda point: point.frame)):
        frame = list(group)
        if index < REFERENCE_FRAMES:
            reference.extend(frame)
        pending.extend(frame)
        found = [rep for rep in counter(
            pending, source="live", standing_reference=reference,
        ) if rep.complete]
        if found:
            completed.extend(found)
            pending = [point for point in pending if point.time_ms > found[-1].end_ms]
    return completed


def intervals(repetitions):
    return "; ".join(f"{rep.start_ms}~{rep.end_ms}" for rep in repetitions)


def record(label: str, expected: int, rows: list[PoseLandmark], previous_counter):
    before_final = [rep for rep in previous_counter(rows, source="final") if rep.complete]
    after_final = [rep for rep in count_reps(rows, source="final") if rep.complete]
    before_live = replay_live(previous_counter, rows)
    after_live = replay_live(count_reps, rows)
    return [label, expected, len(before_live), len(before_final), intervals(before_final),
            len(after_live), len(after_final), intervals(after_final)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--l08", type=Path, required=True)
    parser.add_argument("--week11-dir", type=Path,
                        help="11주차 01_start_marker_normal.mp4 등이 있는 폴더")
    parser.add_argument("--week12-dir", type=Path,
                        help="PR #162의 원본 mp4 다섯 개가 있는 폴더")
    args = parser.parse_args()
    source = subprocess.check_output(
        ["git", "show", f"{PREVIOUS_COMMIT}:src/domain/repetition/count_reps.py"], cwd=ROOT,
    )
    previous = {}
    exec(compile(source, "수정 전 count_reps.py", "exec"), previous)
    previous_counter = previous["count_reps"]

    # 이미 커밋된 좌표는 다시 MediaPipe로 만들지 않아 실행 환경 차이를 피한다.
    cases = [
        ("6주차 01_normal", 4, ROOT / "experiments/06/노지연/outputs/01_normal_pose.csv"),
        ("6주차 02_shallow", 5, ROOT / "experiments/06/노지연/outputs/02_shallow_pose.csv"),
        ("6주차 03_occluded", 3, ROOT / "experiments/06/노지연/outputs/03_occluded_pose.csv"),
        ("세로_깊게", 5, ROOT / "experiments/10/노지연/세로_깊게_pose.csv"),
        ("세로_얕게", 5, ROOT / "experiments/10/노지연/세로_얕게_pose.csv"),
        ("L09", 10, ROOT / "experiments/10/오윤식/outputs/l09_pose.csv"),
        ("11주차 ⑤", 5, ROOT / "experiments/11/오윤식/outputs/l15/05_normal_scoring_pose.csv"),
        ("11주차 ⑥", 6, ROOT / "experiments/11/오윤식/outputs/l15/06_heel_lift_scoring_pose.csv"),
    ]
    output = [record(label, expected, read_landmarks(path), previous_counter)
              for label, expected, path in cases]
    output.append(record("L08", 10, read_video(args.l08, args.model), previous_counter))

    if args.week11_dir:
        expected = (5, 5, 5, 1, 5, 6)
        stems = ("01_start_marker_normal", "02_heel_lift", "03_manual_stop", "04_timeout",
                 "05_normal_scoring", "06_heel_lift_scoring")
        for number, (count, stem) in enumerate(zip(expected, stems), 1):
            output.append(record(f"11주차 {number}", count,
                                 read_video(args.week11_dir / f"{stem}.mp4", args.model),
                                 previous_counter))
    if args.week12_dir:
        for path in sorted(args.week12_dir.glob("*.mp4")):
            output.append(record(f"12주차 {path.stem[:8]}", 5, read_video(path, args.model),
                                 previous_counter))

    target = HERE / "repetition_comparison.csv"
    with target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["영상", "실제 횟수", "수정 전 촬영 중", "수정 전 분석",
                         "수정 전 분석 구간(ms)", "수정 후 촬영 중", "수정 후 분석",
                         "수정 후 분석 구간(ms)"])
        writer.writerows(output)
    print(*output, sep="\n")


if __name__ == "__main__":
    main()
