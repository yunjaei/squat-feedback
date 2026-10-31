"""자동 반복 구간의 세 항목 평가와 8주차 대비 숫자 표를 저장한다.

python -B -m experiments.09.오윤식.run_assessment
계산 방법·단위는 #122 댓글로 공유했고 측정 이름은 PR #127 리뷰에 맞췄다. 판정 수치는 임시값이다.
"""

import csv
import hashlib
import importlib
import json
import platform
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

from .measure_rise import CRITERIA, HEIGHT, ROOT, WIDTH, read_landmarks, source_sha256
from src.domain.assessment.evaluate import _frames, _observe, assess_repetitions
from src.domain.models.repetition import Repetition
from src.domain.repetition.count_reps import count_reps


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def assess(landmarks, reps, criteria=CRITERIA):
    return assess_repetitions(landmarks, reps, width=WIDTH, height=HEIGHT, side="left",
                              criteria=criteria)


def observation_summary(frames, rep, item):
    """평가 구현과 같은 관측 조건으로 구간 변경의 영향을 진단한다. 실험 내부용이다."""
    selected = [(t, points) for t, points in frames if rep.start_ms <= t < rep.end_ms]
    valid = [t for t, points in selected
             if _observe(points, item, "left", WIDTH, HEIGHT, CRITERIA)[0] is not None]
    times = [rep.start_ms, *valid, rep.end_ms]
    return {"recorded_frames": len(selected), "valid_frames": len(valid),
            "valid_ratio": len(valid) / len(selected) if selected else 0.0,
            "max_gap_ms": max(b - a for a, b in zip(times, times[1:]))}


def main():
    base = Path(__file__).resolve().parent
    output = base / "outputs"
    output.mkdir(exist_ok=True)
    manual_intervals = importlib.import_module("experiments.07.오윤식.calculate_depth").REPETITIONS
    comparisons, sensitivity, sources = [], [], []
    for name in ("01_normal", "02_shallow", "03_occluded"):
        path = ROOT / "experiments/06/노지연/outputs" / f"{name}_pose.csv"
        landmarks = read_landmarks(path)
        frames = _frames(landmarks)
        reps = count_reps(landmarks, source="final", side="left")
        results = assess(landmarks, reps)
        previous_path = ROOT / "experiments/08/오윤식/outputs" / f"{name}_assessment.json"
        previous = json.loads(previous_path.read_text(encoding="utf-8"))
        manual = [Repetition(i, start, None, end, True, "final")
                  for i, (_, start, end) in enumerate(manual_intervals[name], 1)]
        # 같은 입력·구간에서 기존 두 항목의 모든 필드가 일치하는지 확인한다.
        replay = [asdict(result) for result in assess(landmarks, manual)
                  if result.item != "hip_shoulder_rise"]
        if replay != previous:
            raise AssertionError(f"{name}: 8주차 수동 구간 재실행 결과가 기존 JSON과 다릅니다.")
        current = {(r.rep_index, r.item): r for r in results}
        auto_reps = {rep.rep_index: rep for rep in reps if rep.complete}
        for old in previous:
            index, item = old["rep_index"], old["item"]
            new = current.get((index, item))
            rep = auto_reps.get(index)
            old_rep = manual[index - 1]
            old_value = old["measurement"]["value"] if old["measurement"] else None
            new_value = new.measurement.value if new and new.measurement else None
            comparisons.append({
                "input": name, "rep_index": index, "item": item,
                "manual_start_ms": old_rep.start_ms, "manual_end_ms": old_rep.end_ms,
                "auto_start_ms": rep.start_ms if rep else None,
                "auto_bottom_ms": rep.bottom_ms if rep else None,
                "auto_end_ms": rep.end_ms if rep else None,
                "old_status": old["status"], "auto_status": new.status if new else None,
                "status_changed": new.status != old["status"] if new else None,
                "old_value": old_value, "auto_value": new_value,
                "value_delta": new_value - old_value if new_value is not None and old_value is not None else None,
                "old_evidence_start_ms": old["evidence"]["start_ms"],
                "old_evidence_end_ms": old["evidence"]["end_ms"],
                "auto_evidence_start_ms": new.evidence.start_ms if new else None,
                "auto_evidence_end_ms": new.evidence.end_ms if new else None,
                **{f"manual_{key}": value for key, value in observation_summary(frames, old_rep, item).items()},
                **{f"auto_{key}": value for key, value in
                   (observation_summary(frames, rep, item) if rep else
                    dict.fromkeys(("recorded_frames", "valid_frames", "valid_ratio", "max_gap_ms"))).items()},
            })
        # 임시값 비교: 기능의 민감도를 보며 정확도가 높은 값을 고르는 절차가 아니다.
        for limit in (0.01, 0.03, 0.05, 0.10):
            trial = assess(landmarks, reps, replace(CRITERIA, hip_shoulder_rise_max=limit))
            counts = Counter(r.status for r in trial if r.item == "hip_shoulder_rise")
            sensitivity.append({"input": name, "temporary_rise_max": limit,
                                **{status: counts[status] for status in ("good", "improve", "withheld")}})
        write_json(output / f"{name}_assessment.json", [asdict(r) for r in results])
        write_json(output / f"{name}_repetitions.json", [asdict(rep) for rep in reps])
        sources.append({
            "input": str(path.relative_to(ROOT)).replace("\\", "/"),
            "input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "previous_result_sha256": hashlib.sha256(previous_path.read_bytes()).hexdigest(),
            "manual_replay_exact_match": True,
            "manual_complete_count": len(manual), "automatic_complete_count": len(auto_reps),
            "automatic_incomplete_count": sum(not rep.complete for rep in reps),
            "ordinal_pairing_count_matches": len(manual) == len(auto_reps),
            "assessment_count": len(results),
            "status_counts": {item: dict(Counter(r.status for r in results if r.item == item))
                              for item in ("depth", "trunk_lean", "hip_shoulder_rise")},
        })
        print(name, sources[-1]["status_counts"])
    write_csv(output / "comparison_week08.csv", list(comparisons[0]), comparisons)
    write_csv(output / "rise_threshold_sensitivity.csv", list(sensitivity[0]), sensitivity)
    write_json(output / "assessment_run_metadata.json", {
        "python_version": platform.python_version(), "width": WIDTH, "height": HEIGHT, "side": "left",
        "video_properties_verified": False,
        "temporary_criteria": asdict(CRITERIA),
        "repetition_method": "near_side",
        "repetition_code_sha256": source_sha256(count_reps),
        "evaluation_code_sha256": source_sha256(assess_repetitions),
        "source_hash_newlines": "LF",
        "measurement_name_shared_on_issue": True,
        "comparison_pairing": "영상 내 반복 순서. 동일 동작 대응은 영상으로 재확인하지 않음.",
        "accuracy_verified": False, "sources": sources,
    })


if __name__ == "__main__":
    main()
