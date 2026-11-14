"""제출 좌표로 반복·평가·비교표를 다시 계산한다. 영상 없이도 결과를 검증할 수 있다."""

import argparse
import csv
import hashlib
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

from .compare_heel import HERE, ROOT, read_landmarks
from .prepare_l15 import build_comparison
from .rehearse_l15 import SESSIONS, read_alert, read_annotations, verify_analysis_ref
from src.domain.assessment.evaluate import assess_repetitions
from src.domain.repetition.count_reps import count_reps


def normalized_hash(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=HERE / "outputs/l15")
    parser.add_argument("--input-dir", type=Path, help="지정하면 원본 mp4·alert 바이트 해시도 확인")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    summary = json.loads((output / "l15_summary.json").read_text(encoding="utf-8"))
    assert summary["complete"], "분석이 끝까지 완료되지 않았습니다."
    verify_analysis_ref(summary["analysis_commit"])
    for relative, expected in summary["source_sha256"].items():
        assert normalized_hash(ROOT / relative) == expected, relative
    annotation = ROOT / "experiments/11/서준영/l15_human_annotations.md"
    frozen_annotation = subprocess.check_output(["git", "show", summary["analysis_commit"] + ":" +
                                                annotation.relative_to(ROOT).as_posix()], cwd=ROOT)
    assert normalized_hash(annotation) == hashlib.sha256(frozen_annotation.replace(b"\r\n", b"\n")).hexdigest()
    categories = ("일치", "불일치", "보류", "대응 없음", "대응 모호", "카메라 결과 없음", "센서 확인 불가")
    total = {key: 0 for key in ("사람 반복 수", *categories)}
    for session, (marker, stem) in SESSIONS.items():
        packet = json.loads((output / f"{stem}_l15.json").read_text(encoding="utf-8"))
        assert packet == summary["sessions"][session], stem
        pose_path = output / packet["pose_csv"]["name"]
        assert normalized_hash(pose_path) == packet["pose_csv"]["normalized_sha256"], stem
        for name, expected in packet["input_normalized_sha256"].items():
            assert normalized_hash(output / "inputs" / name) == expected, name
        if args.input_dir:
            for name, expected in packet["input_sha256"].items():
                assert hashlib.sha256((args.input_dir / name).read_bytes()).hexdigest() == expected, name
        points = read_landmarks(pose_path)
        repetitions = count_reps(points, source="final", side="left")
        assessments = assess_repetitions(points, repetitions, width=packet["video"]["width"],
                                         height=packet["video"]["height"], side="left")
        assert [asdict(r) for r in repetitions] == packet["camera_reanalysis"]["repetitions"], stem
        assert [asdict(a) for a in assessments] == packet["camera_reanalysis"]["assessments"], stem
        assert sum(r.complete for r in repetitions) == packet["camera_reanalysis"]["progress"]["rep_count"], stem
        labels, _ = read_annotations(ROOT / "experiments/11/서준영/l15_human_annotations.md", marker)
        alert, available = read_alert(output / "inputs" / f"{stem}_alert.json")
        regenerated = build_comparison(labels, [asdict(r) for r in repetitions], [asdict(a) for a in assessments],
                                       alert["lift_ms"], sensor_available=available)
        for key, value in regenerated.items():
            assert packet[key] == value, (stem, key)
        with (output / f"{stem}_l15.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        expected = [{key: "" if value is None else str(value) for key, value in row.items()}
                    for row in regenerated["rows"]]
        assert rows == expected, stem
        for key in total:
            total[key] += packet["summary"][key]
    assert sum(total[k] for k in categories) == total["사람 반복 수"]
    print("제출 CSV·JSON·좌표 재계산 일치:", total)


if __name__ == "__main__":
    main()
