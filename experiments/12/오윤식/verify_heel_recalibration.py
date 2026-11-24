"""실제 조정 결과의 출처·대응 누락·문턱값 분리 가능성을 검사한다. 정확도 합격 검사가 아니다."""

import argparse
import sys
import subprocess
import unittest
from pathlib import Path

from .recalibrate_heel import ROOT, OUT, ANALYSIS_SOURCES, ANALYSIS_SETTINGS, datasets, read, sha
from .analyze_heel_candidates import labelled_rows
from .comparison_reporting import validate_reporting

RESULT_DIR = OUT
# 별도 설정 필드가 없던 최초 생성기의 고정 조건. 현재 생성기의 설정에서 추론하지 않는다.
LEGACY_ANALYSIS_SETTINGS = {'side': 'left', 'repetition_source': 'final',
                            'interval_start_inclusive': True, 'interval_end_exclusive': True,
                            'sensor_extra_offset_ms': 0}


class HeelRecalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = read(OUT/'before.json')
        cls.pre165 = read(OUT/'pre165.json')
        cls.current = read(RESULT_DIR/'current.json')
        cls.candidates = read(RESULT_DIR/'threshold_candidates.json')

    def analysis_sources(self, report):
        # 구형 source_sha256에도 같은 운영 분석 해시 3개가 기록되어 있다.
        # 생성기의 변경 이력은 보존하되 운영 분석 조건의 동등성에 섞지 않는다.
        recorded = report['source_sha256']
        for name in ANALYSIS_SOURCES:
            self.assertIn(name, recorded, f'분석 소스 해시 누락: {name}')
        selected = {name: recorded[name] for name in ANALYSIS_SOURCES}
        if 'analysis_source_sha256' in report:
            self.assertEqual(selected, report['analysis_source_sha256'], '분석 출처 분류가 전체 출처와 다릅니다.')
        return selected

    def assert_same_conditions_and_results(self, before, current):
        self.assertEqual(self.analysis_sources(before), self.analysis_sources(current),
                         '운영 분석 소스가 다릅니다.')
        self.assertEqual(before['criteria'], current['criteria'], '평가 설정이 다릅니다.')
        # 최초 스냅샷은 이 설정을 별도 필드로 기록하지 않은 구형 형식이다.
        self.assertEqual(before.get('analysis_settings', LEGACY_ANALYSIS_SETTINGS),
                         current.get('analysis_settings', LEGACY_ANALYSIS_SETTINGS), '분석 방향·시간 설정이 다릅니다.')
        for report in (before, current):
            self.assertEqual(report.get('sensor_extra_offset_ms', 0),
                             report.get('analysis_settings', LEGACY_ANALYSIS_SETTINGS)['sensor_extra_offset_ms'])
            self.assertEqual(report.get('interval_rule', '시작 포함·끝 제외 [start_ms, end_ms)'),
                             '시작 포함·끝 제외 [start_ms, end_ms)')
        self.assertEqual(set(before['datasets']), set(current['datasets']), '입력 자료 목록이 다릅니다.')
        for name, data in current['datasets'].items():
            with self.subTest(video=name):
                baseline = before['datasets'][name]
                for field in ('pose_sha256', 'sensor_sha256', 'labels'):
                    self.assertEqual(baseline[field], data[field], f'{name}: 입력 {field}가 다릅니다.')
                # L15 구형 메타데이터에 없는 보완 출처 필드는 강제로 채우지 않는다.
                # 실제 분석 입력인 좌표 해시와 당시 기록된 영상·모델·크기·시각 조건은 모두 대조한다.
                for field, value in baseline['video_metadata'].items():
                    self.assertIn(field, data['video_metadata'])
                    self.assertEqual(value, data['video_metadata'][field], f'{name}: 입력 메타데이터 {field}가 다릅니다.')
                self.assertEqual(baseline['repetitions'], data['repetitions'])
                self.assertEqual(baseline['assessment'], data['assessment'])
                self.assertTrue(data['input_video_hash_verified'])
                self.assertTrue(data['input_model_hash_verified'])

    def test_reanalysis_keeps_all_original_assessments_and_intervals(self):
        # 구형 스냅샷과 #165 전 재평가는 같은 분석 조건이므로 엄격 비교를 계속 유지한다.
        self.assert_same_conditions_and_results(self.before, self.pre165)

    def test_pr165_only_adds_known_first_repetition(self):
        from .compare_pr165 import compare_reports
        report = compare_reports(self.pre165, self.current)
        self.assertEqual(report['unchanged_repetitions'], 60)
        self.assertEqual(report['added_repetition']['start_ms'], 3233)
        self.assertEqual(report['added_repetition']['end_ms'], 4700)
        saved = read(RESULT_DIR/'pr165_added_repetition.json')
        for name, value in report.items():
            self.assertEqual(saved[name], value)
        self.assertEqual(saved['current_json_sha256'], sha(RESULT_DIR/'current.json'))
        self.assertEqual(saved['previous_json_sha256'], sha(OUT/'pre165.json'))
        self.assertEqual(saved['generator_sha256'], sha(Path(__file__).with_name('compare_pr165.py')))
        # 반복 코드 변경은 승인·머지된 #165 그대로인지 확인한다. 임의 해시 차이는 허용하지 않는다.
        path = 'src/domain/repetition/count_reps.py'
        official = subprocess.check_output(['git', 'show', '4253d464c4d554a30d0f2eb3bd413ccc3aac80e9:'+path], cwd=ROOT)
        self.assertEqual((ROOT/path).read_bytes().replace(b'\r\n', b'\n'), official.replace(b'\r\n', b'\n'))
        self.assertEqual(self.current['source_sha256'][path], sha(ROOT/path))

    def test_generated_sources_and_inputs_are_current(self):
        validate_reporting(self.current)
        for filename, expected in self.current['source_sha256'].items():
            self.assertEqual(sha(ROOT/filename), expected, filename)
        self.assertEqual(self.current['generation_source_sha256'],
                         {name: value for name, value in self.current['source_sha256'].items()
                          if name not in ANALYSIS_SOURCES})
        for name, pose, metadata, labels, sensor in datasets():
            data = self.current['datasets'][name]
            self.assertEqual(sha(pose), data['pose_sha256'])
            self.assertEqual(metadata, data['video_metadata'])
            self.assertEqual(labels, data['labels'])
            if data['human_source']:
                self.assertEqual(sha(ROOT/data['human_source']), data['human_source_sha256'])
            if sensor:
                self.assertEqual(sha(sensor), self.current['datasets'][name]['sensor_sha256'])
        self.assertEqual(sha(RESULT_DIR/'current.json'), self.candidates['current_json_sha256'])
        self.assertEqual(sha(Path(__file__).with_name('analyze_heel_candidates.py')),
                         self.candidates['generator_sha256'])

    def test_added_first_repetition_has_sensor_comparison_without_human_labels(self):
        data = self.current['datasets']['02_heel_lift']
        self.assertEqual(data['expected_completed_repetitions'], 5)
        self.assertEqual(len(data['rows']), 5)
        self.assertEqual(data['labels'], [])
        self.assertIsNone(data['comparison'])
        self.assertTrue(all(r['camera_human_comparison'] == '사람 표시 없음' for r in data['rows']))
        self.assertEqual(data['rows'][0]['sensor_events_auto_interval'], [3687])
        self.assertNotIn(3687, data['sensor_events_outside_auto_intervals'])

    def test_l15_all_human_repetitions_are_present_and_boundary_disagreement_remains(self):
        for name, expected in [('05_normal_scoring', 5), ('06_heel_lift_scoring', 6)]:
            comparison = self.current['datasets'][name]['comparison']
            self.assertEqual(len(comparison['rows']), expected)
            self.assertEqual(comparison['summary']['대응 없음'], 0)
            self.assertEqual(comparison['summary']['대응 모호'], 0)
        sixth = self.current['datasets']['06_heel_lift_scoring']['comparison']
        row = sixth['rows'][4]
        self.assertEqual(row['사람 시작(ms)'], 15833)
        self.assertEqual(row['센서 판정'], '들림 없음')
        self.assertEqual(row['센서-사람 참고 비교'], '불일치')
        self.assertIn(15797, sixth['사람 구간 밖 센서 감지(ms)'])

    def test_no_sensor_is_different_from_zero_events(self):
        l08 = self.current['datasets']['l08']
        self.assertIsNone(l08['sensor_events'])
        self.assertEqual(l08['comparison']['summary']['센서 확인 불가'], 10)
        normal25 = [d for n, d in self.current['datasets'].items() if n.startswith('week12_')]
        self.assertEqual(sum(len(d['rows']) for d in normal25), 25)
        self.assertTrue(all(d['sensor_recorded_events'] == [] for d in normal25))
        self.assertEqual(sum(d['sensor_events'] == [] for d in normal25), 3)
        self.assertEqual(sum(d['sensor_events'] is None for d in normal25), 2)
        self.assertTrue(all(d['labels'] == [] for d in normal25))
        self.assertEqual(sum(r['status'] == 'improve' for d in normal25 for r in d['rows']), 22)

    def test_no_single_threshold_separates_six_lifts_from_normal25(self):
        data = self.current['datasets']
        lift_values = [r['value'] for r in data['06_heel_lift_scoring']['rows']]
        normal_values = [r['value'] for n, d in data.items() if n.startswith('week12_') for r in d['rows']]
        self.assertLess(max(lift_values), min(normal_values))
        self.assertLess(min(lift_values), max(normal_values))
        self.assertEqual(len(labelled_rows(self.current)), 56)
        for candidate in self.candidates['candidates']:
            relevant = [d for n, d in candidate['datasets'].items() if n.startswith('week12_') or n == '06_heel_lift_scoring']
            self.assertGreater(sum(d['정상 오검출'] + d['들림 누락'] for d in relevant), 0)
        existing = next(c for c in self.candidates['candidates'] if c['threshold'] == .23)
        self.assertEqual(existing['total']['정상 오검출'], 23)
        self.assertEqual(existing['total']['들림 누락'], 10)
        # 공유 문서의 수치를 손으로 잘못 옮겨도 결과 자료 검사와 함께 차단한다.
        for filename in ('뒤꿈치-재조정-기록.md',):
            body = Path(__file__).with_name(filename).read_text(encoding='utf-8')
            for value in [*self.candidates['six_lift_range'], *self.candidates['normal25_range']]:
                self.assertIn(f'{value:.6f}', body, filename)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=OUT,
                        help='검사할 current·후보 결과 폴더. before.json은 원래 스냅샷을 사용합니다.')
    args, remaining = parser.parse_known_args()
    RESULT_DIR = args.output_dir.resolve()
    unittest.main(argv=[sys.argv[0], *remaining])
