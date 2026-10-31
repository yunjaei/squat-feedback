"""6주차 좌표로 상승 관계 측정값을 저장한다. 자세 정확도 검증·최종 평가 JSON이 아니다.

저장소에서 python -B -m experiments.09.오윤식.measure_rise 로 실행한다.
"""

import csv
import hashlib
import inspect
import json
import platform
from dataclasses import asdict
from pathlib import Path

from src.domain.assessment.evaluate import TemporaryCriteria, measure_hip_shoulder_rise
from src.domain.models.pose import PoseLandmark
from src.domain.repetition.count_reps import count_reps


ROOT = Path(__file__).resolve().parents[3]
# 임시 시험 입력: 6주차 기록의 영상 크기. 이번 실행에서 영상 파일을 직접 검사하지 않는다.
WIDTH, HEIGHT = 1280, 720
# 임시값: 기존 평가의 관측 조건을 유지한다. 자세 판정 문턱값은 사용하지 않는다.
CRITERIA = TemporaryCriteria(min_visibility=0.5, min_valid_ratio=0.8, max_gap_ms=200)


def source_sha256(function):
    """운영체제·Git 설정의 줄바꿈 차이를 제외하고 소스 내용을 식별한다."""
    content = Path(inspect.getfile(function)).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(content).hexdigest()


def read_landmarks(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [PoseLandmark(
            frame=int(row["frame"]), time_ms=int(row["time_ms"]),
            landmark=int(row["landmark"]) if row["landmark"] else None,
            **{key: float(row[key]) if row[key] else None for key in ("x", "y", "z", "visibility")},
        ) for row in csv.DictReader(stream)]


def main():
    output = Path(__file__).resolve().parent / "outputs"
    output.mkdir(exist_ok=True)
    summary = []
    for name in ("01_normal", "02_shallow", "03_occluded"):
        path = ROOT / "experiments/06/노지연/outputs" / f"{name}_pose.csv"
        landmarks = read_landmarks(path)
        # D38: 6주차 좌표의 가까운 쪽인 왼쪽 엉덩이로 반복을 계산한다.
        repetitions = count_reps(landmarks, source="final", side="left")
        rows = []
        for rep in repetitions:
            diagnostic = measure_hip_shoulder_rise(landmarks, rep, width=WIDTH, height=HEIGHT,
                                                   side="left", criteria=CRITERIA)
            if diagnostic is None:
                continue
            row = {"repetition": asdict(rep), "diagnostic": asdict(diagnostic)}
            rows.append(row)
            detail = asdict(diagnostic)
            evidence = detail.pop("evidence")
            summary.append({"input": name, "rep_index": rep.rep_index,
                            "start_ms": rep.start_ms, "bottom_ms": rep.bottom_ms,
                            "end_ms": rep.end_ms, **detail,
                            "evidence_start_ms": evidence["start_ms"],
                            "evidence_end_ms": evidence["end_ms"]})
        payload = {
            "stage": "measurement_only",
            "note": "판정하지 않는 측정 단계 진단. 공식 평가 결과 형식이 아님.",
            "input": str(path.relative_to(ROOT)).replace("\\", "/"),
            "input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "python_version": platform.python_version(),
            "width": WIDTH, "height": HEIGHT, "side": "left",
            "video_properties_verified": False,
            "repetition_method": "near_side",
            "repetition_code_sha256": source_sha256(count_reps),
            "source_hash_newlines": "LF",
            "temporary_observation_criteria": {
                "min_visibility": CRITERIA.min_visibility,
                "min_valid_ratio": CRITERIA.min_valid_ratio, "max_gap_ms": CRITERIA.max_gap_ms,
            },
            "proposed_measurement": {
                "name": "max_hip_shoulder_rise_difference_ratio", "unit": "ratio",
            },
            "incomplete_repetitions": [asdict(rep) for rep in repetitions if not rep.complete],
            "results": rows,
        }
        (output / f"{name}_rise_diagnostic.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(f"{name}: 완전 반복 {len(rows)}개, 측정 가능 {sum(r['diagnostic']['value'] is not None for r in rows)}개")
    fields = ["input", "rep_index", "start_ms", "bottom_ms", "end_ms", "value", "peak_ms",
              "recorded_frames", "valid_frames", "max_gap_ms", "reason",
              "evidence_start_ms", "evidence_end_ms"]
    with (output / "rise_measurements.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(summary)
    print("반복 인식: 가까운 쪽(왼쪽)")


if __name__ == "__main__":
    main()
