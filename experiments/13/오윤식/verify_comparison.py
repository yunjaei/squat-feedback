"""원본 자료 기반 회귀 검사. 센서 누락·구간 경계·실패 시도를 확인한다."""

import copy
import csv
import io
import json
import unittest
from unittest.mock import patch

from compare_assessments import SOURCE, SOURCE_SHA, build, outputs, read_sources


class ComparisonChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sha, cls.sources = read_sources(SOURCE_SHA)
        cls.result = build(cls.sha, cls.sources)

    def test_script_hash_ignores_line_endings_only(self):
        hashes = []
        for source in (b"value = 1\n", b"value = 1\r\n", b"value = 2\n"):
            with patch("compare_assessments.Path.read_bytes", return_value=source):
                hashes.append(build(self.sha, self.sources)["script_sha256"])
        self.assertEqual(hashes[0], hashes[1])
        self.assertNotEqual(hashes[0], hashes[2])

    def test_saved_counts(self):
        """관찰 15회를 자동 16회에 억지로 맞추지 않는다."""
        main = [s for s in self.result["sessions"] if s["scope"] == "본 비교"]
        self.assertEqual([s["actual_count"] for s in main], [5, 5, 5])
        self.assertEqual([s["analysis_count"] for s in main], [5, 5, 6])
        self.assertEqual(self.result["summary"]["본 비교"]["comparisons"],
                         {"일치": 2, "불일치": 8, "센서 확인 불가": 6})

    def test_missing_sensor_is_not_good(self):
        rows = [r for r in self.result["rows"] if r["label"] == "2번·가"]
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r["sensor_events"] is None and r["comparison"] == "센서 확인 불가"
                            for r in rows))

    def test_boundary_is_not_shifted(self):
        event = next(e for e in self.result["sensor_events"] if e["lift_ms"] == 5718)
        self.assertEqual(event["matched_auto_reps"], [])
        self.assertEqual((event["next_rep"], event["before_next_ms"]), (2, 182))

    def test_half_open_interval(self):
        sources = copy.deepcopy(self.sources)
        key = f"{SOURCE}/124a1468e7094ea982cff2a343b1e85f_alert.json"
        alert = json.loads(sources[key])
        alert["lift_ms"] = [1400, 4000]  # 1회 시작 포함, 끝 제외
        sources[key] = json.dumps(alert).encode()
        result = build(self.sha, sources)
        row = next(r for r in result["rows"] if r["label"] == "3번·나" and r["rep_index"] == 1)
        self.assertEqual(row["sensor_events"], [1400])
        self.assertEqual(result["sensor_events"][1]["matched_auto_reps"], [])

    def test_missing_analysis_is_not_withheld(self):
        failed = [s for s in self.result["sessions"] if s["scope"] == "실패 기록"]
        self.assertEqual(len(failed), 2)
        self.assertTrue(all(s["analysis_count"] is None and s["assessment_count"] is None for s in failed))
        self.assertTrue(all(s["complete_count"] is None for s in failed))
        self.assertFalse(any(a["scope"] == "실패 기록" for a in self.result["assessments"]))

    def zero_analysis_result(self):
        """검사용 데이터: 실측 결과를 바꾸지 않고 분석 완료 0회 입력을 만든다."""
        sources = copy.deepcopy(self.sources)
        sid = "38e2913434cf44ba913c0b05d61631fd"
        sources[f"{SOURCE}/{sid}_analysis.json"] = json.dumps({
            "progress": {"state": "done", "rep_count": 0, "elapsed_ms": 0, "message": None},
            "repetitions": [], "assessments": [],
        }).encode("utf-8")
        return sid, build(self.sha, sources)

    def test_existing_analysis_with_zero_complete_reps(self):
        sid, result = self.zero_analysis_result()
        session = next(s for s in result["sessions"] if s["session"] == sid)
        self.assertIs(type(session["complete_count"]), int)
        self.assertEqual(session["complete_count"], 0)

    def test_json_and_csv_distinguish_unknown_from_zero(self):
        sid, zero_result = self.zero_analysis_result()
        for result, expected_json, expected_csv in (
                (self.result, None, ""), (zero_result, 0, "0")):
            with self.subTest(expected=expected_json):
                generated = outputs(result)
                sessions = json.loads(generated["comparison.json"])["sessions"]
                actual = next(s for s in sessions if s["session"] == sid)["complete_count"]
                self.assertEqual(actual, expected_json)
                self.assertIs(type(actual), type(expected_json))
                csv_sessions = list(csv.DictReader(io.StringIO(generated["session_summary.csv"])))
                self.assertEqual(next(s for s in csv_sessions if s["session"] == sid)["complete_count"],
                                 expected_csv)
                # 다 시도 2는 두 입력 모두 분석 파일이 없으므로 항상 미확인이다.
                self.assertIsNone(next(s for s in sessions if s["label"] == "다 시도 2")["complete_count"])
                self.assertEqual(next(s for s in csv_sessions if s["label"] == "다 시도 2")["complete_count"], "")

    def test_withheld_scope(self):
        self.assertEqual(self.result["summary"]["본 비교"]["withheld"],
                         {"depth": 0, "trunk_lean": 0, "hip_shoulder_rise": 0, "heel_lift": 0})
        withheld = [a for a in self.result["assessments"] if a["status"] == "withheld"]
        self.assertEqual([(a["label"], a["rep_index"], a["item"]) for a in withheld],
                         [("4번·다", 3, "heel_lift")])


if __name__ == "__main__":
    unittest.main()
