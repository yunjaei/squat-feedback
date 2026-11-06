"""L09 재촬영의 영상 표시와 전체 합계 들림 판정을 반복 단위로 비교합니다."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from src.domain.models.pressure import PressureFrame
from src.domain.pressure.heel_lift import HeelLiftDetector
from src.domain.pressure.pressure_value import calculate_pressure_sum

FPS = 30
BASELINE_MS = 2000  # 기존 기록기의 기준 측정 구간
LIFT_RATIO = 0.50  # 임시값: 기존 판정 기준 유지
RECOVERY_RATIO = 0.80  # 임시값: 기존 회복 기준 유지
SYNC_GAP = '0:00:08:09'
SYNC_CONTACT = '0:00:09:03'
# 리뷰에서 같은 압력 하강으로 확인한 경계 사례입니다. 구간이나 동기값은 바꾸지 않습니다.
REVIEWED_BOUNDARY_EVENT = {9: 49468}
# 영상만 보고 먼저 표시한 시각. 마지막 추가 들림은 분석에서 제외합니다.
ANNOTATIONS = [
    (1, '정상', '0:00:12:12', '0:00:14:28', None, None),
    (2, '정상', '0:00:16:19', '0:00:19:06', None, None),
    (3, '정상', '0:00:20:29', '0:00:23:07', None, None),
    (4, '정상', '0:00:25:04', '0:00:27:15', None, None),
    (5, '정상', '0:00:30:08', '0:00:32:11', None, None),
    (6, '들림', '0:00:34:28', '0:00:37:23', '0:00:36:04', '0:00:37:14'),
    (7, '들림', '0:00:40:05', '0:00:42:05', '0:00:40:20', '0:00:41:26'),
    (8, '들림', '0:00:45:19', '0:00:47:22', '0:00:45:27', '0:00:47:18'),
    (9, '들림', '0:00:50:11', '0:00:52:08', '0:00:50:20', '0:00:51:24'),
    (10, '들림', '0:00:54:25', '0:00:56:29', '0:00:55:06', '0:00:56:12'),
]


def milliseconds(tc: str) -> int:
    h, m, s, f = map(int, tc.split(':'))
    if not (0 <= m < 60 and 0 <= s < 60 and 0 <= f < FPS):
        raise ValueError('잘못된 30fps 타임코드입니다.')
    return round((((h * 60 + m) * 60 + s) * FPS + f) * 1000 / FPS)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json-file', required=True, type=Path)
    parser.add_argument('--output-dir', required=True, type=Path)
    args = parser.parse_args()
    records = json.loads(args.json_file.read_text(encoding='utf-8'))
    frames = [PressureFrame.from_dict(x) for x in records]
    if not frames or any(a.time_ms > b.time_ms for a, b in zip(frames, frames[1:])):
        raise ValueError('압력 기록이 비어 있거나 시간 순서가 잘못됐습니다.')
    detector = HeelLiftDetector(lift_ratio=LIFT_RATIO, recovery_ratio=RECOVERY_RATIO)
    baseline_frames = [f for f in frames if f.time_ms < BASELINE_MS]
    baseline = detector.calibrate(calculate_pressure_sum(f) for f in baseline_frames)
    events = [f.time_ms for f in frames if f.time_ms >= BASELINE_MS and detector.update(calculate_pressure_sum(f))]
    if not events:
        raise ValueError('시작 동작에 대응할 센서 감지가 없습니다.')

    # 시작 동작의 첫 50% 감지를 영상의 첫 틈 발생에 맞춥니다.
    # 이 기준점은 평가 대상이 아니며 오프셋이 절대 지연을 뜻하지 않습니다.
    offset = milliseconds(SYNC_GAP) - events[0]
    mapped = [e + offset for e in events]
    rows = []
    used = {0}
    for number, kind, start, end, gap, contact in ANNOTATIONS:
        begin, finish = milliseconds(start), milliseconds(end)
        matched = [(i, t) for i, t in enumerate(mapped) if i != 0 and begin <= t <= finish]
        used.update(i for i, _ in matched)
        gap_ms = None if gap is None else milliseconds(gap)
        contact_ms = None if contact is None else milliseconds(contact)
        event_times = [t for _, t in matched]
        result = ('맞음' if not matched else '잘못 감지') if kind == '정상' else ('맞음' if matched else '놓침')
        boundary_event = REVIEWED_BOUNDARY_EVENT.get(number)
        if not matched and kind == '들림' and boundary_event in events:
            boundary_time = boundary_event + offset
            if boundary_time < begin:
                result = f'경계(구간 시작 {begin - boundary_time}ms 전 감지)'
        rows.append({'반복 번호':number,'동작':kind,'반복 시작(ms)':begin,'반복 끝(ms)':finish,
                     '틈이 보인 시각(ms)':gap_ms,'다시 닿은 시각(ms)':contact_ms,
                     '센서 감지 시각(ms)':'; '.join(map(str,event_times)),
                     '차이(ms)':'; '.join(str(t-gap_ms) for t in event_times) if gap_ms is not None else '',
                     '결과':result})
    end_of_test = milliseconds(ANNOTATIONS[-1][3])
    outside = [{'JSON time_ms':events[i],'영상 환산(ms)':mapped[i],
                '구분':'마지막 추가 동작·분석 제외' if mapped[i] > end_of_test else '반복 구간 밖 감지'}
               for i in range(1,len(events)) if i not in used]
    max_gap = max(b.time_ms-a.time_ms for a,b in zip(frames,frames[1:]))
    stats = {'fps':FPS,'frames':len(frames),'baseline_frame_count':len(baseline_frames),
             'baseline':baseline,'lift_threshold':baseline*LIFT_RATIO,'recovery_threshold':baseline*RECOVERY_RATIO,
             'sync_video_gap_ms':milliseconds(SYNC_GAP),'sync_json_event_ms':events[0],
             'offset_ms':offset,'sensor_events_json_ms':events,'sensor_events_video_ms':mapped,
             'max_record_interval_ms':max_gap,'rows':rows,'outside_events':outside}
    args.output_dir.mkdir(parents=True,exist_ok=True)
    with (args.output_dir/'l09_retake_result.csv').open('w',encoding='utf-8-sig',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    (args.output_dir/'l09_retake_calculation.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf-8')
    headings=['반복 번호','동작','반복 시작(ms)','반복 끝(ms)','틈이 보인 시각(ms)','다시 닿은 시각(ms)','센서 감지 시각(ms)','차이(ms)','결과']
    md=['# L09 재촬영 계산 결과','',
        f'- 영상 타임코드: {FPS}fps 기준. 영상 표시는 센서 결과와 대조하기 전에 작성됨.',
        f'- 기준 측정: 처음 {BASELINE_MS}ms의 전체 행렬 합계 평균 {baseline:.1f}. 들림 {LIFT_RATIO:.0%}, 회복 {RECOVERY_RATIO:.0%}는 기존 임시값.',
        f'- 동기 기준: 시작 동작 센서 감지 {events[0]}ms ↔ 영상 틈 발생 {milliseconds(SYNC_GAP)}ms.',
        f'- 시간 환산: 영상 시각 = JSON time_ms + {offset}ms. 시작 동작은 평가에서 제외함.',
        '- 시작 동작의 임계값 감지를 영상 틈 발생에 맞춘 상대 비교이므로 차이를 절대 센서 지연으로 해석하지 않음.',
        '- 반복 구간의 양 끝을 포함하며 별도 시간 허용 범위를 적용하지 않음.',
        '- 마지막 추가 들림은 10회차 종료 이후이므로 분석에서 제외함.','',
        '| '+' | '.join(headings)+' |','|'+'|'.join(['---']*len(headings))+'|']
    for row in rows:
        md.append('| '+' | '.join('—' if row[k] is None or row[k]=='' else str(row[k]) for k in headings)+' |')
    md += ['', '## 반복 구간 밖의 감지', '', '| JSON time_ms | 영상 환산(ms) | 구분 |','|---:|---:|---|']
    for row in outside: md.append('| '+' | '.join(map(str,row.values()))+' |')
    md += ['', '## 경계 사례와 기록 간격', '',
           '9회차 시작은 50,367ms이며, 구간 밖 감지가 50,300ms에 있어 시작보다 67ms 빠릅니다. 리뷰에서 이 감지 후 회복 없이 압력이 계속 떨어지는 같은 하강임을 확인했으므로 결과는 경계(구간 시작 67ms 전 감지)로 표시합니다. 구간 안 감지와 구별하며 구간이나 동기 값을 조정하지 않았습니다.',
           f'압력 프레임 사이 최대 간격은 {max_gap}ms입니다. 기록 간격이 일정하지 않으며, 계산된 ms가 그만큼의 측정 정밀도를 보장하지 않습니다.',
           '0~2초의 기준 측정 뒤에도 단기 압력 하강이 있어, 전체 기록에서 처음 90% 이하가 된 시점을 시작 동작으로 쓰지 않았습니다. 기존 시험용 +4,655ms 보정도 재사용하지 않았습니다.']
    (args.output_dir/'l09_retake_calculation.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
    print(json.dumps(stats,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
