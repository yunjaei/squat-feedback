"""L09·L08 자동 반복의 평가와 사람 표시를 대조한다. 조정용 자료만 읽는다."""

import argparse
import csv
import hashlib
import importlib
import json
import subprocess
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from src.domain.assessment.evaluate import assess_repetitions
from src.domain.repetition.count_reps import count_reps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
read_landmarks = importlib.import_module("experiments.09.오윤식.measure_rise").read_landmarks


def labels_for(name):
    if name == "l09":
        path = ROOT / "experiments/09/서준영/l09_retake_result.csv"
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return [{"index": int(row["반복 번호"]), "start": int(row["반복 시작(ms)"]),
                     "end": int(row["반복 끝(ms)"]), "kind": row["동작"],
                     "gap": row["틈이 보인 시각(ms)"], "contact": row["다시 닿은 시각(ms)"]}
                    for row in csv.DictReader(stream)]
    path = ROOT / "experiments/10/서준영/l08_annotations.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [{"index": int(row["repetition"]), "start": int(row["start_ms"]),
                 "end": int(row["end_ms"]), "kind": "들림" if row["kind"] == "lift" else "정상",
                 "gap": row["gap_ms"], "contact": row["contact_ms"]}
                for row in csv.DictReader(stream) if row["kind"] != "sync"]


def inputs():
    return {
        "l09": ROOT / "experiments/10/오윤식/outputs/l09_pose.csv",
        "l08": HERE / "outputs/l08_pose.csv",
    }


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("before", "after"), required=True)
    parser.add_argument("--only", choices=("l09", "l08"))
    args = parser.parse_args()
    if args.phase == "before" and subprocess.run(
            ["git", "diff", "--quiet", "HEAD", "--", "src/domain/assessment/evaluate.py"],
            cwd=ROOT).returncode != 0:
        raise RuntimeError("수정 전 결과는 평가 코드가 수정되지 않은 기준 커밋에서만 생성합니다.")
    output = HERE / "outputs"
    output.mkdir(exist_ok=True)
    for name, path in inputs().items():
        if args.only and name != args.only:
            continue
        previous_output = output / f"{name}_before.json"
        if args.phase == "before" and previous_output.exists():
            recorded = json.loads(previous_output.read_text(encoding="utf-8"))
            current = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
            if current != recorded["base_commit"]:
                raise RuntimeError("기준 커밋과 달라 수정 전 결과를 덮어쓸 수 없습니다.")
        labels = labels_for(name)
        landmarks = read_landmarks(path)
        repetitions = count_reps(landmarks, source="final", side="left")
        results = assess_repetitions(landmarks, repetitions, width=720, height=1280, side="left")
        heels = {result.rep_index: result for result in results if result.item == "heel_lift"}
        rows = []
        for rep in repetitions:
            if not rep.complete:
                continue
            matches = [row for row in labels if max(row["start"], rep.start_ms) < min(row["end"], rep.end_ms)]
            label = matches[0] if len(matches) == 1 else None
            result = heels[rep.rep_index]
            expected = ("improve" if label["kind"] == "들림" else "good") if label else None
            rows.append({
                "영상": name, "자동 반복": rep.rep_index,
                "사람 반복": label["index"] if label else None,
                "구분": label["kind"] if label else "시작 동작 또는 대응 모호",
                "자동 시작(ms)": rep.start_ms, "최저점(ms)": rep.bottom_ms, "자동 끝(ms)": rep.end_ms,
                "사람 시작(ms)": label["start"] if label else None,
                "사람 끝(ms)": label["end"] if label else None,
                "첫 틈(ms)": label["gap"] if label else None,
                "재접촉(ms)": label["contact"] if label else None,
                "카메라 판정": result.status,
                "측정값(ratio)": result.measurement.value if result.measurement else None,
                "사람 표시와 비교": ("보류" if result.status == "withheld" else
                                      "일치" if result.status == expected else "불일치") if label else "제외",
                "근거 시작(ms)": result.evidence.start_ms, "근거 끝(ms)": result.evidence.end_ms,
                "설명": result.reason,
            })
        with (output / f"{name}_{args.phase}_comparison.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        payload = {"input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                   "base_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                   "assessment_source_sha256": hashlib.sha256((ROOT / "src/domain/assessment/evaluate.py").read_bytes()).hexdigest(),
                   "repetition_source_sha256": hashlib.sha256((ROOT / "src/domain/repetition/count_reps.py").read_bytes()).hexdigest(),
                   "repetitions": [asdict(rep) for rep in repetitions],
                   "assessment": [asdict(result) for result in results],
                   "summary": dict(Counter(row["사람 표시와 비교"] for row in rows)),
                   "unmatched_human": [row["index"] for row in labels if
                                       not any(item["사람 반복"] == row["index"] for item in rows)]}
        save(output / f"{name}_{args.phase}.json", payload)
        print(name, args.phase, payload["summary"], "대응 없는 사람 반복", payload["unmatched_human"])
        for row in rows:
            print(row["사람 반복"], row["구분"], row["자동 시작(ms)"], row["카메라 판정"], row["측정값(ratio)"])


if __name__ == "__main__":
    main()
