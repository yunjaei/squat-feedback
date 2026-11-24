"""#165 전후의 기존 60회를 대조하고 추가된 ② 첫 반복만 따로 기록한다."""

import argparse
import csv
import json
from pathlib import Path

from .recalibrate_heel import OUT, read, sha
from .comparison_reporting import without_reporting, validate_reporting


def compare_reports(previous, current):
    if all('comparison_summary' in data for data in current['datasets'].values()):
        validate_reporting(current)
    if previous['criteria'] != current['criteria'] or previous['analysis_settings'] != current['analysis_settings']:
        raise AssertionError('평가·시간 설정이 바뀌었습니다.')
    old_sources, new_sources = previous['analysis_source_sha256'], current['analysis_source_sha256']
    if set(old_sources) != set(new_sources):
        raise AssertionError('분석 소스 목록이 바뀌었습니다.')
    for path in old_sources:
        if path != 'src/domain/repetition/count_reps.py' and old_sources[path] != new_sources[path]:
            raise AssertionError('운영 평가 소스 변경: '+path)
    if set(previous['datasets']) != set(current['datasets']):
        raise AssertionError('자료 목록이 바뀌었습니다.')
    added = None
    unchanged = 0
    for name, original in previous['datasets'].items():
        old = without_reporting(original)
        new = without_reporting(current['datasets'][name])
        if name != '02_heel_lift':
            if old != new:
                raise AssertionError('기존 결과 변경: '+name)
            unchanged += len(old['rows'])
            continue
        computed = {'repetitions', 'assessment', 'rows', 'sensor_events_outside_auto_intervals'}
        if {k:v for k,v in old.items() if k not in computed} != {k:v for k,v in new.items() if k not in computed}:
            raise AssertionError('② 입력·메타데이터 변경')
        if (len(old['repetitions']), len(new['repetitions']), len(old['assessment']),
                len(new['assessment']), len(old['rows']), len(new['rows'])) != (4, 5, 16, 20, 4, 5):
            raise AssertionError('예상한 한 반복 이외의 개수 변경')
        old_reps = {(r['start_ms'], r['end_ms']): r for r in old['repetitions']}
        new_reps = {(r['start_ms'], r['end_ms']): r for r in new['repetitions']}
        if set(new_reps)-set(old_reps) != {(3233, 4700)} or not set(old_reps) <= set(new_reps):
            raise AssertionError('예상한 첫 반복 이외의 구간 변경')
        added = new_reps[(3233, 4700)]
        for interval, old_rep in old_reps.items():
            new_rep = new_reps[interval]
            if {**new_rep, 'rep_index':old_rep['rep_index']} != old_rep:
                raise AssertionError('기존 반복 구간 변경')
            old_assessment = [a for a in old['assessment'] if a['rep_index'] == old_rep['rep_index']]
            new_assessment = [{**a, 'rep_index':old_rep['rep_index']} for a in new['assessment']
                              if a['rep_index'] == new_rep['rep_index']]
            if old_assessment != new_assessment:
                raise AssertionError('기존 반복 평가 변경')
            old_row = next(r for r in old['rows'] if r['rep'] == old_rep['rep_index'])
            new_row = next(r for r in new['rows'] if r['rep'] == new_rep['rep_index'])
            if old_row != {**new_row, 'rep':old_rep['rep_index']}:
                raise AssertionError('기존 반복 비교표 변경')
            unchanged += 1
        outside = [t for t in old['sensor_events_outside_auto_intervals'] if not 3233 <= t < 4700]
        if outside != new['sensor_events_outside_auto_intervals']:
            raise AssertionError('센서 구간 밖 목록의 예상 밖 변경')
    if added is None:
        raise AssertionError('추가 반복 없음')
    data = current['datasets']['02_heel_lift']
    return {'merged_repetition_commit':'4253d464c4d554a30d0f2eb3bd413ccc3aac80e9',
            'unchanged_repetitions':unchanged, 'added_repetition':added,
            'added_assessment':[a for a in data['assessment'] if a['rep_index'] == added['rep_index']],
            'added_row':next(r for r in data['rows'] if r['rep'] == added['rep_index']),
            'numbering_note':'②의 기존 자동 1..4는 새 자동 2..5. 실제 반복 번호와 구분함.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=OUT)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    previous_path, current_path = OUT/'pre165.json', output/'current.json'
    previous, current = read(previous_path), read(current_path)
    report = compare_reports(previous, current)
    report.update({'previous_json_sha256':sha(previous_path), 'current_json_sha256':sha(current_path),
                   'generator_sha256':sha(Path(__file__))})
    (output/'pr165_added_repetition.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    rows = current['datasets']['02_heel_lift']['rows']
    with (output/'02_heel_lift_sensor_comparison.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print('기존',report['unchanged_repetitions'],'회 동일, 추가 반복:',report['added_row'])


if __name__ == '__main__':
    main()
