"""8주차 두 항목의 회귀 검사. 상승 항목은 verify_rise에서 별도로 확인한다.

8주차 검사에서 이관했으며, 두 항목을 비교하는 도우미만 결과에서 해당 항목을 선택한다.
과거 실험 파일은 수정하지 않는다.
"""

import json
import math
import unittest
from dataclasses import asdict, replace

from src.domain.assessment.evaluate import TemporaryCriteria, assess_repetitions
from src.domain.models.pose import PoseLandmark
from src.domain.models.repetition import Repetition


def example():
    points = [PoseLandmark(frame, frame * 100, landmark, 0.5, y, None, 1.0)
              for frame in range(10) for landmark, y in ((11, 0.2), (23, 0.4), (25, 0.45))]
    return points, Repetition(1, 0, None, 1000, True, "final")


def assess(points, rep, **settings):
    results = assess_repetitions(points, [rep], width=settings.pop("width", 1280),
                                 height=settings.pop("height", 720), side=settings.pop("side", "left"), **settings)
    return [result for result in results if result.item in ("depth", "trunk_lean")]


class AssessmentChecks(unittest.TestCase):
    def test_complete_has_two_distinct_items_and_finite_measurements(self):
        points, rep = example()
        results = assess(points, rep)
        self.assertEqual([result.item for result in results], ["depth", "trunk_lean"])
        self.assertEqual([result.status for result in results], ["good", "good"])
        for result in results:
            self.assertEqual(result.rep_index, rep.rep_index)
            self.assertTrue(math.isfinite(result.measurement.value))
            self.assertTrue(result.reason)
            self.assertNotRegex(result.reason, r"\d|프레임|가시성|관측|ms|ratio|임시 기준")

    def test_incomplete_is_not_withheld_or_good(self):
        points, rep = example()
        self.assertEqual(assess(points, replace(rep, complete=False, end_ms=None)), [])

    def test_empty_input_returns_two_withheld_results_with_integer_evidence(self):
        _, rep = example()
        for result in assess([], rep):
            self.assertEqual(result.status, "withheld")
            self.assertIsNone(result.measurement)
            self.assertEqual(result.evidence.start_ms, 0)
            self.assertEqual(result.evidence.end_ms, 1000)
            self.assertIn("정보가 없어", result.reason)
            self.assertNotRegex(result.reason, r"\d|프레임|가시성|관측|ms|ratio|임시 기준")

    def test_missing_knee_only_withholds_depth(self):
        points, rep = example()
        results = assess([point for point in points if point.landmark != 25], rep)
        self.assertEqual([result.status for result in results], ["withheld", "good"])
        self.assertEqual(results[0].reason, "왼쪽 엉덩이와 무릎을 충분히 확인하기 어려워 판단을 보류했습니다.")
        self.assertNotRegex(results[0].reason, r"\d|프레임|가시성|관측|ms|ratio|임시 기준")

    def test_low_shoulder_visibility_only_withholds_trunk_with_correct_particle(self):
        points, rep = example()
        for side, side_name, landmarks in (("left", "왼쪽", {11: 11, 23: 23, 25: 25}),
                                           ("right", "오른쪽", {11: 12, 23: 24, 25: 26})):
            with self.subTest(side=side):
                actual = [replace(point, landmark=landmarks[point.landmark],
                                  visibility=0.0 if point.landmark == 11 else point.visibility)
                          for point in points]
                results = assess(actual, rep, side=side)
                self.assertEqual([result.status for result in results], ["good", "withheld"])
                self.assertIsNone(results[1].measurement)
                self.assertEqual(results[1].reason,
                                 f"{side_name} 어깨와 엉덩이를 충분히 확인하기 어려워 판단을 보류했습니다.")

    def test_low_visibility_at_exact_boundary_is_allowed(self):
        points, rep = example()
        for visibility, expected in ((0.5, "good"), (0.499, "withheld")):
            with self.subTest(visibility=visibility):
                actual = [replace(point, visibility=visibility) if point.landmark == 25 else point for point in points]
                self.assertEqual(assess(actual, rep)[0].status, expected)

    def test_ratio_exact_boundary_and_max_gap_exact_boundary(self):
        points, rep = example()
        actual = [replace(point, visibility=0.0) if point.landmark == 25 and point.frame in (3, 6)
                  else point for point in points]
        self.assertEqual(assess(actual, rep)[0].status, "good")
        actual = [replace(point, visibility=0.0) if point.landmark == 25 and point.frame in (2, 5, 8)
                  else point for point in points]
        self.assertEqual(assess(actual, rep)[0].status, "withheld")

    def test_consecutive_missing_observations_are_not_hidden_by_high_ratio(self):
        points, rep = example()
        # 80%는 충족하지만 공백 300ms로 보류한다.
        actual = [point for point in points if point.frame not in (3, 4)]
        result = assess(actual, rep)[0]
        self.assertEqual(result.status, "withheld")
        self.assertEqual(asdict(result.evidence), {"start_ms": 200, "end_ms": 500})
        self.assertIn("움직임을 이어서 확인하기 어려워", result.reason)
        self.assertNotRegex(result.reason, r"\d|프레임|가시성|관측|ms|ratio|임시 기준")
        self.assertNotIn("사람 미검출", result.reason)

    def test_missing_marker_is_kept_distinct_from_no_record(self):
        points, rep = example()
        actual = [point for point in points if point.frame not in (3, 4)]
        actual += [PoseLandmark(frame, frame * 100, None, None, None, None, None) for frame in (3, 4)]
        result = assess(actual, rep)[0]
        self.assertEqual(result.status, "withheld")
        self.assertIn("몸의 움직임이 잘 보이지 않아", result.reason)
        self.assertNotRegex(result.reason, r"\d|프레임|가시성|관측|ms|ratio|임시 기준")

    def test_nonfinite_outside_and_missing_coordinates_withhold_without_crashing(self):
        points, rep = example()
        for value in (None, float("nan"), float("inf"), -0.01, 1.01):
            with self.subTest(value=value):
                actual = [replace(point, x=value) if point.landmark == 25 else point for point in points]
                self.assertEqual(assess(actual, rep)[0].status, "withheld")

    def test_other_side_is_not_used_as_automatic_fallback(self):
        points, rep = example()
        right = [replace(point, landmark={11: 12, 23: 24, 25: 26}[point.landmark]) for point in points]
        self.assertEqual(assess(right, rep, side="left")[0].status, "withheld")
        self.assertEqual(assess(right, rep, side="right")[0].status, "good")

    def test_end_is_excluded_and_bottom_is_not_used_as_extreme_time(self):
        points, rep = example()
        actual = [replace(point, y=0.43) if point.frame == 5 and point.landmark == 25 else point for point in points]
        actual.append(PoseLandmark(10, 1000, 25, 0.5, 0.0, None, 1.0))
        result = assess(actual, replace(rep, bottom_ms=100))[0]
        self.assertAlmostEqual(result.measurement.value, 0.03)
        self.assertEqual(asdict(result.evidence), {"start_ms": 300, "end_ms": 700})

    def test_threshold_is_replaceable_and_comparison_includes_equality(self):
        points, rep = example()
        value = 0.45 - 0.4
        self.assertEqual(assess(points, rep, criteria=TemporaryCriteria(depth_max=value))[0].status, "good")
        self.assertEqual(assess(points, rep, criteria=TemporaryCriteria(depth_max=value - 0.001))[0].status, "improve")
        actual = [replace(point, x=0.7) if point.landmark == 11 else point for point in points]
        angle = assess(actual, rep)[1].measurement.value
        self.assertEqual(assess(actual, rep, criteria=TemporaryCriteria(trunk_max_deg=angle))[1].status, "good")
        self.assertEqual(assess(actual, rep, criteria=TemporaryCriteria(trunk_max_deg=angle - 0.01))[1].status, "improve")

    def test_video_dimensions_are_not_fixed(self):
        points, rep = example()
        actual = [replace(point, x=0.7) if point.landmark == 11 else point for point in points]
        wide = assess(actual, rep, width=1280, height=720)[1].measurement.value
        square = assess(actual, rep, width=720, height=720)[1].measurement.value
        self.assertGreater(wide, square)

    def test_evidence_is_inside_repetition_and_not_none(self):
        points, rep = example()
        for result in assess(points, rep):
            self.assertTrue(rep.start_ms <= result.evidence.start_ms < result.evidence.end_ms <= rep.end_ms)

    def test_inconsistent_rows_are_errors_not_observation_withheld(self):
        points, rep = example()
        bad_inputs = [points + [points[0]],
                      points + [PoseLandmark(0, 0, None, None, None, None, None)],
                      points + [replace(points[0], frame=10, time_ms=0)],
                      [replace(points[0], landmark=33)],
                      [replace(points[0], time_ms=0.5)],
                      [PoseLandmark(0, 0, None, 0.5, None, None, None)]]
        for actual in bad_inputs:
            with self.subTest(actual=actual[-1]):
                with self.assertRaises(ValueError):
                    assess(actual, rep)

    def test_invalid_settings_are_errors_even_without_observations(self):
        _, rep = example()
        for setting in ({"width": 0}, {"height": float("nan")}, {"side": "unknown"},
                        {"criteria": TemporaryCriteria(min_visibility=1.01)},
                        {"criteria": TemporaryCriteria(min_valid_ratio=-0.01)},
                        {"criteria": TemporaryCriteria(max_gap_ms=0)},
                        {"criteria": TemporaryCriteria(depth_max=float("nan"))}):
            with self.subTest(setting=setting), self.assertRaises(ValueError):
                assess([], rep, **setting)

    def test_inconsistent_repetitions_are_errors(self):
        points, rep = example()
        for bad in (replace(rep, end_ms=None), replace(rep, end_ms=0), replace(rep, start_ms=-1),
                    replace(rep, bottom_ms=1001), replace(rep, rep_index=0), replace(rep, source="unknown")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                assess(points, bad)
        with self.assertRaises(ValueError):
            assess_repetitions(points, [rep, rep], width=1280, height=720, side="left")

    def test_iterables_work_and_output_uses_contract_keys(self):
        points, rep = example()
        result = assess_repetitions(iter(points), iter([rep]), width=1280, height=720, side="left")[0]
        wire = json.loads(json.dumps(asdict(result), allow_nan=False))
        self.assertEqual(set(wire), {"rep_index", "item", "status", "measurement", "reason", "evidence"})
        self.assertEqual(set(wire["measurement"]), {"name", "value", "unit"})
        self.assertEqual(set(wire["evidence"]), {"start_ms", "end_ms"})


if __name__ == "__main__":
    unittest.main()
