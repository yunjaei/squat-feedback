"""원본 영상의 기준·최대 상승 장면에 왼쪽 발 관절을 겹쳐 확인한다."""

import importlib
import json
from pathlib import Path

import cv2
import numpy as np

from .recalibrate_heel import ROOT, OUT


def main():
    report = json.loads((OUT/'before.json').read_text(encoding='utf-8'))
    read = importlib.import_module('experiments.09.오윤식.measure_rise').read_landmarks
    for name, rep_index in [('week12_02', 1), ('week12_04', 2), ('06_heel_lift_scoring', 3)]:
        data = report['datasets'][name]
        row = data['rows'][rep_index-1]
        l15 = name.startswith('06')
        pose = ROOT/'experiments/11/오윤식/outputs/l15'/f'{name}_pose.csv' if l15 else OUT/f'{name}_pose.csv'
        video = ROOT.parent/'영상확인'/('l15-inputs' if l15 else 'week12-heel-inputs')/f'{name}.mp4'
        points = read(pose)
        frames = {}
        for p in points:
            frames.setdefault(p.time_ms, {})[p.landmark] = p
        capture = cv2.VideoCapture(str(video))
        panels = []
        for wanted in [row['start_ms']-750, row['peak_ms']]:
            t = min(frames, key=lambda t: abs(t-wanted))
            frame_points = frames[t]
            frame_no = next(iter(frame_points.values())).frame
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_no)
            ok, image = capture.read()
            if not ok:
                raise RuntimeError('원본 장면을 읽지 못했습니다.')
            h, w = image.shape[:2]
            coordinates = {k: (round(frame_points[k].x*w), round(frame_points[k].y*h)) for k in (25,27,29,31)}
            for k, position in coordinates.items():
                cv2.circle(image, position, 3, (0,0,255) if k == 29 else (0,255,0), -1)
                cv2.putText(image, str(k), (position[0]+5, position[1]-5), cv2.FONT_HERSHEY_SIMPLEX,.45,(0,0,255) if k==29 else (0,255,0),1)
            center_x = round(sum(p[0] for p in coordinates.values())/4)
            bottom_y = min(h, max(p[1] for p in coordinates.values())+70)
            top_y = max(0, bottom_y-400)
            left = max(0,min(w-340,center_x-170))
            crop = image[top_y:bottom_y, left:left+340]
            cv2.putText(crop,f'{t}ms frame {frame_no}',(8,20),cv2.FONT_HERSHEY_SIMPLEX,.5,(255,255,255),1)
            panels.append(crop)
        capture.release()
        output = OUT/f'{name}_rep{rep_index}_diagnostic.png'
        cv2.imencode('.png', np.concatenate(panels,axis=1))[1].tofile(str(output))
        print(output.name)


if __name__ == '__main__':
    main()
