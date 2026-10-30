"""6주차 파일을 카메라처럼 읽어 녹화·실시간 인식한다. RecordSquat은 사용하지 않는다.

예: py -3.12 experiments/09/노지연/verify_video_adapters.py --input-dir C:/영상 --model C:/모델.task
--video-dir에는 공유 폴더 결과 영상/09/노지연 경로를 넘길 수 있다.
"""

import argparse
import csv
from pathlib import Path
import sys
from time import perf_counter
from uuid import uuid4

import cv2
import mediapipe as mp

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.adapters.video.camera import Camera
from src.adapters.video.recorder import Recorder
from src.adapters.pose.live_pose import PoseRecognizer
from src.domain.repetition.count_reps import count_reps


def verify(name, input_dir, video_dir, model):
    source = input_dir / f'{name}.mp4'
    metadata = cv2.VideoCapture(str(source))
    try:
        if not metadata.isOpened():
            raise OSError(f'시험 영상을 열 수 없습니다: {source}')
        fps = metadata.get(cv2.CAP_PROP_FPS)
        expected_frames = round(metadata.get(cv2.CAP_PROP_FRAME_COUNT))
        size = (round(metadata.get(cv2.CAP_PROP_FRAME_WIDTH)), round(metadata.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    finally:
        metadata.release()
    camera = Camera(source)
    recorder = Recorder(video_dir, fps=fps)  # 임시값: 시험에서는 원본과 같은 fps를 사용(Q15)
    recognizer = PoseRecognizer(model)
    session_id = f'{name}_{uuid4().hex[:8]}'
    rows = []
    frames = missed = 0
    started = perf_counter()
    recording_started = recording_finished = False
    try:
        camera.open(session_id)
        recorder.start(session_id)
        recording_started = True
        while (frame := camera.read()) is not None:
            assert frame.frame == frames and frame.session_id == session_id
            assert frame.time_ms == round(frames * 1000 / fps)
            recorder.write(frame)
            points = recognizer.recognize(frame)
            assert len(points) in (1, 33)
            assert all(p.frame == frame.frame and p.time_ms == frame.time_ms for p in points)
            if points[0].landmark is None:
                assert len(points) == 1
                assert all(getattr(points[0], key) is None for key in ('x', 'y', 'z', 'visibility'))
                missed += 1
            else:
                assert [p.landmark for p in points] == list(range(33))
            rows.extend(points)
            frames += 1
        assert frames == expected_frames, (frames, expected_frames)
        assert camera.read() is None
        video_path = recorder.finish()
        recording_finished = True
    finally:
        camera.close()
        recognizer.close()
        if recording_started and not recording_finished:
            try:
                recorder.finish()
            except OSError:
                pass
    elapsed = perf_counter() - started
    playback = cv2.VideoCapture(video_path)
    decoded = 0
    try:
        output_fps = playback.get(cv2.CAP_PROP_FPS)
        output_size = (round(playback.get(cv2.CAP_PROP_FRAME_WIDTH)), round(playback.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        while playback.read()[0]:
            decoded += 1
    finally:
        playback.release()
    assert decoded == frames and size == output_size
    assert abs(decoded / output_fps - frames / fps) <= 1 / fps
    result = dict(영상=name, 입력_장면=frames, 재생_장면=decoded,
                  원본_fps=round(fps, 6), 기록_fps=round(output_fps, 6),
                  인식_미검출=missed, 가까운_왼쪽_완료=sum(r.complete for r in count_reps(rows)),
                  파일_처리_fps=round(frames / elapsed, 2),
                  녹화_재생='통과', 시간축='통과', 영상_파일=Path(video_path).name)
    print(result, flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', required=True, type=Path)
    parser.add_argument('--model', required=True, type=Path)
    parser.add_argument('--video-dir', type=Path, default=Path(__file__).parent / 'outputs/recordings')
    args = parser.parse_args()
    print(f'Python {sys.version.split()[0]} / MediaPipe {mp.__version__} / OpenCV {cv2.__version__}', flush=True)
    results = [verify(name, args.input_dir, args.video_dir, args.model)
               for name in ('01_normal', '02_shallow', '03_occluded')]
    with Path(__file__).with_name('video_adapter_results.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)


if __name__ == '__main__':
    main()
