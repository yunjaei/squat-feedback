"""LearnOpenCV 예제의 Upload Video 화면과 같은 순서로 영상을 처리하며 상태 변화를 기록한다.

사용법 (venv-lo의 Python으로 실행):
    venv-lo\\Scripts\\python -I trace_learnopencv.py <예제 폴더> <영상 파일> <결과 폴더>

예제 화면(pages/2_ ⬆️_Upload_Video.py)과 같은 점:
    Beginner 기준값, ProcessFrame을 만든 뒤 get_mediapipe_pose() 기본값을 불러오는 순서,
    BGR→RGB 변환 후 한 장씩 처리
다른 점:
    화면에 띄우지 않는다. 장면 저장은 처리가 모두 끝난 뒤에 해서 처리 시간에 섞이지 않게 했다.
    그래도 화면에 띄우는 시간이 빠지므로 처리 속도(실제 걸린 시간)는 예제 화면과 다르다.
"""
import csv
import os
import sys
import time

import cv2

if len(sys.argv) != 4:
    print('사용법: python -I trace_learnopencv.py <예제 폴더> <영상 파일> <결과 폴더>')
    sys.exit(1)

example_dir, video_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
if not os.path.isfile(os.path.join(example_dir, 'process_frame.py')):
    print(f'예제 폴더에 process_frame.py가 없습니다: {example_dir}')
    sys.exit(1)
sys.path.insert(0, os.path.abspath(example_dir))

from process_frame import ProcessFrame  # noqa: E402
from thresholds import get_thresholds_beginner  # noqa: E402
from utils import get_mediapipe_pose  # noqa: E402

vf = cv2.VideoCapture(video_path)
if not vf.isOpened():
    print(f'영상을 열 수 없습니다: {video_path}')
    sys.exit(1)
fps = vf.get(cv2.CAP_PROP_FPS)
if fps <= 0:
    print(f'영상의 초당 프레임 수를 알 수 없습니다: {video_path}')
    sys.exit(1)

os.makedirs(out_dir, exist_ok=True)
name = os.path.splitext(os.path.basename(video_path))[0]

processor = ProcessFrame(thresholds=get_thresholds_beginner())
pose = get_mediapipe_pose()
st = processor.state_tracker

rows = []
snapshots = []  # (파일 이름, 장면). 처리가 끝난 뒤 한꺼번에 저장한다.
prev_counts = (0, 0)
last_frame = None
idx = 0
t_start = time.perf_counter()

while True:
    ret, frame = vf.read()
    if not ret:
        break
    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    out_frame, sound = processor.process(frame, pose)

    counts = (st['SQUAT_COUNT'], st['IMPROPER_SQUAT'])
    rows.append({
        'frame': idx,
        'video_sec': round(idx / fps, 2),
        'wall_sec': round(time.perf_counter() - t_start, 2),
        'curr_state': st['curr_state'],
        'state_seq': '-'.join(st['state_seq']),
        'correct': counts[0],
        'incorrect': counts[1],
        'sound': sound or '',
    })

    # 개수가 바뀐 순간의 화면을 기억해 둔다.
    if counts != prev_counts:
        snapshots.append((f'{name}_f{idx:04d}_C{counts[0]}_I{counts[1]}.png', out_frame.copy()))
        prev_counts = counts

    last_frame = out_frame
    idx += 1

wall = time.perf_counter() - t_start
vf.release()

if not rows:
    print(f'영상에서 프레임을 하나도 읽지 못했습니다: {video_path}')
    sys.exit(1)

snapshots.append((f'{name}_f{idx - 1:04d}_last.png', last_frame))
for file_name, img in snapshots:
    cv2.imwrite(os.path.join(out_dir, file_name), img[..., ::-1])

with open(os.path.join(out_dir, f'{name}_trace.csv'), 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)

print(f'{name}: {idx} frames, fps={fps:.2f}, wall={wall:.1f}s, '
      f'final CORRECT={st["SQUAT_COUNT"]} INCORRECT={st["IMPROPER_SQUAT"]}')
for r in rows:
    if r['sound']:
        print(f"  frame {r['frame']} ({r['video_sec']}s): sound={r['sound']} "
              f"C={r['correct']} I={r['incorrect']}")
