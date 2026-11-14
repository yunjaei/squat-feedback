"""확정 전 사람 표와 실제 alert 형식의 누락·경계·오류 처리를 확인한다."""

import json
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

from .compare_heel import HERE
from .rehearse_l15 import read_annotations, read_alert, verify_analysis_ref


class RehearsalInputTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir=HERE)
        self.path = Path(self.folder.name) / "input.txt"
        self.addCleanup(self.folder.cleanup)

    def annotations(self, text, marker="⑥"):
        self.path.write_text(text, encoding="utf-8")
        return read_annotations(self.path, marker)

    def alert(self, **kwargs):
        payload = {"baseline": 123.4, "lift_ms": [], "acked_ms": [], "message": None}
        payload.update(kwargs)
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        return read_alert(self.path)

    def test_late_recontact_is_preserved(self):
        labels, warnings = self.annotations("| ⑥ | 1 | 3833 | 5133 | 4767 | 5233 |")
        self.assertEqual(labels[0]["contact"], 5233)
        self.assertIn("100ms", warnings[0])

    def test_counts_are_not_assumed_to_be_five(self):
        lines = [f"| ⑥ | {i+1} | {i*2000} | {i*2000+1500} | {i*2000+500} | {i*2000+1000} |"
                 for i in range(6)]
        labels, _ = self.annotations("\n".join(lines))
        self.assertEqual(len(labels), 6)

    def test_missing_gap_is_not_normal(self):
        labels, _ = self.annotations("| ⑥ | 1 | 0 | 1000 | | 미확인 |")
        self.assertEqual(labels[0]["kind"], "미표시")

    def test_no_gap_is_explicit_normal(self):
        labels, _ = self.annotations("| ⑤ | 1 | 0 | 1000 | 없음 | 없음 |", "⑤")
        self.assertEqual(labels[0]["kind"], "정상")

    def test_zero_ms_is_preserved(self):
        labels, _ = self.annotations("| ⑥ | 1 | 0 | 1000 | 0 | 500 |")
        self.assertEqual(labels[0]["gap"], 0)
        self.assertEqual(labels[0]["kind"], "들림")

    def test_changed_table_format_fails(self):
        with self.assertRaises(ValueError):
            self.annotations("| ⑥ | 1 | 0 | 1000 |")

    def test_missing_session_fails(self):
        with self.assertRaises(ValueError):
            self.annotations("| ⑤ | 1 | 0 | 1000 | 없음 | 없음 |")

    def test_empty_events_with_valid_baseline_are_available(self):
        alert, available = self.alert()
        self.assertTrue(available)
        self.assertEqual(alert["lift_ms"], [])

    def test_missing_baseline_or_error_not_no_lift(self):
        for kwargs in ({"baseline": None}, {"message": "센서 연결 끊김"}):
            with self.subTest(kwargs=kwargs):
                self.assertFalse(self.alert(**kwargs)[1])

    def test_invalid_sensor_events_fail(self):
        for events in ([True], [-1], [100, 50], [50, 50], [1.5]):
            with self.subTest(events=events), self.assertRaises(ValueError):
                self.alert(lift_ms=events)

    def test_buzzer_ack_blocks_scoring_input(self):
        with self.assertRaises(ValueError):
            self.alert(lift_ms=[100], acked_ms=[100])

    def test_analysis_reference_requires_full_commit(self):
        for reference in ("develop", "5302d72", "--help"):
            with self.subTest(reference=reference), self.assertRaises(ValueError):
                verify_analysis_ref(reference)

    def test_changed_src_blocks_pinned_analysis(self):
        with patch("subprocess.check_output", side_effect=["a"*40, ""]), \
                patch("subprocess.run", return_value=SimpleNamespace(returncode=1)):
            with self.assertRaises(ValueError):
                verify_analysis_ref("a"*40)

    def test_untracked_src_blocks_pinned_analysis(self):
        with patch("subprocess.check_output", side_effect=["a"*40, "src/untracked.py"]), \
                patch("subprocess.run", return_value=SimpleNamespace(returncode=0)):
            with self.assertRaises(ValueError):
                verify_analysis_ref("a"*40)


if __name__ == "__main__":
    unittest.main()
