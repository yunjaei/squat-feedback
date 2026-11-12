"""기존 세 항목·자동 반복 구간과 6주차 기준표를 비교한다."""

import importlib
import json
from dataclasses import asdict

from .compare_heel import HERE, ROOT, read_landmarks, save
from src.domain.assessment.evaluate import assess_repetitions
from src.domain.repetition.count_reps import count_reps


def main():
    checked = {}
    for name in ("l09", "l08"):
        before = json.loads((HERE / f"outputs/{name}_before.json").read_text(encoding="utf-8"))
        after = json.loads((HERE / f"outputs/{name}_after.json").read_text(encoding="utf-8"))
        assert before["input_sha256"] == after["input_sha256"]
        assert before["repetitions"] == after["repetitions"], name
        a = [r for r in before["assessment"] if r["item"] != "heel_lift"]
        b = [r for r in after["assessment"] if r["item"] != "heel_lift"]
        assert a == b, name
        checked[name] = len(a)
    previous = importlib.import_module("experiments.10.오윤식.run_l09_assessment")
    checked["6주차 기존 세 항목"] = previous.verify_previous_results()
    portrait = {}
    for name in ("세로_깊게", "세로_얕게"):
        landmarks = read_landmarks(ROOT / f"experiments/10/노지연/{name}_pose.csv")
        reps = count_reps(landmarks, source="final", side="left")
        results = assess_repetitions(landmarks, reps, width=720, height=1280, side="left")
        assert sum(r.complete for r in reps) == 5
        # 운동화 영상은 뒤꿈치 들림 조정·정확도 검증에서 제외한다.
        portrait[name] = {"repetitions": [asdict(r) for r in reps],
                          "depth_trunk": [asdict(r) for r in results if r.item in ("depth", "trunk_lean")]}
    save(HERE / "outputs/regression.json", {"기존 세 항목 일치 수": checked, "세로 참고 결과": portrait})
    print("기존 세 항목 일치:", checked, "세로 참고 영상: 5·5회")


if __name__ == "__main__":
    main()
