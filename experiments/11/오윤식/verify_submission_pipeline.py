"""빈 폴더의 실제 생성→검증과 alert 저장 실패 처리를 확인한다. 출력은 별도 폴더에 보존한다."""

import argparse
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from .compare_heel import HERE, ROOT
from . import rehearse_l15 as producer

FROZEN = "5302d725c56dc9e590d1bcbc6a5c9b0c41056326"


class SubmissionPipelineTests(unittest.TestCase):
    config = None
    run_dir = None

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="case-", dir=self.run_dir))
        self.output = self.folder / "output"
        self.args = ["--input-dir", str(self.config.input_dir),
                     "--annotations", str(ROOT / "experiments/11/서준영/l15_human_annotations.md"),
                     "--annotations-ref", FROZEN + ":experiments/11/서준영/l15_human_annotations.md",
                     "--analysis-ref", FROZEN, "--output-dir", str(self.output),
                     "--model", str(self.config.model)]

    def command(self, module, args, label):
        result = subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", module, *args],
                                cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        (self.folder / f"{label}.stdout.log").write_text(result.stdout, encoding="utf-8")
        (self.folder / f"{label}.stderr.log").write_text(result.stderr, encoding="utf-8")
        return result

    def fake_analysis(self, video, model, pose_output):
        # 실패 검사는 추론을 반복하지 않는다. 실제 분석 연결은 첫 검사에서 별도 실행한다.
        stem = video.stem
        reference = HERE / "outputs/l15"
        pose_output.write_bytes((reference / f"{stem}_pose.csv").read_bytes())
        return json.loads((reference / f"{stem}_l15.json").read_text(encoding="utf-8"))["camera_reanalysis"]

    def test_empty_output_generation_then_verification(self):
        self.assertFalse(self.output.exists(), "기존 제출 폴더를 검증 입력으로 재사용하면 안 됩니다.")
        generated = self.command("experiments.11.오윤식.score_l15", self.args, "generate")
        self.assertEqual(generated.returncode, 0, generated.stdout + generated.stderr)
        verified = self.command("experiments.11.오윤식.verify_l15_submission",
                                ["--output-dir", str(self.output), "--input-dir", str(self.config.input_dir)], "verify")
        self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
        for _, stem in producer.SESSIONS.values():
            original = (self.config.input_dir / f"{stem}_alert.json").read_bytes()
            copied = (self.output / "inputs" / f"{stem}_alert.json").read_bytes()
            self.assertEqual(original, copied)
            self.assertEqual(hashlib.sha256(original).hexdigest(), hashlib.sha256(copied).hexdigest())
        actual = json.loads((self.output / "l15_summary.json").read_text(encoding="utf-8"))
        before = json.loads((HERE / "outputs/l15/l15_summary.json").read_text(encoding="utf-8"))
        self.assertTrue(actual["complete"])
        # 생성 시점 HEAD·생성기 소스 해시 외의 반복·판정·근거·측정값·입력 해시는 모두 유지해야 한다.
        self.assertEqual(actual["sessions"], before["sessions"])

    def test_inputs_directory_failure_exits_nonzero_and_clears_old_success(self):
        self.output.mkdir()
        (self.output / "inputs").write_bytes("폴더가 아닌 파일".encode("utf-8"))
        (self.output / "l15_summary.json").write_text('{"complete": true}', encoding="utf-8")
        failed = self.command("experiments.11.오윤식.score_l15", self.args, "blocked-directory")
        self.assertNotEqual(failed.returncode, 0)
        summary = json.loads((self.output / "l15_summary.json").read_text(encoding="utf-8"))
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["sessions"], {})

    def check_copy_failure(self, failed_stem):
        original_copy = shutil.copyfile

        def failing_copy(source, target, *args, **kwargs):
            if Path(source).stem == failed_stem + "_alert":
                raise PermissionError("검사용 alert 저장 실패")
            return original_copy(source, target, *args, **kwargs)

        with patch.object(sys, "argv", ["score_l15", *self.args]), \
                patch("shutil.copyfile", side_effect=failing_copy), \
                patch.object(producer, "analyze_video", side_effect=self.fake_analysis), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(PermissionError, "검사용 alert 저장 실패"):
                producer.main(submission=True)
        summary = json.loads((self.output / "l15_summary.json").read_text(encoding="utf-8"))
        self.assertFalse(summary["complete"])
        return summary

    def test_first_alert_write_failure_is_not_complete(self):
        summary = self.check_copy_failure("05_normal_scoring")
        self.assertEqual(summary["sessions"], {})

    def test_second_alert_write_failure_preserves_incomplete_status(self):
        summary = self.check_copy_failure("06_heel_lift_scoring")
        self.assertEqual(summary["sessions"], {})
        self.assertEqual((self.output / "inputs/05_normal_scoring_alert.json").read_bytes(),
                         (self.config.input_dir / "05_normal_scoring_alert.json").read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--only", choices=("all", "clean"), default="all")
    args = parser.parse_args()
    args.input_dir, args.model, args.work_dir = (p.resolve() for p in (args.input_dir, args.model, args.work_dir))
    args.work_dir.mkdir(parents=True, exist_ok=True)
    SubmissionPipelineTests.config = args
    SubmissionPipelineTests.run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=args.work_dir))
    print("회귀 검사 출력:", SubmissionPipelineTests.run_dir, flush=True)
    loader = unittest.TestLoader()
    suite = (unittest.TestSuite([SubmissionPipelineTests("test_empty_output_generation_then_verification")])
             if args.only == "clean" else loader.loadTestsFromTestCase(SubmissionPipelineTests))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
