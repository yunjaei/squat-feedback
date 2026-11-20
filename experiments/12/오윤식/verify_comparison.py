"""저장된 비교 자료의 입력 일치·집계 사건·누락 보존을 확인한다. 정확도 검사가 아니다."""

import csv
import importlib
import json
import unittest
from pathlib import Path

compare = importlib.import_module("experiments.12.오윤식.compare_example")
OUTPUT = Path(__file__).parent / "outputs"


class ComparisonChecks(unittest.TestCase):
    def test_saved_runs(self):
        for name, expected in (("01_normal", (4, 0)), ("02_shallow", (0, 5)), ("03_occluded", (0, 3))):
            with self.subTest(video=name):
                example = json.loads((OUTPUT / f"{name}_example.json").read_text(encoding="utf-8"))
                team = json.loads((OUTPUT / f"{name}_team.json").read_text(encoding="utf-8"))
                self.assertEqual(example["input"], team["input"])
                for run in (example, team):
                    self.assertEqual(run["decoded_frames"], run["input"]["reported_frames"])
                # D44의 독립 실행 기록과 다르면 자동 성공으로 취급하지 않는다.
                counts = tuple(sum(e["status"] == status for e in example["events"])
                               for status in ("Correct", "Incorrect"))
                self.assertEqual(counts, expected)
                reconstructed = []
                before = (0, 0)
                for frame in example["frames"]:
                    now = frame["correct"], frame["incorrect"]
                    for i, status in enumerate(("Correct", "Incorrect")):
                        reconstructed.extend((frame["frame"], status) for _ in range(max(0, now[i] - before[i])))
                    before = now
                self.assertEqual(reconstructed, [(e["frame"], e["status"]) for e in example["events"]])
                rows = compare.comparison(example, team)
                with (OUTPUT / f"{name}_comparison.csv").open(encoding="utf-8-sig", newline="") as stream:
                    stored = list(csv.DictReader(stream))
                self.assertEqual(stored, [{key: "" if value is None else str(value)
                                           for key, value in row.items()} for row in rows])
                self.assertCountEqual([r["example_index"] for r in rows if r["example_index"] is not None],
                                      [e["index"] for e in example["events"]])
                self.assertCountEqual([r["team_index"] for r in rows if r["team_index"] is not None],
                                      [r["rep_index"] for r in team["report"]["repetitions"] if r["complete"]])

    def fixture(self):
        return ({"kind": "example", "input": {"sha256": "a", "name": "test.mp4"},
                 "events": [{"index": 1, "start_ms": 100, "end_ms": 500,
                             "status": "Correct", "warnings": []}]},
                {"kind": "team", "input": {"sha256": "a", "name": "test.mp4"},
                 "report": {"repetitions": [], "assessments": []}})

    def test_different_input_rejected(self):
        example, team = self.fixture()
        team["input"]["sha256"] = "b"
        with self.assertRaises(ValueError):
            compare.comparison(example, team)

    def test_missing_rep_is_not_good_or_withheld(self):
        example, team = self.fixture()
        row, = compare.comparison(example, team)
        self.assertIsNone(row["team_index"])
        self.assertIsNone(row["heel_lift"])

    def test_ambiguous_overlap_is_not_paired(self):
        example, team = self.fixture()
        team["report"]["repetitions"] = [
            {"rep_index": 1, "start_ms": 120, "end_ms": 250, "complete": True},
            {"rep_index": 2, "start_ms": 300, "end_ms": 450, "complete": True},
        ]
        rows = compare.comparison(example, team)
        self.assertEqual(len(rows), 3)
        self.assertFalse(any(r["example_index"] and r["team_index"] for r in rows))


if __name__ == "__main__":
    unittest.main()
