"""실제 오판 조건을 분리한 인공 입력 검사. 실제 자세 정확도 검증은 아니다."""

import unittest
import math
from dataclasses import replace

from src.domain.assessment.evaluate import assess_repetitions, TemporaryCriteria
from src.domain.models.pose import PoseLandmark
from src.domain.models.repetition import Repetition


def points(*, raised=True, missing_before=False, toe_moves=True, side="left"):
    result = []
    heel, toe = (29, 31) if side == "left" else (30, 32)
    for frame, time_ms in enumerate(range(0, 3001, 50)):
        if missing_before and 1000 <= time_ms < 1500:
            continue
        # 반복 인식 시작보다 먼저 뒤꿈치가 들리고, 발끝 추정도 함께 이동하는 재현 조건.
        up = .03 if raised and 1900 <= time_ms < 2600 else 0.0
        for number, x, y in ((heel, .5, .9-up), (toe, .3, .9-(up if toe_moves else 0))):
            result.append(PoseLandmark(frame, time_ms, number, x, y, 0.0, 1.0))
    return result


REP = Repetition(1, 2000, 2300, 2900, True, "final")


def heel_result(landmarks, rep=REP, **kwargs):
    return next(r for r in assess_repetitions(landmarks, [rep], width=720, height=1280,
                                             side=kwargs.pop("side", "left"), **kwargs)
                if r.item == "heel_lift")


class HeelBaselineTests(unittest.TestCase):
    def test_lift_before_late_automatic_start(self):
        result = heel_result(points())
        self.assertEqual(result.status, "improve")
        self.assertAlmostEqual(result.measurement.value, 38.4 / 144)
        self.assertLess(result.evidence.start_ms, REP.start_ms)

    def test_normal_stays_good(self):
        self.assertEqual(heel_result(points(raised=False)).status, "good")

    def test_missing_baseline_withheld_without_fallback(self):
        result = heel_result(points(missing_before=True))
        self.assertEqual(result.status, "withheld")
        self.assertIsNone(result.measurement)

    def test_missing_during_repetition_withheld(self):
        landmarks = [p for p in points() if not 2200 <= p.time_ms < 2700]
        self.assertEqual(heel_result(landmarks).status, "withheld")

    def test_missing_baseline_gap_withheld(self):
        landmarks = [p for p in points() if not 1150 <= p.time_ms < 1400]
        self.assertEqual(heel_result(landmarks).status, "withheld")

    def test_other_side_does_not_fill_missing_left(self):
        self.assertEqual(heel_result(points(side="right")).status, "withheld")

    def test_right_argument_still_works(self):
        self.assertEqual(heel_result(points(side="right"), side="right").status, "improve")

    def test_lower_heel_has_zero_positive_rise(self):
        landmarks = [replace(p, y=p.y+.02) if p.landmark == 29 and p.time_ms >= 1900 else p
                     for p in points(raised=False)]
        self.assertEqual(heel_result(landmarks).measurement.value, 0.0)

    def test_incomplete_repetition_not_assessed(self):
        self.assertEqual(assess_repetitions(points(), [replace(REP, complete=False)],
                                           width=720, height=1280, side="left"), [])

    def test_visibility_is_required_before_and_during(self):
        for interval in ((1000,1500),(2000,2900)):
            with self.subTest(interval=interval):
                landmarks=[replace(p, visibility=.1) if interval[0]<=p.time_ms<interval[1] else p
                           for p in points()]
                self.assertEqual(heel_result(landmarks).status, "withheld")

    def test_boundary_is_inclusive_for_good(self):
        value = heel_result(points()).measurement.value
        self.assertEqual(heel_result(points(), criteria=TemporaryCriteria(heel_lift_max=value)).status, "good")
        self.assertEqual(heel_result(points(), criteria=TemporaryCriteria(
            heel_lift_max=math.nextafter(value, 0))).status, "improve")

    def test_resolution_scaling_preserves_ratio(self):
        result = next(r for r in assess_repetitions(points(), [REP], width=1440, height=2560,
                                                   side="left") if r.item == "heel_lift")
        self.assertAlmostEqual(result.measurement.value, heel_result(points()).measurement.value)

    def test_early_repetition_without_full_baseline_withheld(self):
        result = heel_result(points(), replace(REP, start_ms=500, bottom_ms=1000, end_ms=1500))
        self.assertEqual(result.status, "withheld")
        self.assertGreaterEqual(result.evidence.start_ms, 0)

    def test_nan_baseline_withheld(self):
        landmarks = [replace(p, y=float("nan")) if p.landmark == 29 and 1000 <= p.time_ms < 1500 else p
                     for p in points()]
        self.assertEqual(heel_result(landmarks).status, "withheld")

    def test_zero_length_foot_withheld(self):
        landmarks = [replace(p, x=.5) for p in points(raised=False)]
        self.assertEqual(heel_result(landmarks).status, "withheld")


if __name__ == "__main__":
    unittest.main()
