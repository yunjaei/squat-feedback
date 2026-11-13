"""L15 집계의 보류·누락·대응 모호·시각 경계 처리를 인공 입력으로 확인한다."""

import unittest
from .prepare_l15 import build_comparison


def human(index=1, start=0, end=1000, kind="들림"):
    return {"index": index, "start": start, "end": end, "kind": kind, "gap": 0, "contact": 900}


def automatic(index=1, start=0, end=1000, complete=True):
    return {"rep_index": index, "start_ms": start, "end_ms": end, "complete": complete}


def assessment(index=1, status="improve"):
    return {"rep_index": index, "item": "heel_lift", "status": status,
            "reason": "검사용", "evidence": {"start_ms": 100, "end_ms": 500}}


class L15PreparationTests(unittest.TestCase):
    def test_camera_sensor_agreement_is_not_camera_human_agreement(self):
        report = build_comparison([human(kind="정상")], [automatic()], [assessment()], [200])
        self.assertEqual(report["summary"]["일치"], 1)
        self.assertEqual(report["summary"]["센서-사람 불일치 반복"], [1])
        self.assertEqual(report["rows"][0]["첫 틈(ms)"], 0)

    def test_good_without_event_agrees(self):
        report = build_comparison([human(kind="정상")], [automatic()], [assessment(status="good")], [])
        self.assertEqual(report["summary"]["일치"], 1)

    def test_withheld_is_separate_from_disagreement(self):
        report = build_comparison([human()], [automatic()], [assessment(status="withheld")], [200])
        self.assertEqual(report["summary"]["보류"], 1)
        self.assertEqual(report["summary"]["불일치"], 0)
        self.assertEqual(report["summary"]["이진 비교 가능 수"], 0)

    def test_absent_sensor_is_not_no_lift(self):
        report = build_comparison([human()], [automatic()], [assessment(status="good")], [], sensor_available=False)
        self.assertEqual(report["summary"]["센서 확인 불가"], 1)
        self.assertEqual(report["rows"][0]["센서 판정"], "확인 불가")

    def test_boundary_event_counted_once_and_no_extra_offset(self):
        report = build_comparison([human(), human(2, 1000, 2000)],
                                  [automatic(), automatic(2, 1000, 2000)],
                                  [assessment(status="good"), assessment(2)], [1000])
        self.assertEqual(report["summary"]["일치"], 2)
        self.assertEqual(report["rows"][1]["센서 구간 내 감지(ms)"], "1000")

    def test_missing_automatic_is_separate(self):
        report = build_comparison([human()], [], [], [200])
        self.assertEqual(report["summary"]["대응 없음"], 1)

    def test_one_human_two_automatic_is_ambiguous(self):
        report = build_comparison([human()], [automatic(end=400), automatic(2, 500, 900)],
                                  [assessment(), assessment(2)], [200])
        self.assertEqual(report["summary"]["대응 모호"], 1)

    def test_one_automatic_two_humans_is_ambiguous_for_both(self):
        report = build_comparison([human(end=400), human(2, 500, 900)], [automatic()], [assessment()], [200])
        self.assertEqual(report["summary"]["대응 모호"], 2)

    def test_incomplete_automatic_not_used(self):
        report = build_comparison([human()], [automatic(complete=False)], [assessment()], [200])
        self.assertEqual(report["summary"]["대응 없음"], 1)

    def test_missing_camera_result_is_separate(self):
        report = build_comparison([human()], [automatic()], [], [200])
        self.assertEqual(report["summary"]["카메라 결과 없음"], 1)

    def test_disagreement_and_outside_events_are_preserved(self):
        report = build_comparison([human()], [automatic(), automatic(2, 2000, 3000)],
                                  [assessment(status="good")], [200, 1500])
        self.assertEqual(report["summary"]["불일치"], 1)
        self.assertEqual(report["사람 구간 밖 센서 감지(ms)"], [1500])
        self.assertEqual(len(report["사람 구간과 겹치지 않는 자동 반복"]), 1)

    def test_invalid_sensor_clock_rejected(self):
        for events in ([True], [-1], [2, 1], [1, 1], [1.5]):
            with self.subTest(events=events), self.assertRaises(ValueError):
                build_comparison([human()], [automatic()], [assessment()], events)

    def test_overlapping_human_intervals_rejected(self):
        with self.assertRaises(ValueError):
            build_comparison([human(), human(2, 500, 1500)], [automatic()], [assessment()], [200])


if __name__ == "__main__":
    unittest.main()
