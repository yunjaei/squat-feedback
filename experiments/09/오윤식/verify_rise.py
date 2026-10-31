"""상승 차이의 부호·축척·시점과 관측 부족을 인공 입력으로 확인한다."""

import inspect
import unittest
from dataclasses import replace

from src.domain.assessment.evaluate import TemporaryCriteria, assess_repetitions, measure_hip_shoulder_rise
from src.domain.assessment.measurements import hip_shoulder_rise_difference
from src.domain.models.pose import PoseLandmark
from src.domain.models.repetition import Repetition


def example():
    # 최저점 몸통 200px. 100ms에 엉덩이 60px, 어깨 20px 상승 → 0.2.
    # 200ms에는 어깨가 따라와 차이가 0이 된다.
    positions = ((0.2, 0.4), (0.18, 0.34), (0.1, 0.3), (0.08, 0.28))
    points = [PoseLandmark(frame, frame * 100, number, 0.5, y, None, 1.0)
              for frame, (sy, hy) in enumerate(positions) for number, y in ((11, sy), (23, hy))]
    return points, Repetition(1, 0, 0, 400, True, "final")


def measure(points, rep, **kwargs):
    return measure_hip_shoulder_rise(points, rep, width=1000, height=1000,
                                     side=kwargs.pop("side", "left"), **kwargs)


class RiseChecks(unittest.TestCase):
    def test_three_items_and_configurable_threshold_boundary(self):
        points, rep = example()
        value = measure(points, rep).value
        for limit, expected in ((value, "good"), (value - 0.001, "improve")):
            results = assess_repetitions(points, [rep], width=1000, height=1000, side="left",
                                         criteria=TemporaryCriteria(hip_shoulder_rise_max=limit))
            self.assertEqual([r.item for r in results], ["depth", "trunk_lean", "hip_shoulder_rise"])
            self.assertEqual(results[-1].status, expected)
            self.assertEqual(results[-1].measurement.name, "max_hip_shoulder_rise_difference_ratio")
            self.assertEqual(results[-1].measurement.unit, "ratio")
            self.assertAlmostEqual(results[-1].measurement.value, 0.2)
            self.assertEqual(results[-1].evidence, measure(points, rep).evidence)

    def test_missing_bottom_only_withholds_rise_and_incomplete_has_no_results(self):
        points, rep = example()
        results = assess_repetitions(iter(points), [replace(rep, bottom_ms=None)],
                                     width=1000, height=1000, side="left")
        self.assertEqual(results[1].status, "good")
        self.assertEqual(results[-1].status, "withheld")
        self.assertIsNone(results[-1].measurement)
        self.assertTrue(results[-1].reason)
        self.assertEqual(assess_repetitions(points, [replace(rep, complete=False, end_ms=None)],
                                            width=1000, height=1000, side="left"), [])

    def test_all_three_items_ignore_far_side_and_support_right(self):
        points, rep = example()
        points += [PoseLandmark(i, i * 100, 25, 0.5, 0.45, None, 1) for i in range(4)]
        right = [replace(p, landmark={11: 12, 23: 24, 25: 26}[p.landmark]) for p in points]
        far = [replace(p, y=0.99, visibility=0) for p in right]
        expected = assess_repetitions(points, [rep], width=1000, height=1000, side="left")
        self.assertEqual(assess_repetitions(points + far, [rep], width=1000, height=1000,
                                            side="left"), expected)
        self.assertEqual(assess_repetitions(right, [rep], width=1000, height=1000,
                                            side="right"), expected)

    def test_unobservable_shoulder_withholds_rise_and_trunk_but_not_depth(self):
        points, rep = example()
        points += [PoseLandmark(i, i * 100, 25, 0.5, 0.45, None, 1) for i in range(4)]
        points = [replace(p, visibility=0) if p.landmark == 11 else p for p in points]
        results = assess_repetitions(points, [rep], width=1000, height=1000,
                                     side="left")
        self.assertEqual([r.status for r in results], ["good", "withheld", "withheld"])

    def test_invalid_rise_threshold(self):
        points, rep = example()
        for bad in (-1, float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                assess_repetitions(points, [rep], width=1000, height=1000, side="left",
                                   criteria=TemporaryCriteria(hip_shoulder_rise_max=bad))
    def test_existing_call_signature_is_preserved(self):
        self.assertEqual(tuple(inspect.signature(assess_repetitions).parameters),
                         ("landmarks", "repetitions", "width", "height", "side", "criteria"))

    def test_signed_difference_and_scale(self):
        for scale in (1, 2):
            value = hip_shoulder_rise_difference(0.5, 0.2, 0.5, 0.4, 0.18, 0.34,
                                                  width=1000 * scale, height=1000 * scale)
            self.assertAlmostEqual(value, 0.2)
        self.assertLess(hip_shoulder_rise_difference(0.5, 0.2, 0.5, 0.4, 0.1, 0.35,
                                                    width=1000, height=1000), 0)

    def test_horizontal_scale_is_in_denominator(self):
        a = hip_shoulder_rise_difference(0.3, 0.2, 0.5, 0.4, 0.18, 0.34, width=1000, height=1000)
        b = hip_shoulder_rise_difference(0.3, 0.2, 0.5, 0.4, 0.18, 0.34, width=2000, height=1000)
        self.assertGreater(a, b)

    def test_peak_is_before_shoulder_catches_up(self):
        points, rep = example()
        result = measure(points, rep)
        self.assertAlmostEqual(result.value, 0.2)
        self.assertEqual(result.peak_ms, 100)
        self.assertTrue(rep.bottom_ms <= result.evidence.start_ms < result.evidence.end_ms <= rep.end_ms)

    def test_equal_rise_and_shoulder_lead_have_zero_positive_peak(self):
        points, rep = example()
        for shoulder_lead in (0, 0.05):
            actual = [replace(p, y=0.2 - 0.02 * p.frame - shoulder_lead * (p.frame > 0))
                      if p.landmark == 11 else replace(p, y=0.4 - 0.02 * p.frame) for p in points]
            self.assertAlmostEqual(measure(actual, rep).value, 0)

    def test_far_side_changes_do_not_affect_result_and_no_fallback(self):
        points, rep = example()
        far = [replace(p, landmark={11: 12, 23: 24}[p.landmark], y=0.99) for p in points]
        self.assertEqual(measure(points + far, rep), measure(points, rep))
        self.assertIsNone(measure(far, rep).value)
        right = [replace(p, landmark={11: 12, 23: 24}[p.landmark]) for p in points]
        self.assertEqual(measure(right, rep, side="right"), measure(points, rep))

    def test_missing_or_unobservable_baseline_is_not_replaced(self):
        points, rep = example()
        for actual, actual_rep in (
            (points, replace(rep, bottom_ms=None)),
            (points, replace(rep, bottom_ms=50)),
            ([p for p in points if p.frame != 0], rep),
            ([replace(p, visibility=0) if p.frame == 0 else p for p in points], rep),
            ([replace(p, y=0.4) if p.frame == 0 else p for p in points], rep),
        ):
            result = measure(actual, actual_rep)
            self.assertIsNone(result.value)
            self.assertIsNone(result.peak_ms)
            self.assertTrue(result.reason)

    def test_gap_ratio_and_single_sample_withhold(self):
        points, rep = example()
        for actual in ([p for p in points if p.frame in (0, 3)],
                       [p for p in points if p.frame == 0],
                       [replace(p, visibility=0.49) if p.frame == 2 else p for p in points]):
            self.assertIsNone(measure(actual, rep).value)
        # 기록된 프레임 비율이 100%여도 긴 미처리 구간은 보류한다.
        criteria = TemporaryCriteria(min_valid_ratio=0, max_gap_ms=200)
        self.assertIsNone(measure([p for p in points if p.frame in (0, 3)], rep, criteria=criteria).value)

    def test_end_excluded_incomplete_skipped_and_bad_input_errors(self):
        points, rep = example()
        end = [PoseLandmark(4, 400, n, 0.5, y, None, 1) for n, y in ((11, 0.2), (23, 0.1))]
        self.assertEqual(measure(points + end, rep), measure(points, rep))
        self.assertIsNone(measure(points, replace(rep, complete=False, end_ms=None)))
        for actual, actual_rep in ((points + [points[0]], rep), (points, replace(rep, bottom_ms=500))):
            with self.assertRaises(ValueError):
                measure(actual, actual_rep)
        with self.assertRaises(ValueError):
            measure(points, rep, side="unknown")


if __name__ == "__main__":
    unittest.main()
