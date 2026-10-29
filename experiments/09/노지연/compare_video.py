"""새 촬영 영상에서 가까운 왼쪽 골반과 양쪽 평균의 반복 횟수를 비교한다."""

import argparse
import csv
from dataclasses import asdict, fields, replace
import json
from pathlib import Path
import sys
from time import perf_counter

import cv2
import mediapipe as mp

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.adapters.pose.pose_landmarker import iter_video_landmarks
from src.domain.models.pose import PoseLandmark
from src.domain.repetition.count_reps import count_reps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--video', required=True, type=Path)
    parser.add_argument('--model', required=True, type=Path)
    parser.add_argument('--output-dir', type=Path, default=Path(__file__).parent / 'outputs')
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rows, average_rows = [], []
    missed = frames = 0
    started = perf_counter()
    for points in iter_video_landmarks(args.video, args.model):
        frames += 1
        missed += points[0].landmark is None
        rows.extend(points)
        by_id = {r.landmark: r for r in points}
        left, right = by_id.get(23), by_id.get(24)
        for row in points:
            if row.landmark == 23:
                y = (left.y + right.y) / 2 if left.y is not None and right and right.y is not None else None
                row = replace(row, y=y)
            average_rows.append(row)
    elapsed = perf_counter() - started
    left_reps = count_reps(rows)
    average_reps = count_reps(average_rows)
    with (args.output_dir / 'new_video_pose.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=[f.name for f in fields(PoseLandmark)])
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)
    result = {
        'source': args.video.name, 'python': sys.version.split()[0],
        'mediapipe': mp.__version__, 'opencv': cv2.__version__,
        'frames': frames, 'missed_frames': missed,
        'processing_seconds': round(elapsed, 3), 'file_processing_fps': round(frames / elapsed, 2),
        'left_complete': sum(rep.complete for rep in left_reps),
        'average_complete': sum(rep.complete for rep in average_reps),
        'left_repetitions': [asdict(rep) for rep in left_reps],
        'average_repetitions': [asdict(rep) for rep in average_reps],
    }
    result['limitations'] = [
        '기존 iter_video_landmarks의 고정 fps 기준 시간축 사용. 가변 fps 실시간 정렬은 확인하지 않음',
        '파일 분석 속도이며 실제 웹캠 처리 FPS는 확인하지 않음',
        '가까운 쪽을 왼쪽으로 가정. 좌우 반전 영상 여부는 확인하지 않음',
    ]
    (args.output_dir / 'new_video_comparison.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
