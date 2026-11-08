"""L09 수동 반복으로 네 항목의 임시 판정을 비교하고 기존 결과를 확인한다."""

import argparse
import csv
import importlib
import json
from dataclasses import asdict
from pathlib import Path

from src.domain.assessment.evaluate import assess_repetitions
from src.domain.models.repetition import Repetition
from src.domain.repetition.count_reps import count_reps

previous = importlib.import_module("experiments.09.오윤식.measure_rise")


def verify_previous_results():
    total = 0
    for name in ("01_normal", "02_shallow", "03_occluded"):
        landmarks = previous.read_landmarks(
            previous.ROOT / "experiments/06/노지연/outputs" / f"{name}_pose.csv"
        )
        repetitions = count_reps(landmarks, source="final", side="left")
        results = assess_repetitions(landmarks, repetitions, width=1280, height=720, side="left")
        actual = [asdict(result) for result in results if result.item != "heel_lift"]
        path = previous.ROOT / "experiments/09/오윤식/outputs" / f"{name}_assessment.json"
        if actual != json.loads(path.read_text(encoding="utf-8")):
            raise AssertionError(f"기존 세 항목 결과가 달라졌습니다: {name}")
        total += len(actual)
    return total


def compare_automatic_intervals(landmarks, manual):
    automatic = count_reps(landmarks, source="final", side="left")
    results = assess_repetitions(landmarks, automatic, width=720, height=1280, side="left")
    comparison = []
    for rep in automatic:
        matches = [item for item in manual if rep.end_ms is not None
                   and max(rep.start_ms, item.start_ms) < min(rep.end_ms, item.end_ms)]
        comparison.append({
            "automatic": asdict(rep),
            "overlapping_manual_indices": [item.rep_index for item in matches],
            "assessment": [asdict(item) for item in results if item.rep_index == rep.rep_index],
        })
    return comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pose_csv", type=Path)
    args = parser.parse_args()
    output = Path(__file__).resolve().parent / "outputs"
    source = previous.ROOT / "experiments/09/서준영/l09_retake_result.csv"
    with source.open(encoding="utf-8-sig", newline="") as stream:
        labels = list(csv.DictReader(stream))
    repetitions = [Repetition(int(row["반복 번호"]), int(row["반복 시작(ms)"]), None,
                              int(row["반복 끝(ms)"]), True, "final") for row in labels]
    landmarks = previous.read_landmarks(args.pose_csv)
    results = assess_repetitions(landmarks, repetitions, width=720, height=1280, side="left")
    heels = {result.rep_index: result for result in results if result.item == "heel_lift"}
    if len(results) != 4 * len(repetitions) or len(heels) != len(repetitions):
        raise AssertionError("수동 반복별 평가 결과 수가 올바르지 않습니다.")
    comparison = []
    for label, repetition in zip(labels, repetitions):
        result = heels[repetition.rep_index]
        comparison.append({
            "반복 번호": repetition.rep_index,
            "구간 출처": "사람 표시",
            "반복 시작(ms)": repetition.start_ms,
            "반복 끝(ms)": repetition.end_ms,
            "카메라 판정": result.status,
            "뒤꿈치 상승값(ratio)": result.measurement.value if result.measurement else None,
            "근거 시작(ms)": result.evidence.start_ms,
            "근거 끝(ms)": result.evidence.end_ms,
            "영상 표시": label["동작"],
            "틈이 보인 시각(ms)": label["틈이 보인 시각(ms)"],
            "센서 감지 시각(ms)": label["센서 감지 시각(ms)"],
            "센서 판정": label["결과"],
        })
    unchanged = verify_previous_results()
    automatic = compare_automatic_intervals(landmarks, repetitions)
    output.mkdir(exist_ok=True)
    payload = json.dumps([asdict(result) for result in results], ensure_ascii=False,
                         indent=2, allow_nan=False)
    (output / "l09_assessment.json").write_text(payload + "\n", encoding="utf-8")
    with (output / "l09_heel_comparison.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(comparison[0]))
        writer.writeheader()
        writer.writerows(comparison)
    diagnostic = json.dumps(automatic, ensure_ascii=False, indent=2, allow_nan=False)
    (output / "l09_automatic_diagnostic.json").write_text(diagnostic + "\n", encoding="utf-8")
    print(f"L09 수동 반복 {len(repetitions)}개, 평가 {len(results)}개, 기존 평가 {unchanged}개 일치")


if __name__ == "__main__":
    main()
