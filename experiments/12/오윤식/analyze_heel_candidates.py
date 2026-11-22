"""문턱값 후보의 정상 오검출·들림 누락을 나란히 기록한다. 운영 기준을 자동 선택하지 않는다."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from .recalibrate_heel import ROOT, OUT, read, sha


def labelled_rows(report):
    return [{**row, 'expected_lift': row['human'] == '들림', 'label_source': '사람 반복 표시'}
            if row['human'] in ('정상', '들림') else
            {**row, 'expected_lift': False, 'label_source': '#162 정상 수행 관찰'}
            for data in report['datasets'].values() for row in data['rows']
            if row['human'] in ('정상', '들림') or row['normal_session_observation']]


def evaluate(rows, threshold):
    groups = defaultdict(lambda: {'정상 수': 0, '들림 수': 0, '정상 오검출': 0, '들림 누락': 0, '보류': 0})
    for row in rows:
        count = groups[row['video']]
        count['들림 수' if row['expected_lift'] else '정상 수'] += 1
        if row['value'] is None:
            count['보류'] += 1
        elif row['expected_lift'] and row['value'] <= threshold:
            count['들림 누락'] += 1
        elif not row['expected_lift'] and row['value'] > threshold:
            count['정상 오검출'] += 1
    return dict(groups)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=OUT,
                        help='current.json을 읽고 후보 분석 결과를 쓸 폴더')
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    source = output_dir/'current.json'
    rows = labelled_rows(read(source))
    values = sorted({r['value'] for r in rows if r['value'] is not None})
    # 판정 경계는 good <= limit, improve > limit이다. 0 및 모든 관측값으로 가능한 분할을 모두 검사한다.
    thresholds = sorted({0, .1, .13, .15, .18, .20, .23, .3, .4, .6, *values})
    candidates = []
    flat = []
    for threshold in thresholds:
        groups = evaluate(rows, threshold)
        total = {key: sum(g[key] for g in groups.values()) for key in next(iter(groups.values()))}
        candidates.append({'threshold': threshold, 'total': total, 'datasets': groups})
        flat.extend({'threshold': threshold, 'video': name, **group} for name, group in groups.items())
    lifts = [r['value'] for r in rows if r['video'] == '06_heel_lift_scoring']
    normals = [r['value'] for r in rows if r['video'].startswith('week12_')]
    report = {'purpose': '문턱값만 조정할 때의 트레이드오프. 같은 조정 자료에서의 결과이며 정확도 추정이 아님.',
              'generator_sha256': sha(Path(__file__)),
              'current_json_sha256': sha(source), 'rows': len(rows), 'candidates': candidates,
              'decision': '운영 문턱값 변경을 채택하지 않음. ⑥ 들림 값이 #162 정상 값보다 낮아 동시 분리 불가.',
              'six_lift_range': [min(lifts), max(lifts)],
              'normal25_range': [min(normals), max(normals)],
              'detect_all_six_requires_threshold_below': min(lifts),
              'avoid_all_normal25_false_positives_requires_threshold_at_least': max(normals)}
    (output_dir/'threshold_candidates.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    with (output_dir/'threshold_candidates.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(flat[0]))
        writer.writeheader()
        writer.writerows(flat)
    history = {}
    current = read(source)
    for name in ('05_normal_scoring', '06_heel_lift_scoring'):
        previous_path = ROOT/'experiments/11/오윤식/outputs/l15'/f'{name}_l15.json'
        previous = read(previous_path)
        previous_camera = previous['camera_reanalysis']
        now = current['datasets'][name]
        old_reps = {(r['start_ms'], r['end_ms']): r for r in previous_camera['repetitions'] if r['complete']}
        changed_rows = []
        for rep in now['repetitions']:
            if not rep['complete']:
                continue
            old = old_reps.get((rep['start_ms'], rep['end_ms']))
            assessment = [a for a in now['assessment'] if a['rep_index'] == rep['rep_index']]
            before = [a for a in previous_camera['assessments'] if old and a['rep_index'] == old['rep_index']]
            # ⑥의 번호가 1..4에서 3..6으로 바뀐 차이와 수치·근거 변경을 구분한다.
            unchanged = bool(old) and [{k:v for k,v in a.items() if k != 'rep_index'} for a in before] == [
                {k:v for k,v in a.items() if k != 'rep_index'} for a in assessment]
            changed_rows.append({'current_rep': rep['rep_index'], 'start_ms': rep['start_ms'], 'end_ms': rep['end_ms'],
                         'old_rep': old['rep_index'] if old else None, 'all_four_assessments_equal_except_index': unchanged if old else None})
        history[name] = {'previous_file_sha256': sha(previous_path), 'previous_summary': previous['summary'],
                         'current_summary': now['comparison']['summary'], 'rows': changed_rows}
    (output_dir/'l15_changes.json').write_text(json.dumps(history, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('비교 자료',len(rows),'회',report['decision'])
    for c in candidates:
        if c['threshold'] in (0, .1, .13, .15, .18, .20, .23, .3, .4, .6):
            print(c['threshold'],c['total'])


if __name__ == '__main__':
    main()
