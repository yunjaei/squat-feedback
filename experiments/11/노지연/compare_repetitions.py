"""10주차와 11주차 반복 인식의 시작·끝을 비교한다."""

import argparse
import csv
from importlib import import_module
from pathlib import Path
import subprocess
from collections import defaultdict
from itertools import groupby

from src.domain.repetition.count_reps import (
    REFERENCE_FRAMES, _preparation_ratio, _thresholds, count_reps,
)


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
week10 = import_module("experiments.10.노지연.verify_week10")


def intervals(path: Path, start: str, end: str) -> list[tuple[int, int]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [(int(row[start]), int(row[end])) for row in csv.DictReader(handle)
                if row[start] and row[end]]


def replay(counter, rows, *, fixed_reference=False):
    pending, reference, completed = [], [], []
    for index, (_, group) in enumerate(groupby(rows, key=lambda p: p.frame)):
        frame = list(group)
        if index < REFERENCE_FRAMES:
            reference.extend(frame)
        pending.extend(frame)
        options = {"standing_reference": reference} if fixed_reference else {}
        found = [rep for rep in counter(pending, source="live", **options) if rep.complete]
        if found:
            completed.extend(found)
            pending = [point for point in pending if point.time_ms > found[-1].end_ms]
    return completed


def candidate_ratios(label, rows, before, after, manual):
    frames = defaultdict(dict)
    for point in rows:
        frames[point.frame][point.landmark] = point
    ordered = sorted(frames)
    times = [next(iter(frames[frame].values())).time_ms for frame in ordered]
    _, _, lean, limit = _thresholds([frames[f] for f in ordered[:REFERENCE_FRAMES]], 23)
    retained = {rep.bottom_ms for rep in after}
    for rep in before:
        ratio = _preparation_ratio(frames, ordered, times, rep.start_ms, 23, lean, limit)
        actual = manual is None or any(a <= rep.bottom_ms <= b for a, b in manual)
        yield [label, rep.bottom_ms, "실제" if actual else "사람 표시 밖",
               round(ratio, 4) if ratio is not None else None,
               "유지" if rep.bottom_ms in retained else "제외"]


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
    candidates = []
    for label, rows, expected, manual in cases:
        before, after, detail, removed = compare(baseline, rows, manual)
        match = sum(row[-1] == "일치" for row in detail)
        live_before = replay(baseline, rows)
        live_after = replay(count_reps, rows, fixed_reference=True)
        if label != "L08":
            assert len(live_after) == expected and match == expected, (label, live_after)
        note = ""
        if label == "L08":
            extra = [rep.bottom_ms for rep in after if not any(a <= rep.bottom_ms <= b for a, b in manual)]
            live_extra = [rep.bottom_ms for rep in live_after if not any(a <= rep.bottom_ms <= b for a, b in manual)]
            note = f"사람 표시 밖 최저점(ms) 분석 {extra}, 촬영 중 {live_extra}"
        summary.append([label, expected, len(before), len(after), len(live_before), len(live_after),
                        match, str(removed), note])
        candidates.extend(candidate_ratios(label, rows, before, after, manual))
        details.extend([label, *row] for row in detail)
    if args.l08 is None:
        summary.append(["L08", len(l08), None, None, None, None, None, None, "영상 미확보로 확인하지 않음"])
    for filename, header, data in (
        ("repetition_comparison.csv", ["영상", "실제 횟수", "수정 전", "수정 후", "수정 전 촬영 중", "수정 후 촬영 중", "시작·끝 일치 횟수", "제외한 최저점(ms)", "비고"], summary),
        ("preparation_ratios.csv", ["영상", "최저점(ms)", "사람 구분", "숙임 차이 중앙값 / 기준", "판정"], candidates),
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
