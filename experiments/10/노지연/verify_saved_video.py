"""저장 영상과 6주차 좌표 CSV의 분석 결과를 비교한다.

py -3.12 -m experiments.10.노지연.verify_saved_video --input-dir C:/영상 --model C:/모델.task
"""

import argparse
from importlib import import_module
from pathlib import Path

from src.adapters.pose.pose_landmarker import SavedVideoPoseReader
from src.application.usecases.analyze_squat import AnalyzeSquat


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    args = parser.parse_args()
    week09 = import_module("experiments.09.윤재이.run_analyze_squat")
    analysis = AnalyzeSquat(SavedVideoPoseReader(args.model))
    baseline = AnalyzeSquat(week09.FakeReader())
    for name, expected in (("01_normal", 4), ("02_shallow", 5), ("03_occluded", 3)):
        progress = analysis.run(str(args.input_dir / f"{name}.mp4"))
        from_csv = baseline.run(name)
        assert progress.state == from_csv.state == "done", progress
        assert progress.rep_count == from_csv.rep_count == expected, progress
        assert analysis.repetitions == baseline.repetitions, name
        status = [(r.rep_index, r.item, r.status) for r in analysis.results]
        csv_status = [(r.rep_index, r.item, r.status) for r in baseline.results]
        matching = sum(a == b for a, b in zip(status, csv_status, strict=True))
        print(f"{name}: {progress.rep_count}회, 평가 판정 {matching}/{len(status)} 일치, "
              f"평가 전체 값 동일: {analysis.results == baseline.results}", flush=True)
    error = analysis.run(str(args.input_dir / "없는-영상.mp4"))
    assert error.state == "error", error


if __name__ == "__main__":
    main()
