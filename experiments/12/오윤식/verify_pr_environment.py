"""잘못된 환경 표기·실행 조건·게시 후 변형을 실제로 차단하는지 검사한다."""

import importlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch

guard = importlib.import_module("experiments.12.오윤식.check_pr_environment")


class EnvironmentGuideChecks(unittest.TestCase):
    def setUp(self):
        self.contract = guard.source_contract()
        self.body = "## 요약\n\n" + guard.environment_block(self.contract) + "\n\nRefs #158\n"

    def test_official_sources_code_and_all_outputs_agree(self):
        self.assertEqual(self.contract, ("venv-lo", "0.10.21", "1.0.1"))
        guard.check_body(self.body, self.contract)

    def test_wrong_environment_role_is_rejected(self):
        changed = self.body.replace('**`venv-lo`**', '**`팀 기본 환경`**')
        with self.assertRaisesRegex(ValueError, "공식 근거"):
            guard.check_body(changed, self.contract)

    def test_team_command_with_example_version_is_rejected(self):
        changed = self.body.replace("assert mediapipe.__version__ == '1.0.1'",
                                    "assert mediapipe.__version__ == '0.10.21'")
        with self.assertRaisesRegex(ValueError, "공식 근거"):
            guard.check_body(changed, self.contract)

    def test_duplicate_definition_outside_guard_is_rejected(self):
        changed = self.body + "\n# 팀 기본 환경(venv-lo, MediaPipe 1.0.1)\n"
        with self.assertRaisesRegex(ValueError, "구역 밖"):
            guard.check_body(changed, self.contract)

    def test_old_body_without_protected_guide_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "보호 구역"):
            guard.check_body("팀 환경: `venv-lo`, MediaPipe 1.0.1\nRefs #158", self.contract)

    def test_unnecessary_private_path_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "개인 환경"):
            guard.check_body(self.body + "\nC:/Users/example/python.exe", self.contract)

    def test_code_version_disagreement_is_rejected(self):
        with patch.object(guard, "required_versions", return_value={
                "run_example": "0.10.21", "run_team": "0.10.21"}):
            with self.assertRaisesRegex(ValueError, "설치 안내"):
                guard.source_contract()

    def test_saved_output_version_disagreement_is_rejected(self):
        original_read = Path.read_text

        def changed_read(path, *args, **kwargs):
            content = original_read(path, *args, **kwargs)
            if path.name == "01_normal_team.json":
                value = json.loads(content)
                value["mediapipe"] = "0.10.21"
                return json.dumps(value)
            return content

        with patch.object(Path, "read_text", changed_read):
            with self.assertRaisesRegex(ValueError, "제출 JSON"):
                guard.source_contract()

    def test_published_body_must_equal_validated_file(self):
        guard.check_published(self.body, self.body.replace("\n", "\r\n"), self.contract)
        with self.assertRaisesRegex(ValueError, "게시된 본문"):
            guard.check_published(self.body, self.body + "\n새 문장", self.contract)


if __name__ == "__main__":
    unittest.main()
