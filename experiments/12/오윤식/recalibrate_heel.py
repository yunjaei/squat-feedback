"""12주차 조정 자료를 같은 좌표·현재 반복 구간으로 재평가한다. 독립 채점이 아니다."""

import argparse
import csv
import hashlib
import importlib
import json
import subprocess
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from statistics import median

from src.domain.assessment.evaluate import assess_repetitions, TemporaryCriteria
from src.domain.repetition.count_reps import count_reps
from . import comparison_reporting as reporting

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / 'outputs/heel'
# 비교할 운영 분석 코드와 결과 생성 도구의 출처를 구분한다.
ANALYSIS_SOURCES = ('src/domain/assessment/evaluate.py',
                    'src/domain/assessment/measurements.py',
                    'src/domain/repetition/count_reps.py')
ANALYSIS_SETTINGS = {'side': 'left', 'repetition_source': 'final',
                     'interval_start_inclusive': True, 'interval_end_exclusive': True,
                     'sensor_extra_offset_ms': 0}
old = importlib.import_module('experiments.11.오윤식.compare_heel')
l15 = importlib.import_module('experiments.11.오윤식.rehearse_l15')
compare = importlib.import_module('experiments.11.오윤식.prepare_l15').build_comparison


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def datasets():
    for name, pose in old.inputs().items():
        meta = pose.with_name(pose.stem + '_metadata.json')
        sensor = ROOT / 'experiments/10/서준영/baseline_comparison.json' if name == 'l09' else None
        yield name, pose, read(meta), old.labels_for(name), sensor
    for name, marker in [('05_normal_scoring', '⑤'), ('06_heel_lift_scoring', '⑥')]:
        folder = ROOT / 'experiments/11/오윤식/outputs/l15'
        previous = read(folder / (name + '_l15.json'))
        meta = {**previous['video'], 'model_sha256': previous['model']['sha256'],
                'video_sha256': previous['input_sha256'][name+'.mp4'],
                'python': '3.12.10', 'mediapipe': '1.0.1',
                'pose_provenance': '11주차 공식 제출 좌표 재사용. 원본 입력 해시는 당시 생성 결과에서 읽음.'}
        labels, _ = l15.read_annotations(ROOT / 'experiments/11/서준영/l15_human_annotations.md', marker)
        yield name, folder / (name + '_pose.csv'), meta, labels, folder / 'inputs' / (name + '_alert.json')
    sessions = ['1da36f455b6544e2aa26bacf6def180a', 'da1357f6dc1f45aeaebf17521c26864f',
                '652512b22140411a94240b7e20dbe51b', '75f594a916e34243aa26b0c1d9c8205d',
                '07d5cf187d97434bbcd5d2c62a534fc6']
    for name, sensor in [('02_heel_lift', ROOT.parent / '영상확인/week12-heel-inputs/02_heel_lift_alert.json'),
                         *[(f'week12_{i:02}', ROOT / 'experiments/12/서준영' / (s + '_alert.json'))
                           for i, s in enumerate(sessions, 1)]]:
        pose = OUT / (name + '_pose.csv')
        yield name, pose, read(pose.with_name(pose.stem + '_metadata.json')), [], sensor


def diagnostic(points, rep, width, height):
    frames = {}
    for p in points:
        frames.setdefault(p.time_ms, {})[p.landmark] = p
    baseline = [v for t, v in frames.items() if rep.start_ms-1000 <= t < rep.start_ms-500 and 29 in v and 31 in v]
    selected = [(t, v) for t, v in frames.items() if rep.start_ms <= t < rep.end_ms and all(k in v for k in (27, 29, 31))]
    def distance(a, b):
        return ((width*(a.x-b.x))**2 + (height*(a.y-b.y))**2)**.5
    if not baseline or not selected:
        return {}
    t, peak = min(selected, key=lambda pair: pair[1][29].y)
    length = median(distance(v[29], v[31]) for v in baseline)
    return {'peak_ms': t, 'baseline_length_px': length,
            'peak_ankle_heel_over_foot': distance(peak[27], peak[29])/distance(peak[29], peak[31]),
            'peak_length_over_baseline': distance(peak[29], peak[31])/length,
            'peak_heel_toe_y_over_baseline': (peak[31].y-peak[29].y)*height/length,
            'baseline_heel_toe_y_over_baseline': median((v[31].y-v[29].y)*height for v in baseline)/length}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', required=True, choices=['before', 'current'])
    parser.add_argument('--limit', type=float, default=None)
    parser.add_argument('--output-dir', type=Path, default=OUT,
                        help='생성 결과 폴더. 좌표 입력과 before.json은 기존 폴더에서 읽습니다.')
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / (args.phase + '.json')
    if args.phase == 'before' and (output.exists() or subprocess.run(
            ['git', 'diff', '--quiet', 'HEAD', '--', 'src/domain/assessment'], cwd=ROOT).returncode):
        raise RuntimeError('수정 전 결과는 변경 없는 코드로 한 번만 저장합니다.')
    report = {'purpose': '12주차 조정 자료 재평가. 최종 정확도 검증이 아님.',
              'head_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'criteria': asdict(TemporaryCriteria() if args.limit is None else TemporaryCriteria(heel_lift_max=args.limit)),
              'analysis_settings': dict(ANALYSIS_SETTINGS),
              'source_sha256': {}, 'datasets': {},
              'interval_rule': '시작 포함·끝 제외 [start_ms, end_ms)',
              'sensor_extra_offset_ms': 0,
              'limits': ['L08은 원시 압력 파일의 영상 동기·기준 구간을 이번에 확정하지 못해 센서 비교 불가. 소리를 센서로 대체하지 않음.',
                         '11주차 ②는 사람 표시 없음. #165 반영 뒤 자동 5회를 센서와만 비교하며 사람 표시를 만들지 않음.',
                         '#162는 정상 수행 25회 촬영 관찰이다. 프레임별 사람 표시와 구분함.',
                         '#162 시도 4·5(나)는 시작 2초에 움직여 기준 압력을 오염시킬 수 있으므로 센서 판정 비교에서 제외함.',
                         '⑥ 센서 15797ms는 사람 5회 시작 15833ms보다 36ms 앞임. 경계를 이동하지 않음.',
                         '모든 자료는 조정용으로 열어 본 자료이며 독립 정확도 평가가 아님.']}
    for path in [Path(__file__), Path(reporting.__file__), *sorted((ROOT/'src/domain/assessment').glob('*.py')),
                 ROOT/'src/domain/repetition/count_reps.py', ROOT/'src/adapters/pose/pose_landmarker.py',
                 ROOT/'experiments/11/오윤식/extract_poses.py',
                 Path(old.__file__), Path(l15.__file__), Path(importlib.import_module('experiments.11.오윤식.prepare_l15').__file__)]:
        report['source_sha256'][path.relative_to(ROOT).as_posix()] = sha(path)
    report['analysis_source_sha256'] = {name: report['source_sha256'][name] for name in ANALYSIS_SOURCES}
    report['generation_source_sha256'] = {name: value for name, value in report['source_sha256'].items()
                                          if name not in ANALYSIS_SOURCES}
    flat = []
    for name, pose, metadata, labels, sensor in datasets():
        video_folder = ROOT.parent / '영상확인'
        video = (video_folder/'l08_trial.mp4' if name == 'l08' else
                 video_folder/'09_test2.mp4' if name == 'l09' else
                 video_folder/'l15-inputs'/f'{name}.mp4' if labels else
                 video_folder/'week12-heel-inputs'/f'{name}.mp4')
        if sha(video) != metadata['video_sha256']:
            raise RuntimeError(f'{name}: 원본 영상 해시가 좌표 출처와 다릅니다.')
        if sha(video_folder/'pose_landmarker_full.task') != metadata['model_sha256']:
            raise RuntimeError(f'{name}: 모델 해시가 좌표 출처와 다릅니다.')
        points = old.read_landmarks(pose)
        reps = count_reps(points, source=ANALYSIS_SETTINGS['repetition_source'], side=ANALYSIS_SETTINGS['side'])
        results = assess_repetitions(points, reps, width=metadata['width'], height=metadata['height'], side=ANALYSIS_SETTINGS['side'],
                                     criteria=TemporaryCriteria() if args.limit is None else TemporaryCriteria(heel_lift_max=args.limit))
        events = read(sensor)['새 기준 이벤트_영상ms'] if name == 'l09' else read(sensor)['lift_ms'] if sensor else []
        if (any(not isinstance(t, int) or isinstance(t, bool) or t < 0 for t in events)
                or any(a >= b for a, b in zip(events, events[1:]))):
            raise ValueError(f'{name}: 센서 감지 시각이 올바르지 않습니다.')
        available = sensor is not None and name not in ('week12_04', 'week12_05')
        if sensor and name != 'l09' and (read(sensor).get('baseline') is None or read(sensor).get('message')):
            raise ValueError(f'{name}: 센서 기준·오류 상태를 확인해야 합니다.')
        comparisons = compare(labels, [asdict(r) for r in reps], [asdict(r) for r in results], events,
                              sensor_available=available) if labels else None
        rows = []
        for rep in reps:
            if not rep.complete:
                continue
            heel = next(r for r in results if r.rep_index == rep.rep_index and r.item == 'heel_lift')
            selected_events, auto_comparison = reporting.automatic_comparison(
                heel.status, rep.start_ms, rep.end_ms, events, available=available)
            paired = [r for r in comparisons['rows'] if r['자동 시작(ms)'] == rep.start_ms
                      and r['자동 끝(ms)'] == rep.end_ms] if comparisons else []
            human = next((r for r in labels if len(paired) == 1 and r['index'] == paired[0]['사람 반복']), None)
            row = {'video': name, 'rep': rep.rep_index, 'start_ms': rep.start_ms, 'end_ms': rep.end_ms,
                   'human': human['kind'] if human else '미표시',
                   'camera_human_comparison': ('보류' if heel.status == 'withheld' else
                       '일치' if (heel.status == 'improve') == (human['kind'] == '들림') else '불일치') if human else '사람 표시 없음',
                   'normal_session_observation': name.startswith('week12_'),
                   'status': heel.status, 'value': heel.measurement.value if heel.measurement else None,
                   'sensor_available': available,
                   'sensor_events_auto_interval': selected_events,
                   'camera_sensor_comparison_auto_interval': auto_comparison,
                   **diagnostic(points, rep, metadata['width'], metadata['height'])}
            rows.append(row)
        rows = reporting.annotate_rows(name, rows, events, available=available)
        flat.extend(rows)
        report['datasets'][name] = {'pose_sha256': sha(pose), 'video_metadata': metadata,
            'sensor_sha256': sha(sensor) if sensor else None, 'sensor_events': events if available else None,
            'sensor_recorded_events': events if sensor else None,
            'sensor_unavailable_reason': ('시작 방법 나: 기준값 측정 중 움직임. #158 지시로 센서 비교 제외.'
                if name in ('week12_04', 'week12_05') else 'L08 기준·동기 조건 미확정.' if not available else None),
            'input_video_hash_verified': True, 'input_model_hash_verified': True,
            'repetitions': [asdict(r) for r in reps], 'assessment': [asdict(r) for r in results],
            'labels': labels, 'comparison': comparisons, 'rows': rows,
            'comparison_summary': reporting.comparison_summary(rows, comparisons),
            'sensor_events_outside_auto_intervals': [t for t in events if not any(
                r.complete and r.start_ms <= t < r.end_ms for r in reps)] if available else None,
            'expected_completed_repetitions': 5 if name == '02_heel_lift' or name.startswith('week12_') or name.startswith('05_') else len(labels),
            'human_source': ('experiments/09/서준영/l09_retake_result.csv' if name == 'l09' else
                'experiments/10/서준영/l08_annotations.csv' if name == 'l08' else
                'experiments/11/서준영/l15_human_annotations.md' if labels else None)}
        human_source = report['datasets'][name]['human_source']
        report['datasets'][name]['human_source_sha256'] = sha(ROOT / human_source) if human_source else None
        print(name, dict(Counter(r['status'] for r in rows)), [(r['rep'], round(r['value'], 3) if r['value'] is not None else None) for r in rows])
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    with output.with_suffix('.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(flat[0]))
        writer.writeheader()
        writer.writerows(flat)
    human_rows = [{'영상': name, '비교 기준': reporting.HUMAN_BASIS, **row} for name, data in report['datasets'].items()
                  if data['comparison'] for row in data['comparison']['rows']]
    with (output_dir/(args.phase+'_human_comparison.csv')).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(human_rows[0]))
        writer.writeheader()
        writer.writerows(human_rows)


if __name__ == '__main__':
    main()
