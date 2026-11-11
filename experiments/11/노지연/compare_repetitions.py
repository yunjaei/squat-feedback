"""10주차와 11주차 반복 인식의 시작·끝을 비교한다."""

import argparse
import csv
from importlib import import_module
from pathlib import Path
import subprocess

from src.domain.repetition.count_reps import count_reps


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
week10 = import_module("experiments.10.노지연.verify_week10")


def intervals(path: Path, start: str, end: str) -> list[tuple[int, int]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [(int(row[start]), int(row[end])) for row in csv.DictReader(handle)
                if row[start] and row[end]]


def compare(baseline, rows, manual=None):
    before = [rep for rep in baseline(rows) if rep.complete]
    after = [rep for rep in count_reps(rows) if rep.complete]
    if manual is None:
        actual = before
    else:
        actual = [rep for rep in before if any(a <= rep.bottom_ms <= b for a, b in manual)]
    updated = {rep.bottom_ms: rep for rep in after}
    detail = []
    for index, old in enumerate(actual, 1):
        new = updated.get(old.bottom_ms)
        same = new is not None and (old.start_ms, old.end_ms) == (new.start_ms, new.end_ms)
        detail.append([index, old.bottom_ms, old.start_ms, old.end_ms,
                       new.start_ms if new else None, new.end_ms if new else None, "일치" if same else "다름"])
    removed = [rep.bottom_ms for rep in before if rep.bottom_ms not in updated]
    return before, after, detail, removed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--l08", type=Path, help="L08 원본 영상")
    parser.add_argument("--model", type=Path, help="L08 영상 인식에 쓸 모델")
    args = parser.parse_args()
    if args.l08 and not args.model:
        parser.error("--l08을 지정하면 --model도 지정해야 합니다.")
    baseline_source = subprocess.check_output(
        ["git", "show", "bda3ac8:src/domain/repetition/count_reps.py"], cwd=ROOT,
    )
    namespace = {}
    exec(compile(baseline_source, "10주차 count_reps.py", "exec"), namespace)
    baseline = namespace["count_reps"]
    read = week10.week09.read_landmarks
    l09 = intervals(ROOT / "experiments/09/서준영/l09_retake_result.csv", "반복 시작(ms)", "반복 끝(ms)")
    cases = [(name, read(week10.week09.OUTPUTS / f"{name}_pose.csv"), count, None)
             for name, count in (("01_normal", 4), ("02_shallow", 5), ("03_occluded", 3))]
    cases += [(label, read(week10.HERE / f"{label}_pose.csv"), 5, None)
              for label in ("세로_깊게", "세로_얕게")]
    cases.append(("L09", read(ROOT / "experiments/10/오윤식/outputs/l09_pose.csv"), len(l09), l09))
    l08 = intervals(ROOT / "experiments/10/서준영/l08_annotations.csv", "start_ms", "end_ms")
    if args.l08:
        from src.adapters.pose.pose_landmarker import iter_video_landmarks

        l08_rows = [p for frame in iter_video_landmarks(args.l08, args.model) for p in frame]
        cases.append(("L08", l08_rows, len(l08), l08))

    summary = []
    details = []
    for label, rows, expected, manual in cases:
        before, after, detail, removed = compare(baseline, rows, manual)
        match = sum(row[-1] == "일치" for row in detail)
        summary.append([label, expected, len(before), len(after), match, str(removed), ""])
        details.extend([label, *row] for row in detail)
    if args.l08 is None:
        summary.append(["L08", len(l08), None, None, None, None, "영상 미확보로 확인하지 않음"])
    for filename, header, data in (
        ("repetition_comparison.csv", ["영상", "실제 횟수", "수정 전", "수정 후", "시작·끝 일치 횟수", "제외한 최저점(ms)", "비고"], summary),
        ("repetition_boundaries.csv", ["영상", "실제 반복 순서", "최저점(ms)", "수정 전 시작(ms)", "수정 전 끝(ms)",
                                       "수정 후 시작(ms)", "수정 후 끝(ms)", "비교"], details),
    ):
        with (HERE / filename).open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(data)
    print(*summary, sep="\n")


if __name__ == "__main__":
    main()
