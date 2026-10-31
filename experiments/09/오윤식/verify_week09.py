"""9주차 실제 CSV·저장 결과의 2차 검증. 자세 판정 정확도를 검증하는 것은 아니다."""

import contextlib
import hashlib
import inspect
import io
import json
import math
import unittest
from dataclasses import asdict, replace

from . import measure_rise, run_assessment
from .measure_rise import CRITERIA, HEIGHT, ROOT, WIDTH, read_landmarks
from src.domain.assessment.evaluate import assess_repetitions, measure_hip_shoulder_rise
from src.domain.models.repetition import Repetition


OUTPUT = ROOT / "experiments/09/오윤식/outputs"
NAMES = ("01_normal", "02_shallow", "03_occluded")


def load(name):
    points = read_landmarks(ROOT / "experiments/06/노지연/outputs" / f"{name}_pose.csv")
    reps = [Repetition(**row) for row in json.loads((OUTPUT / f"{name}_repetitions.json").read_text("utf-8"))]
    return points, reps


def assess(points, reps, side="left"):
    return assess_repetitions(points, reps, width=WIDTH, height=HEIGHT, side=side,
                              criteria=CRITERIA)


class Week09Checks(unittest.TestCase):
    def test_saved_schema_repetition_counts_evidence_and_live_replay(self):
        for name, expected_count in zip(NAMES, (4, 5, 3)):
            with self.subTest(name=name):
                points, reps = load(name)
                complete = {r.rep_index: r for r in reps if r.complete}
                self.assertEqual(len(complete), expected_count)
                saved = json.loads((OUTPUT / f"{name}_assessment.json").read_text("utf-8"))
                self.assertEqual(saved, [asdict(result) for result in assess(points, reps)])
                self.assertEqual(len(saved), 3 * expected_count)
                seen = set()
                for row in saved:
                    self.assertEqual(set(row), {"rep_index", "item", "status", "measurement", "reason", "evidence"})
                    self.assertIn(row["item"], {"depth", "trunk_lean", "hip_shoulder_rise"})
                    self.assertNotIn((row["rep_index"], row["item"]), seen)
                    seen.add((row["rep_index"], row["item"]))
                    self.assertIn(row["status"], {"good", "improve", "withheld"})
                    rep = complete[row["rep_index"]]
                    start, end = row["evidence"]["start_ms"], row["evidence"]["end_ms"]
                    self.assertIs(type(start), int)
                    self.assertIs(type(end), int)
                    self.assertTrue(rep.start_ms <= start < end <= rep.end_ms)
                    self.assertTrue(row["reason"])
                    if row["status"] == "withheld":
                        self.assertIsNone(row["measurement"])
                    else:
                        self.assertEqual(set(row["measurement"]), {"name", "value", "unit"})
                        self.assertTrue(math.isfinite(row["measurement"]["value"]))

    def test_real_csv_far_side_removal_changes_and_right_side_relabeling(self):
        pairs = {11: 12, 12: 11, 23: 24, 24: 23, 25: 26, 26: 25}
        far = {12, 24, 26}
        for name in NAMES:
            with self.subTest(name=name):
                points, reps = load(name)
                expected = assess(points, reps)
                self.assertEqual(assess([p for p in points if p.landmark not in far], reps), expected)
                changed = [replace(p, x=0.99, y=0.01, visibility=0) if p.landmark in far else p for p in points]
                self.assertEqual(assess(changed, reps), expected)
                relabeled = [replace(p, landmark=pairs.get(p.landmark, p.landmark)) for p in points]
                self.assertEqual(assess(relabeled, reps, side="right"), expected)

    def test_rise_against_independent_vertical_projection_calculation(self):
        for name in NAMES:
            points, reps = load(name)
            frames = {}
            for point in points:
                frames.setdefault(point.time_ms, {})[point.landmark] = point
            for rep in reps:
                if not rep.complete:
                    continue
                with self.subTest(name=name, rep=rep.rep_index):
                    baseline = frames[rep.bottom_ms]
                    shoulder, hip = baseline[11], baseline[23]
                    # 기존 함수의 상승량 계산 대신 수직 투영 길이의 감소로 독립 재계산한다.
                    vertical = hip.y - shoulder.y
                    length = math.sqrt(((hip.x - shoulder.x) * WIDTH / HEIGHT) ** 2 + vertical ** 2)
                    candidates = []
                    for time_ms, frame in sorted(frames.items()):
                        if not rep.bottom_ms <= time_ms < rep.end_ms:
                            continue
                        a, b = frame.get(11), frame.get(23)
                        if a is None or b is None:
                            continue
                        values = (a.x, a.y, a.visibility, b.x, b.y, b.visibility)
                        if (not all(v is not None and math.isfinite(v) and 0 <= v <= 1 for v in values)
                                or min(a.visibility, b.visibility) < CRITERIA.min_visibility):
                            continue
                        candidates.append((time_ms, (vertical - (b.y - a.y)) / length))
                    result = measure_hip_shoulder_rise(points, rep, width=WIDTH, height=HEIGHT,
                                                       side="left", criteria=CRITERIA)
                    self.assertAlmostEqual(result.value, max(v for _, v in candidates), places=12)
                    peak_value = dict(candidates)[result.peak_ms]
                    self.assertAlmostEqual(result.value, peak_value, places=12)
                    self.assertTrue(result.evidence.start_ms <= result.peak_ms < result.evidence.end_ms)

    def test_input_and_code_hashes_match_saved_metadata(self):
        metadata = json.loads((OUTPUT / "assessment_run_metadata.json").read_text("utf-8"))
        self.assertEqual(metadata["temporary_criteria"], asdict(CRITERIA))
        self.assertEqual(metadata["python_version"], "3.12.10")
        self.assertEqual(metadata["evaluation_code_sha256"], hashlib.sha256(
            ROOT.joinpath(inspect.getfile(assess_repetitions)).read_bytes().replace(b"\r\n", b"\n")).hexdigest())
        self.assertEqual(metadata["source_hash_newlines"], "LF")
        for source in metadata["sources"]:
            self.assertEqual(source["input_sha256"], hashlib.sha256(ROOT.joinpath(source["input"]).read_bytes()).hexdigest())
        self.assertFalse(metadata["accuracy_verified"])
        self.assertTrue(metadata["measurement_name_shared_on_issue"])

    def test_all_generated_files_are_reproducible(self):
        before = {p.name: p.read_bytes() for p in OUTPUT.iterdir() if p.suffix in (".json", ".csv")}
        with contextlib.redirect_stdout(io.StringIO()):
            measure_rise.main()
            run_assessment.main()
        after = {p.name: p.read_bytes() for p in OUTPUT.iterdir() if p.suffix in (".json", ".csv")}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
