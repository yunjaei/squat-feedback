"""같은 좌표에서 반복 인식 변경의 영향을 확인한다. 기준 변경·최종 채점을 하지 않는다."""

import argparse
import csv
import hashlib
import os
import subprocess
from dataclasses import asdict
from pathlib import Path

from .compare_heel import ROOT, save, read_landmarks
from .rehearse_l15 import SESSIONS, read_annotations, verify_analysis_ref
from src.domain.repetition.count_reps import (
    REFERENCE_FRAMES, _preparation_ratio, _thresholds, count_reps,
)

PREVIOUS = "7952b4c26f767f788bac06bf43038c8b8a9f64d1"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--pose-dir", type=Path, help="제출 좌표를 쓰면 영상·MediaPipe 없이 비교")
    parser.add_argument("--analysis-ref", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    reference = verify_analysis_ref(args.analysis_ref)
    if not args.pose_dir and (not args.input_dir or not args.model):
        parser.error("--pose-dir 또는 --input-dir와 --model이 필요합니다.")
    input_dir = args.input_dir.resolve() if args.input_dir else None
    model = args.model.resolve() if args.model else None
    pose_dir = args.pose_dir.resolve() if args.pose_dir else None
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    # 같은 입력에 이전 코드를 적용해 원인을 구분한다. 이전 결과를 채점으로 대체하지 않는다.
    source = subprocess.check_output(["git", "show", PREVIOUS + ":src/domain/repetition/count_reps.py"], cwd=ROOT)
    namespace = {}
    exec(compile(source, "이전 비교용 count_reps.py", "exec"), namespace)
    previous_counter = namespace["count_reps"]
    from src.domain.models.pose import PoseLandmark
    if pose_dir is None:
        from src.adapters.pose.pose_landmarker import SavedVideoPoseReader
        import mediapipe
        if mediapipe.__version__ != "1.0.1":
            raise ValueError("팀 MediaPipe 1.0.1 환경에서 실행하세요.")
    report = {"purpose": "반복 누락 원인 확인용. 이전 코드로 최종 채점을 대체하지 않음.",
              "analysis_commit": reference, "previous_commit": PREVIOUS,
              "previous_counter_sha256": hashlib.sha256(source).hexdigest(), "sessions": {}}
    annotation = ROOT / "experiments/11/서준영/l15_human_annotations.md"
    for session, (marker, stem) in SESSIONS.items():
        video = input_dir / f"{stem}.mp4" if input_dir else None
        labels, _ = read_annotations(annotation, marker)
        if pose_dir:
            rows = read_landmarks(pose_dir / f"{stem}_pose.csv")
        else:
            previous_dir = Path.cwd()
            try:
                os.chdir(model.parent)
                poses = SavedVideoPoseReader(model.name).read(str(video))
            finally:
                os.chdir(previous_dir)
            rows = poses.landmarks
        before = [r for r in previous_counter(rows, source="final", side="left") if r.complete]
        after = [r for r in count_reps(rows, source="final", side="left") if r.complete]
        frames = {}
        for point in rows:
            frames.setdefault(point.frame, {})[point.landmark] = point
        ordered = sorted(frames)
        times = [next(iter(frames[f].values())).time_ms for f in ordered]
        enter, exit_, lean, limit = _thresholds([frames[f] for f in ordered[:REFERENCE_FRAMES]], 23)
        retained = {r.bottom_ms for r in after}
        details = []
        for candidate in before:
            ratio = _preparation_ratio(frames, ordered, times, candidate.start_ms, 23, lean, limit)
            matching = [r["index"] for r in labels if max(r["start"], candidate.start_ms) <
                        min(r["end"], candidate.end_ms)]
            details.append({"사람 반복 후보": ";".join(map(str, matching)),
                            "시작(ms)": candidate.start_ms, "최저점(ms)": candidate.bottom_ms,
                            "끝(ms)": candidate.end_ms, "준비 동작 비율": ratio,
                            "현재 유지": candidate.bottom_ms in retained})
        pose_path = (pose_dir or output) / f"{stem}_pose.csv"
        if not pose_dir:
            with pose_path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(PoseLandmark.__dataclass_fields__))
                writer.writeheader()
                writer.writerows(asdict(p) for p in rows)
        if details:
            with (output / f"{stem}_filter_diagnostic.csv").open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(details[0]))
                writer.writeheader()
                writer.writerows(details)
        report["sessions"][session] = {
            "human_count": len(labels), "before_count": len(before), "after_count": len(after),
            "before": [asdict(r) for r in before], "after": [asdict(r) for r in after],
            "standing_lean": lean, "preparation_limit": limit, "enter_y": enter, "exit_y": exit_,
            "candidates": details, "pose_sha256": hashlib.sha256(pose_path.read_bytes()).hexdigest(),
            "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest() if video else None,
            "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest() if model else None,
        }
        print(marker, "같은 좌표의 이전/현재 횟수", len(before), len(after))
        print([(r["사람 반복 후보"], round(r["준비 동작 비율"], 3) if r["준비 동작 비율"] is not None else None,
                r["현재 유지"]) for r in details])
    save(output / "repetition_change_diagnostic.json", report)


if __name__ == "__main__":
    main()
