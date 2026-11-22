"""실제 조정 결과의 출처·대응 누락·문턱값 분리 가능성을 검사한다. 정확도 합격 검사가 아니다."""

import unittest
from pathlib import Path

from .recalibrate_heel import ROOT, OUT, datasets, read, sha
from .analyze_heel_candidates import labelled_rows


class HeelRecalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = read(OUT/'before.json')
        cls.current = read(OUT/'current.json')
        cls.candidates = read(OUT/'threshold_candidates.json')

    def test_reanalysis_keeps_all_original_assessments_and_intervals(self):
        self.assertEqual(self.before['head_commit'], self.current['head_commit'])
        for name, data in self.current['datasets'].items():
            with self.subTest(video=name):
                self.assertEqual(self.before['datasets'][name]['repetitions'], data['repetitions'])
                self.assertEqual(self.before['datasets'][name]['assessment'], data['assessment'])
                self.assertTrue(data['input_video_hash_verified'])
                self.assertTrue(data['input_model_hash_verified'])

    def test_generated_sources_and_inputs_are_current(self):
        for filename, expected in self.current['source_sha256'].items():
            self.assertEqual(sha(ROOT/filename), expected, filename)
        for name, pose, _, _, sensor in datasets():
            self.assertEqual(sha(pose), self.current['datasets'][name]['pose_sha256'])
            if sensor:
                self.assertEqual(sha(sensor), self.current['datasets'][name]['sensor_sha256'])
        self.assertEqual(sha(OUT/'current.json'), self.candidates['current_json_sha256'])
        self.assertEqual(sha(Path(__file__).with_name('analyze_heel_candidates.py')),
                         self.candidates['generator_sha256'])

    def test_missing_first_repetition_is_explicit_without_invented_human_labels(self):
        data = self.current['datasets']['02_heel_lift']
        self.assertEqual(data['expected_completed_repetitions'], 5)
        self.assertEqual(len(data['rows']), 4)
        self.assertEqual(data['labels'], [])
        self.assertIsNone(data['comparison'])
        self.assertTrue(all(r['camera_human_comparison'] == '사람 표시 없음' for r in data['rows']))
        self.assertIn(3687, data['sensor_events_outside_auto_intervals'])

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
        for filename in ('뒤꿈치-재조정-기록.md', '측정방식-검토-공유초안.md'):
            body = Path(__file__).with_name(filename).read_text(encoding='utf-8')
            for value in [*self.candidates['six_lift_range'], *self.candidates['normal25_range']]:
                self.assertIn(f'{value:.6f}', body, filename)


if __name__ == '__main__':
    unittest.main()
