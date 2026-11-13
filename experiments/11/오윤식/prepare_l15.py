"""L09로 L15의 3자 비교·집계를 미리 확인한다. 최종 채점 영상을 읽지 않는다.

python -X utf8 -B -m experiments.11.오윤식.prepare_l15 --sensor-version recalculated
python -X utf8 -B -m experiments.11.오윤식.prepare_l15 --sensor-version original
"""

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .compare_heel import HERE, ROOT, inputs, labels_for, read_landmarks, save
from src.domain.assessment.evaluate import assess_repetitions
from src.domain.repetition.count_reps import count_reps


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def build_comparison(labels, repetitions, assessments, lift_ms, *, sensor_available=True):
    """시작 포함·끝 제외로 비교하고, 대응 모호·관측 누락을 일치로 처리하지 않는다."""
    if (not all(_integer(t) for t in lift_ms)
            or any(a >= b for a, b in zip(lift_ms, lift_ms[1:]))):
        raise ValueError("센서 감지 시각은 중복 없이 증가하는 0 이상의 정수 ms여야 합니다.")
    if len({r["index"] for r in labels}) != len(labels):
        raise ValueError("사람 반복 번호가 중복됐습니다.")
    ordered = sorted(labels, key=lambda r: r["start"])
    if any(not _integer(r["start"]) or not _integer(r["end"]) or r["start"] >= r["end"]
           for r in ordered):
        raise ValueError("사람 반복 시작·끝은 증가하는 정수 ms여야 합니다.")
    if any(a["end"] > b["start"] for a, b in zip(ordered, ordered[1:])):
        raise ValueError("사람 반복 구간이 겹쳐 센서 이벤트를 하나의 반복에 대응할 수 없습니다.")
    complete = [r for r in repetitions if r["complete"] and r["end_ms"] is not None]
    if len({r["rep_index"] for r in complete}) != len(complete):
        raise ValueError("자동 반복 번호가 중복됐습니다.")
    matches = {r["index"]: [a for a in complete if max(r["start"], a["start_ms"]) <
                            min(r["end"], a["end_ms"])] for r in ordered}
    auto_counts = Counter(a["rep_index"] for group in matches.values() for a in group)
    rows = []
    for human in ordered:
        candidates = matches[human["index"]]
        ambiguous = len(candidates) > 1 or any(auto_counts[a["rep_index"]] > 1 for a in candidates)
        auto = candidates[0] if len(candidates) == 1 and not ambiguous else None
        results = [a for a in assessments if auto is not None and
                   a["rep_index"] == auto["rep_index"] and a["item"] == "heel_lift"]
        result = results[0] if len(results) == 1 else None
        if result is not None and result["status"] not in ("good", "improve", "withheld"):
            raise ValueError("카메라 판정 상태가 데이터 약속서와 다릅니다.")
        events = [t for t in lift_ms if human["start"] <= t < human["end"]] if sensor_available else None
        sensor_lift = bool(events) if events is not None else None
        if ambiguous:
            comparison = "대응 모호"
        elif auto is None:
            comparison = "대응 없음"
        elif result is None:
            comparison = "카메라 결과 없음"
        elif result["status"] == "withheld":
            comparison = "보류"
        elif not sensor_available:
            comparison = "센서 확인 불가"
        else:
            comparison = "일치" if (result["status"] == "improve") == sensor_lift else "불일치"
        human_lift = {"정상": False, "들림": True}.get(human["kind"])
        sensor_human = ("확인 불가" if human_lift is None or sensor_lift is None else
                        "일치" if human_lift == sensor_lift else "불일치")
        evidence = result["evidence"] if result else {}
        rows.append({
            "사람 반복": human["index"], "사람 표시": human["kind"],
            "사람 시작(ms)": human["start"], "사람 끝(ms)": human["end"],
            "첫 틈(ms)": None if human.get("gap") in (None, "") else human["gap"],
            "재접촉(ms)": None if human.get("contact") in (None, "") else human["contact"],
            "자동 반복 후보": ";".join(str(a["rep_index"]) for a in candidates),
            "자동 시작(ms)": auto["start_ms"] if auto else None,
            "자동 끝(ms)": auto["end_ms"] if auto else None,
            "카메라 판정": result["status"] if result else None,
            "근거 시작(ms)": evidence.get("start_ms"), "근거 끝(ms)": evidence.get("end_ms"),
            "카메라 설명": result.get("reason") if result else None,
            "센서 구간 내 감지(ms)": ";".join(map(str, events)) if events is not None else None,
            "센서 판정": ("확인 불가" if sensor_lift is None else "들림" if sensor_lift else "들림 없음"),
            "카메라-센서 비교": comparison, "센서-사람 참고 비교": sensor_human,
            "기존 사람 표의 센서 결과 메모": human.get("sensor_note"),
        })
    counts = Counter(r["카메라-센서 비교"] for r in rows)
    categories = ("일치", "불일치", "보류", "대응 없음", "대응 모호", "카메라 결과 없음", "센서 확인 불가")
    summary = {key: counts[key] for key in categories}
    summary["사람 반복 수"] = len(rows)
    summary["이진 비교 가능 수"] = counts["일치"] + counts["불일치"]
    summary["센서-사람 불일치 반복"] = [r["사람 반복"] for r in rows if r["센서-사람 참고 비교"] == "불일치"]
    return {"rows": rows, "summary": summary,
            "사람 구간과 겹치지 않는 자동 반복": [a for a in complete if auto_counts[a["rep_index"]] == 0],
            "사람 구간 밖 센서 감지(ms)": [t for t in lift_ms if not any(r["start"] <= t < r["end"] for r in ordered)]
                if sensor_available else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensor-version", choices=("recalculated", "original"), default="recalculated")
    parser.add_argument("--output-dir", type=Path, default=HERE / "outputs")
    args = parser.parse_args()
    # 입력은 조정용 L09에 고정한다. 채점용 새 영상이나 촬영 당시 분석 JSON을 찾지 않는다.
    pose = inputs()["l09"]
    human_path = ROOT / "experiments/09/서준영/l09_retake_result.csv"
    sensor_path = ROOT / "experiments/10/서준영/baseline_comparison.json"
    metadata_path = pose.with_name("l09_pose_metadata.json")
    sensor = json.loads(sensor_path.read_text(encoding="utf-8"))
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    # 두 키 모두 이미 영상 시각이다. 원본 압력 JSON의 +832ms를 다시 더하지 않는다.
    sensor_key = "새 기준 이벤트_영상ms" if args.sensor_version == "recalculated" else "기존 공식 이벤트_영상ms"
    labels = labels_for("l09")
    with human_path.open(encoding="utf-8-sig", newline="") as stream:
        notes = {int(r["반복 번호"]): r["결과"] for r in csv.DictReader(stream)}
    labels = [{**r, "sensor_note": notes[r["index"]]} for r in labels]
    landmarks = read_landmarks(pose)
    repetitions = count_reps(landmarks, source="final", side="left")
    assessments = assess_repetitions(landmarks, repetitions, width=metadata["width"],
                                    height=metadata["height"], side="left")
    report = build_comparison(labels, [asdict(r) for r in repetitions],
                              [asdict(a) for a in assessments], sensor[sensor_key])
    tracked = [pose, human_path, sensor_path, metadata_path,
               ROOT / "src/domain/assessment/evaluate.py", ROOT / "src/domain/repetition/count_reps.py",
               Path(__file__)]
    report["metadata"] = {
        "purpose": "L09 사전 점검. 조정에 쓴 자료이므로 최종 L15 채점이 아니다.",
        "camera_input": "L09 좌표에서 현재 코드로 반복 인식·평가를 다시 실행",
        "sensor_version": args.sensor_version, "sensor_event_key": sensor_key,
        "sensor_extra_offset_ms": 0, "interval_rule": "시작 포함·끝 제외 [start_ms, end_ms)",
        "agreement_rule": "카메라 improve=센서 들림, good=들림 없음. 사람 표시는 참고 비교.",
        "head_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "source_sha256": {p.relative_to(ROOT).as_posix(): hashlib.sha256(
            p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in tracked},
        "limits": ["9회차의 기존 경계 메모는 보존하며 센서 버전별 결과를 구분한다.",
                   "구간 밖 이벤트·대응 없음·대응 모호를 숨기거나 임의로 일치 처리하지 않는다.",
                   "이번 출력은 L15 준비용이며 새 영상·다른 사람의 정확도를 뜻하지 않는다.",
                   "본 채점은 기한 내 머지된 코드로 mp4를 재분석하고 실제 alert.json을 사용해야 한다."],
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"l09_l15_preparation_{args.sensor_version}"
    save(args.output_dir / f"{stem}.json", report)
    with (args.output_dir / f"{stem}.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(report["rows"][0]))
        writer.writeheader()
        writer.writerows(report["rows"])
    print("L09 사전 점검", args.sensor_version, report["summary"])


if __name__ == "__main__":
    main()
