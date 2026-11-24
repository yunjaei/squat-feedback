"""생성 이력과 분석 조건을 구분하는 회귀 검사. 실제 결과 자료를 복사해 한 조건씩 바꾼다."""

import copy
import unittest

from . import verify_heel_recalibration as verify
from .recalibrate_heel import OUT, read


class ReproducibilityTests(unittest.TestCase):
    def setUp(self):
        self.case = verify.HeelRecalibrationTests('test_reanalysis_keeps_all_original_assessments_and_intervals')
        self.case.before = read(OUT/'before.json')
        self.case.current = read(OUT/'pre165.json')
        self.case.current['head_commit'] = '1'*40

    def check(self):
        self.case.assert_same_conditions_and_results(self.case.before, self.case.current)

    def test_different_head_with_identical_analysis_passes(self):
        self.assertNotEqual(self.case.before['head_commit'], self.case.current['head_commit'])
        before = copy.deepcopy(self.case.before)
        current = copy.deepcopy(self.case.current)
        self.check()
        self.assertEqual(before, self.case.before)
        self.assertEqual(current, self.case.current)

    def test_generator_provenance_change_is_not_analysis_change(self):
        filename = 'experiments/12/오윤식/recalibrate_heel.py'
        self.case.current['source_sha256'][filename] = '2'*64
        self.case.current.setdefault('generation_source_sha256', {})[filename] = '2'*64
        self.check()

    def test_latest_analysis_can_rerun_under_different_head(self):
        current = read(OUT/'current.json')
        before = copy.deepcopy(current)
        current['head_commit'] = '5'*40
        self.case.assert_same_conditions_and_results(before, current)

    def test_pr165_exception_rejects_unexpected_changes(self):
        from .compare_pr165 import compare_reports
        current = read(OUT/'current.json')
        for mode in ('other_video', 'existing_rep', 'criteria', 'assessment_source', 'extra_rep', 'unknown_field'):
            with self.subTest(change=mode):
                changed = copy.deepcopy(current)
                if mode == 'other_video':
                    changed['datasets']['l09']['rows'][0]['value'] += .01
                elif mode == 'existing_rep':
                    changed['datasets']['02_heel_lift']['rows'][1]['value'] += .01
                elif mode == 'criteria':
                    changed['criteria']['heel_lift_max'] = .13
                elif mode == 'assessment_source':
                    changed['analysis_source_sha256']['src/domain/assessment/evaluate.py'] = '6'*64
                elif mode == 'unknown_field':
                    changed['datasets']['l09']['rows'][0]['unexpected_field'] = True
                else:
                    changed['datasets']['02_heel_lift']['repetitions'].append(copy.deepcopy(
                        changed['datasets']['02_heel_lift']['repetitions'][0]))
                with self.assertRaises(AssertionError):
                    compare_reports(self.case.current, changed)

    def test_changed_analysis_source_is_rejected(self):
        for filename in ('src/domain/assessment/evaluate.py', 'src/domain/assessment/measurements.py',
                         'src/domain/repetition/count_reps.py'):
            with self.subTest(source=filename):
                saved = copy.deepcopy(self.case.current)
                self.case.current['source_sha256'][filename] = '3'*64
                if 'analysis_source_sha256' in self.case.current:
                    self.case.current['analysis_source_sha256'][filename] = '3'*64
                with self.assertRaises(AssertionError):
                    self.check()
                self.case.current = saved

    def test_changed_input_or_settings_is_rejected(self):
        def changed_sensor(data):
            data['datasets']['l09']['sensor_sha256'] = '4'*64
        def changed_pose(data):
            data['datasets']['l09']['pose_sha256'] = '4'*64
        def changed_video(data):
            data['datasets']['l09']['video_metadata']['video_sha256'] = '4'*64
        def changed_model(data):
            data['datasets']['l09']['video_metadata']['model_sha256'] = '4'*64
        def changed_criteria(data):
            data['criteria']['heel_lift_max'] = .13
        def changed_resolution(data):
            data['datasets']['l09']['video_metadata']['width'] = 1280
        def changed_label(data):
            data['datasets']['l09']['labels'][0]['kind'] = '들림'
        def changed_side(data):
            data.setdefault('analysis_settings', dict(verify.ANALYSIS_SETTINGS))['side'] = 'right'
        def changed_offset(data):
            data['sensor_extra_offset_ms'] = 1
        def changed_clock(data):
            data['datasets']['l09']['video_metadata']['csv_clock'] = '다른 시각 기준'
        for change in (changed_sensor, changed_pose, changed_video, changed_model,
                       changed_criteria, changed_resolution, changed_label, changed_side,
                       changed_offset, changed_clock):
            with self.subTest(change=change.__name__):
                saved = copy.deepcopy(self.case.current)
                change(self.case.current)
                with self.assertRaises(AssertionError):
                    self.check()
                self.case.current = saved

    def test_missing_dataset_or_analysis_hash_is_rejected(self):
        del self.case.current['datasets']['l09']
        with self.assertRaises(AssertionError):
            self.check()
        self.setUp()
        del self.case.current['source_sha256']['src/domain/assessment/evaluate.py']
        with self.assertRaises(AssertionError):
            self.check()

    def test_changed_intervals_or_assessment_is_still_rejected(self):
        self.case.current['datasets']['l09']['repetitions'][0]['start_ms'] += 1
        with self.assertRaises(AssertionError):
            self.check()
        self.setUp()
        self.case.current['datasets']['l09']['assessment'][0]['status'] = 'withheld'
        with self.assertRaises(AssertionError):
            self.check()


if __name__ == '__main__':
    unittest.main()
