"""저장소 루트에서 py -3.12 -m experiments.08.노지연.verify_pose 로 실행."""

import argparse
import csv
from dataclasses import asdict, fields
import hashlib
import json
from pathlib import Path

import cv2
import mediapipe as mp

from src.adapters.pose.pose_landmarker import iter_video_landmarks
from src.domain.models.pose import PoseLandmark


ROOT = Path(__file__).resolve().parents[3]
CSV_FIELDS = [field.name for field in fields(PoseLandmark)]
VIDEO_NAMES = ("01_normal", "02_shallow", "03_occluded")


def verify_video(video_path, model_path, output_dir):
    output_path = output_dir / f"{video_path.stem}_pose.csv"
    frame_count = missed = out_of_bounds = 0
    with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        stream = iter_video_landmarks(video_path, model_path)
        try:
            for rows in stream:
                assert rows[0].frame == frame_count
                assert rows[0].time_ms >= 0
                if rows[0].landmark is None:
                    assert len(rows) == 1
                    assert all(getattr(rows[0], key) is None for key in CSV_FIELDS[2:])
                    missed += 1
                else:
                    assert [row.landmark for row in rows] == list(range(33))
                    assert all(row.frame == frame_count and row.time_ms == rows[0].time_ms
                               for row in rows)
                    out_of_bounds += sum(not (0 <= row.x <= 1 and 0 <= row.y <= 1)
                                         for row in rows)
                for row in rows:
                    data = asdict(row)
                    for key in ("x", "y", "z", "visibility"):
                        if data[key] is not None:
                            data[key] = f"{data[key]:.6f}"
                    writer.writerow(data)
                frame_count += 1
        finally:
            stream.close()
    baseline = ROOT / "experiments/06/노지연/outputs" / output_path.name
    with baseline.open(encoding="utf-8-sig", newline="") as old_handle:
        old_rows = list(csv.DictReader(old_handle))
    with output_path.open(encoding="utf-8-sig", newline="") as new_handle:
        new_rows = list(csv.DictReader(new_handle))
    assert len(old_rows) == len(new_rows), "6주차와 출력 행 수가 다릅니다."
    assert all(all(old[key] == new[key] for key in ("frame", "time_ms", "landmark"))
               for old, new in zip(old_rows, new_rows)), "프레임·시각·미검출 구성이 다릅니다."
    changed = sum(old != new for old, new in zip(old_rows, new_rows))
    with video_path.open("rb") as handle:
        source_hash = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"source": video_path.name, "frames": frame_count,
            "missed_frames": missed, "rows": len(new_rows),
            "changed_rows_vs_week06": changed,
            "xy_out_of_bounds_rows": out_of_bounds,
            "sha256": source_hash}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path.home() / "Downloads")
    parser.add_argument("--model", type=Path,
                        default=Path.home() / "Downloads/pose_landmarker_full.task")
    parser.add_argument("--output-dir", type=Path,
                        default=Path(__file__).parent / "outputs/pose")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for name in VIDEO_NAMES:
        result = verify_video(args.input_dir / f"{name}.mp4", args.model, args.output_dir)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
    summary = {"mediapipe": mp.__version__, "opencv": cv2.__version__, "videos": results}
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
