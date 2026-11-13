"""기준 시점·측정 방식·경계값을 바꾼 후보를 조정용 두 CSV에서 비교한다."""

import csv
import math
from statistics import median

from .compare_heel import HERE, inputs, labels_for, read_landmarks, save
from src.domain.repetition.count_reps import count_reps


def main():
    rows = []
    for name, path in inputs().items():
        landmarks = read_landmarks(path)
        frames = {}
        for point in landmarks:
            frames.setdefault(point.time_ms, {})[point.landmark] = point
        samples = []
        for time_ms, joints in sorted(frames.items()):
            foot = [joints.get(i) for i in (29, 31)]
            if not all(p and p.visibility is not None and p.visibility >= .5 and
                       all(v is not None and math.isfinite(v) and 0 <= v <= 1
                           for v in (p.x, p.y, p.visibility)) for p in foot):
                continue
            heel, toe = foot
            dy = (toe.y - heel.y) * 1280
            length = math.hypot((toe.x - heel.x) * 720, dy)
            if length > 0:
                samples.append((time_ms, dy, length, heel.y * 1280))
        labels = labels_for(name)
        for rep in count_reps(landmarks, source="final", side="left"):
            if not rep.complete:
                continue
            matches = [r for r in labels if max(r["start"], rep.start_ms) < min(r["end"], rep.end_ms)]
            if len(matches) != 1:
                continue
            label = matches[0]
            valid = [s for s in samples if rep.start_ms <= s[0] < rep.end_ms]
            current = [s for s in valid if s[0] <= rep.start_ms + 150]
            before = [s for s in samples if rep.start_ms - 1000 <= s[0] < rep.start_ms - 500]
            old = (max(s[1] for s in valid) - median(s[1] for s in current)) / median(s[2] for s in current)
            pre_relative = (max(s[1] for s in valid) - median(s[1] for s in before)) / median(s[2] for s in before)
            pre_vertical = max(0.0, median(s[3] for s in before) - min(s[3] for s in valid)) / median(s[2] for s in before)
            for method, value, boundary in (("시작 150ms·상대 높이", old, .20),
                    ("반복 전 기준·상대 높이", pre_relative, .20),
                    ("반복 전 기준·수직 상승", pre_vertical, .20),
                    ("반복 전 기준·수직 상승", pre_vertical, .23),
                    ("반복 전 기준·수직 상승", pre_vertical, .25)):
                status = "improve" if value > boundary else "good"
                expected = "improve" if label["kind"] == "들림" else "good"
                rows.append({"영상": name, "사람 반복": label["index"], "사람 표시": label["kind"],
                             "방법": method, "경계": boundary, "측정값": value,
                             "카메라 판정": status, "일치": status == expected})
    with (HERE / "outputs/candidate_comparison.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = []
    for name in inputs():
        for method, boundary in dict.fromkeys((r["방법"], r["경계"]) for r in rows):
            chosen = [r for r in rows if (r["영상"], r["방법"], r["경계"]) == (name, method, boundary)]
            summary.append({"영상": name, "방법": method, "경계": boundary,
                            "사람 표시와 일치": sum(r["일치"] for r in chosen),
                            "전체": len(chosen),
                            "정상 오판": sum(r["사람 표시"] == "정상" and not r["일치"] for r in chosen),
                            "들림 누락": sum(r["사람 표시"] == "들림" and not r["일치"] for r in chosen)})
    save(HERE / "outputs/candidate_summary.json", summary)
    for row in summary:
        print(row)


if __name__ == "__main__":
    main()
