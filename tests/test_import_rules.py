"""import 방향 검사 (1단계: D30 폴더 단위 허용 규칙, 3단계: 응용 계층 안 검사, 4단계: 검사 우회 막기).

실행 방법 (저장소 맨 위 폴더에서):
    python -m unittest discover -s tests -v

코드의 import는 `from src.domain.models import …`처럼 `src.`로 시작한다(Gap analysis D30).

원칙: 아래 표에 "허용"으로 적힌 import만 통과한다. 표에 없는 것은 모두 실패한다(기본 거부).
- 등록되지 않은 폴더의 파일, 등록되지 않은 프로젝트 모듈을 import하는 경우도 실패한다.
  새 계층이 생기거나 이름·위치가 바뀌면 이 테스트가 먼저 실패해서 표를 다시 보게 만든다.
- 프로젝트 모듈을 `src.` 없이 import하면 실패한다(상대 import는 허용).
- bootstrap 밖에서 이름으로 불러오기(`__import__`, `importlib`)를 쓰면 실패한다.

테스트가 실패했을 때:
- 설계상 맞는 import라면: docs/02-architecture.md의 의존 규칙과 이 파일의 표를 같은 PR에서 함께 고치고,
  윤재이의 승인을 받는다(Gap analysis D33).
- 설계상 틀린 import라면: 표가 아니라 코드의 import를 고친다.

테스트 기준과 단계별 결정: docs/07-test-strategy.md
"""

import ast
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

# ---------------------------------------------------------------------------
# 1. 검사 단위 (D30 폴더). 이 목록에 없는 src 아래 폴더·파일은 "등록되지 않음"으로 실패한다.
# ---------------------------------------------------------------------------
UNITS = [
    "domain.models",
    "domain.repetition",
    "domain.assessment",
    "domain.pressure",
    "application.usecases",
    "application.policies",
    "application.ports",
    "adapters.video",
    "adapters.pose",
    "adapters.repository",
    "adapters.device",
    "adapters.pressure",
    "presentation",
    "bootstrap",
]

# ---------------------------------------------------------------------------
# 2. 프로젝트 모듈 사이의 허용 방향 (왼쪽이 오른쪽을 import해도 된다). 같은 단위 안은 항상 허용.
# ---------------------------------------------------------------------------
_DOMAIN = {"domain.models", "domain.repetition", "domain.assessment", "domain.pressure"}
_APPLICATION = {"application.usecases", "application.policies", "application.ports"}
# 어댑터는 연결 규약만 보고 구현한다. UseCase·정책을 직접 부르지 않는다(3단계).
_ADAPTER_ALLOWED = {"application.ports", "domain.models"}

ALLOWED = {
    "domain.models": set(),
    "domain.repetition": {"domain.models"},
    # 평가는 반복 인식을 직접 부르지 않고 UseCase가 건넨 반복 정보(models)만 받는다(D33).
    "domain.assessment": {"domain.models"},
    # 압력 센서 들림 판정은 카메라 평가와 서로 import하지 않는다(채점의 독립성, 아키텍처 2절).
    "domain.pressure": {"domain.models"},
    # 3단계: UseCase가 정책·상태와 연결 규약을 쓴다. 반대 방향은 막는다(아키텍처 2절).
    "application.usecases": {"application.policies", "application.ports"} | _DOMAIN,
    "application.policies": {"domain.models"},
    "application.ports": {"domain.models"},
    "adapters.video": set(_ADAPTER_ALLOWED),
    "adapters.pose": set(_ADAPTER_ALLOWED),
    "adapters.repository": set(_ADAPTER_ALLOWED),
    "adapters.device": set(_ADAPTER_ALLOWED),
    "adapters.pressure": set(_ADAPTER_ALLOWED),
    # 화면이 부르는 응용 기능은 UseCase뿐이다. 결과 형식도 usecases에 둔다(3단계).
    "presentation": {"application.usecases"},
    "bootstrap": set(UNITS),
}

# ---------------------------------------------------------------------------
# 3. 표준 라이브러리 허용 범위.
#    핵심 분석·응용은 화면·파일 저장·DB·통신에 쓰이는 표준 라이브러리도 막기 위해 목록으로 허용한다.
#    바깥 계층(adapters·presentation·bootstrap)은 표준 라이브러리 전체를 허용한다.
# ---------------------------------------------------------------------------
_STDLIB_PURE = {
    "__future__", "abc", "bisect", "collections", "copy", "dataclasses", "decimal", "enum",
    "fractions", "functools", "heapq", "itertools", "math", "numbers", "operator", "re",
    "statistics", "types", "typing", "warnings",
}
_STDLIB_APPLICATION = _STDLIB_PURE | {
    "concurrent", "datetime", "logging", "pathlib", "queue", "threading", "time", "uuid",
}
ALL_STDLIB = set(sys.stdlib_module_names)

STDLIB_ALLOWED = {
    "domain.models": _STDLIB_PURE,
    "domain.repetition": _STDLIB_PURE,
    "domain.assessment": _STDLIB_PURE,
    "domain.pressure": _STDLIB_PURE,
    "application.usecases": _STDLIB_APPLICATION,
    "application.policies": _STDLIB_APPLICATION,
    "application.ports": _STDLIB_APPLICATION,
}  # 여기에 없는 단위는 표준 라이브러리 전체 허용

# ---------------------------------------------------------------------------
# 4. 외부 패키지 허용 범위 (import 이름 기준). 미정인 것은 비워 둔다.
# ---------------------------------------------------------------------------
ANY = "*"
EXTERNAL_ALLOWED = {
    "domain.models": {"numpy"},          # D33: 핵심 분석의 수치 계산에 numpy 허용
    "domain.repetition": {"numpy"},
    "domain.assessment": {"numpy"},
    "domain.pressure": {"numpy"},
    "application.usecases": set(),
    "application.policies": set(),
    "application.ports": set(),
    "adapters.video": {"cv2"},
    "adapters.pose": {"mediapipe", "cv2"},
    "adapters.repository": set(),        # 저장 방식 미정(Q13)
    "adapters.device": {"serial"},       # D36: 아두이노 통신은 pyserial(import 이름 serial)
    "adapters.pressure": set(),          # Snowforce3 수신은 표준 라이브러리(socket·struct)만 쓴다(D29)
    "presentation": {"PySide6"},         # D35: 화면은 PySide6
    "bootstrap": ANY,
}


# ---------------------------------------------------------------------------
# 검사 도구
# ---------------------------------------------------------------------------
def _module_name(path, src_root):
    """src 아래 파일 경로 → 'domain.models.pose_frame' 같은 모듈 이름."""
    parts = list(path.relative_to(src_root).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _unit_of(module):
    """모듈 이름이 속한 검사 단위. 없으면 None."""
    for unit in sorted(UNITS, key=len, reverse=True):
        if module == unit or module.startswith(unit + "."):
            return unit
    return None


def _project_tops(src_root):
    """src 바로 아래의 폴더·파일 이름. 새로 생긴 계층도 프로젝트 모듈로 인식하기 위함."""
    tops = {"domain", "application", "adapters", "presentation", "bootstrap"}
    for child in src_root.iterdir():
        if child.is_dir() or child.suffix == ".py":
            tops.add(child.stem)
    return tops


def _exists_as_module(module, src_root):
    base = src_root.joinpath(*module.split("."))
    return base.is_dir() or base.with_suffix(".py").is_file()


def _imported_modules(tree, module, is_package, src_root):
    """파일 안의 모든 import를 (모듈 이름, 줄 번호)로 돌려준다. 함수 안·if 안의 import도 포함.
    상대 import는 가리키는 위치가 분명하므로 `src.`를 붙인 절대 이름으로 바꿔 돌려준다."""
    package = module if is_package else module.rpartition(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, node.lineno
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # 상대 import(from . import x)를 절대 이름으로 바꾼다
                base_parts = package.split(".") if package else []
                if node.level - 1 > len(base_parts):
                    yield "<src 밖을 가리키는 상대 import>", node.lineno
                    continue
                base_parts = base_parts[: len(base_parts) - (node.level - 1)]
                base = ".".join(["src"] + [p for p in base_parts + ([node.module] if node.module else []) if p])
            else:
                base = node.module or ""
            for alias in node.names:
                # from 패키지 import 모듈 형태면 하위 모듈까지 본다
                candidate = f"{base}.{alias.name}" if base else alias.name
                if _exists_as_module(_strip_src(candidate), src_root):
                    yield candidate, node.lineno
                else:
                    yield base, node.lineno


def _strip_src(name):
    return name[len("src."):] if name.startswith("src.") else name


def _dunder_import_lines(tree):
    """`__import__`를 쓰는 줄 번호. 호출하지 않고 이름만 넘겨도 우회에 쓸 수 있으므로 모두 잡는다."""
    for node in ast.walk(tree):
        if (isinstance(node, ast.Name) and node.id == "__import__") or (
                isinstance(node, ast.Attribute) and node.attr == "__import__"):
            yield node.lineno


def find_violations(src_root):
    """허용 규칙에 맞지 않는 import를 사람이 읽을 수 있는 문장 목록으로 돌려준다."""
    src_root = Path(src_root)
    if not src_root.is_dir():
        return []
    tops = _project_tops(src_root)
    problems = []

    for path in sorted(src_root.rglob("*.py")):
        rel = path.relative_to(src_root).as_posix()
        module = _module_name(path, src_root)
        unit = _unit_of(module)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))  # utf-8-sig: Windows에서 붙는 BOM 무시
        except (SyntaxError, UnicodeDecodeError) as error:
            problems.append(f"{rel}: 파일을 읽을 수 없음 ({error})")
            continue
        imports = list(_imported_modules(tree, module, path.name == "__init__.py", src_root))

        if unit != "bootstrap":  # 4단계 4-A: 이름으로 불러오기는 bootstrap에서만(상위 묶음 __init__.py 포함)
            for line in _dunder_import_lines(tree):
                problems.append(f"{rel}:{line}: '__import__' 는 허용되지 않음 (bootstrap에서만)")

        if unit is None:
            # domain/__init__.py 같은 상위 묶음 파일은 비어 있으면 허용한다
            is_parent_init = path.name == "__init__.py" and any(
                u.startswith(module + ".") or module == "" for u in UNITS)
            if not (is_parent_init and not imports):
                problems.append(
                    f"{rel}: 등록되지 않은 위치의 파일. 새 계층·폴더라면 UNITS와 허용 표에 먼저 등록한다")
            continue

        for target, line in imports:
            where = f"{rel}:{line}"
            if target.startswith("<"):
                problems.append(f"{where}: {target}")
                continue
            name = _strip_src(target)
            top = name.split(".")[0]

            if top == "importlib" and unit != "bootstrap":  # 4-A
                problems.append(f"{where}: [{unit}] 에서 'importlib' 은 허용되지 않음 (bootstrap에서만)")
            elif target.startswith("src.") or top in tops:  # 프로젝트 모듈
                if not target.startswith("src."):  # 4-B: D30
                    problems.append(f"{where}: '{name}' 는 'src.{name}' 처럼 src.로 시작해야 함 (D30)")
                    continue
                target_unit = _unit_of(name)
                if target_unit is None:
                    problems.append(f"{where}: [{unit}] → '{name}' 는 등록되지 않은 프로젝트 모듈")
                elif target_unit != unit and target_unit not in ALLOWED[unit]:
                    problems.append(f"{where}: [{unit}] → [{target_unit}] 는 허용되지 않은 방향")
            elif top in ALL_STDLIB:  # 표준 라이브러리
                allowed = STDLIB_ALLOWED.get(unit)
                if allowed is not None and top not in allowed:
                    problems.append(f"{where}: [{unit}] 에서 표준 라이브러리 '{top}' 은 허용되지 않음")
            else:  # 외부 패키지
                allowed = EXTERNAL_ALLOWED[unit]
                if allowed != ANY and top not in allowed:
                    problems.append(f"{where}: [{unit}] 에서 외부 패키지 '{top}' 은 허용되지 않음")
    return problems


# ---------------------------------------------------------------------------
# 테스트
# ---------------------------------------------------------------------------
class ImportRulesTest(unittest.TestCase):
    """실제 src 폴더를 허용 규칙으로 검사한다."""

    def test_src_follows_allowed_imports(self):
        if not SRC.is_dir():
            self.skipTest("src/ 폴더가 아직 없음. 코드가 생기면 자동으로 검사한다")
        problems = find_violations(SRC)
        self.assertEqual(problems, [], "\n허용되지 않은 import:\n" + "\n".join(problems))

    def test_rule_tables_cover_every_unit(self):
        # 표끼리 어긋나면(한 표에만 단위를 추가하는 등) 바로 알 수 있게 한다
        self.assertEqual(set(ALLOWED), set(UNITS))
        self.assertEqual(set(EXTERNAL_ALLOWED), set(UNITS))
        # STDLIB_ALLOWED에 없는 단위는 표준 라이브러리 전체가 허용되므로, 키 오타가 나면 기본 거부가 깨진다
        self.assertEqual(set(STDLIB_ALLOWED), _DOMAIN | _APPLICATION)
        for unit, targets in ALLOWED.items():
            self.assertLessEqual(targets, set(UNITS), f"{unit} 의 허용 대상에 없는 단위가 있음")


class CheckerSelfTest(unittest.TestCase):
    """검사 도구 자체가 제대로 잡는지, 임시 폴더에 가짜 코드를 만들어 확인한다."""

    def _make(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "src"
        for rel, code in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(code, encoding="utf-8")
        return root

    def assertCaught(self, files, expected_text):
        problems = find_violations(self._make(files))
        self.assertTrue(any(expected_text in p for p in problems),
                        f"'{expected_text}' 위반을 잡지 못함. 결과: {problems}")

    def test_allowed_imports_pass(self):
        root = self._make({
            "domain/__init__.py": "",
            "domain/models/frame.py": "from dataclasses import dataclass\nimport numpy\n",
            "domain/repetition/count.py": "from src.domain.models.frame import X\nimport math\n",
            "application/__init__.py": "",
            "application/usecases/analyze.py": (
                "from src.domain.assessment import rules\nimport threading\n"
                "from src.application.policies import stop\nfrom ..ports import capture\n"
                "from src.application.usecases import record\n"),
            "application/usecases/record.py": "",
            "application/policies/stop.py": "from src.domain.models.frame import X\n",
            "application/ports/capture.py": "from src.domain.models import frame\n",
            "domain/assessment/rules.py": "from ..models import frame\n",
            "adapters/pose/landmarker.py": "import mediapipe\nfrom src.application.ports import capture\n",
            "presentation/main.py": (
                "from src.application.usecases import analyze\nfrom PySide6.QtWidgets import QApplication\n"),
            "adapters/device/buzzer.py": "import serial\nfrom src.application.ports import capture\n",
            "bootstrap/main.py": "import src.adapters.pose.landmarker\nimport src.presentation.main\n",
        })
        self.assertEqual(find_violations(root), [])

    def test_file_with_bom_passes(self):
        # Windows 편집기가 파일 맨 앞에 BOM을 붙여 저장해도 위반으로 보지 않는다
        root = self._make({"domain/models/frame.py": "﻿import math\n"})
        self.assertEqual(find_violations(root), [])

    def test_catches_wrong_project_direction(self):  # R1
        self.assertCaught({
            "domain/repetition/count.py": "from src.adapters.pose.landmarker import Landmarks\n",
            "adapters/pose/landmarker.py": "",
        }, "[domain.repetition] → [adapters.pose]")

    def test_catches_assessment_using_repetition(self):  # D33 1번 결정
        self.assertCaught({
            "domain/assessment/rules.py": "from src.domain.repetition import count\n",
            "domain/repetition/count.py": "",
        }, "[domain.assessment] → [domain.repetition]")

    def test_catches_adapter_to_adapter(self):  # R6
        self.assertCaught({
            "adapters/video/recorder.py": "from ..pose import landmarker\n",
            "adapters/pose/landmarker.py": "",
        }, "[adapters.video] → [adapters.pose]")

    def test_catches_application_using_adapter(self):  # R3
        self.assertCaught({
            "application/usecases/analyze.py": "from src.adapters.repository.file_repo import FileRepository\n",
            "adapters/repository/file_repo.py": "",
        }, "[application.usecases] → [adapters.repository]")

    def test_catches_adapter_using_usecase_or_policy(self):  # 3단계
        self.assertCaught({
            "adapters/video/camera.py": "from src.application.usecases import record\n",
            "application/usecases/record.py": "",
        }, "[adapters.video] → [application.usecases]")
        self.assertCaught({
            "adapters/pose/landmarker.py": "from src.application.policies.stop import StopPolicy\n",
            "application/policies/stop.py": "",
        }, "[adapters.pose] → [application.policies]")

    def test_catches_presentation_using_policy_or_port(self):  # 3단계
        self.assertCaught({
            "presentation/main.py": "from src.application.policies.stop import StopPolicy\n",
            "application/policies/stop.py": "",
        }, "[presentation] → [application.policies]")
        self.assertCaught({
            "presentation/main.py": "from src.application.ports.capture import Camera\n",
            "application/ports/capture.py": "",
        }, "[presentation] → [application.ports]")

    def test_catches_policy_or_port_calling_back(self):  # 3단계: 정책·규약은 UseCase를 부르지 않는다
        self.assertCaught({
            "application/policies/stop.py": "from src.application.usecases import record\n",
            "application/usecases/record.py": "",
        }, "[application.policies] → [application.usecases]")
        self.assertCaught({
            "application/ports/capture.py": "from ..policies import stop\n",
            "application/policies/stop.py": "",
        }, "[application.ports] → [application.policies]")
        self.assertCaught({
            "application/policies/stop.py": "from src.domain.repetition import count\n",
            "domain/repetition/count.py": "",
        }, "[application.policies] → [domain.repetition]")

    def test_catches_file_directly_in_application(self):  # 3단계: 세 폴더 밖의 응용 파일
        self.assertCaught({
            "application/helpers.py": "",
        }, "등록되지 않은 위치")

    def test_catches_presentation_using_domain(self):  # R4
        self.assertCaught({
            "presentation/result_view.py": "from src.domain.models.result import Assessment\n",
            "domain/models/result.py": "",
        }, "[presentation] → [domain.models]")

    def test_catches_external_package_in_domain(self):  # R2
        self.assertCaught({
            "domain/assessment/rules.py": "import mediapipe as mp\n",
        }, "외부 패키지 'mediapipe'")

    def test_catches_io_stdlib_in_domain(self):
        self.assertCaught({
            "domain/models/frame.py": "import sqlite3\n",
        }, "표준 라이브러리 'sqlite3'")

    def test_catches_import_hidden_in_function(self):
        self.assertCaught({
            "presentation/main.py": "def play():\n    from src.adapters.video import reader\n",
            "adapters/video/reader.py": "",
        }, "[presentation] → [adapters.video]")  # R5

    def test_catches_unregistered_folder(self):
        self.assertCaught({
            "domain/session/state.py": "",
        }, "등록되지 않은 위치")

    def test_catches_import_of_unregistered_module(self):
        self.assertCaught({
            "application/usecases/analyze.py": "from src.domain.session import state\n",
            "domain/session/state.py": "",
        }, "등록되지 않은 프로젝트 모듈")

    def test_catches_import_without_src_prefix(self):  # 4-B
        self.assertCaught({
            "domain/repetition/count.py": "from domain.models.frame import X\n",
            "domain/models/frame.py": "",
        }, "src.로 시작해야 함")

    def test_catches_wrong_direction_in_relative_import(self):  # 4-B: 상대 import도 방향은 검사한다
        self.assertCaught({
            "adapters/video/recorder.py": "from ...domain.repetition import count\n",
            "domain/repetition/count.py": "",
        }, "[adapters.video] → [domain.repetition]")

    def test_catches_dunder_import(self):  # 4-A
        self.assertCaught({
            "adapters/pose/landmarker.py": "m = __import__('src.adapters.video.reader')\n",
        }, "'__import__'")

    def test_catches_dunder_import_in_parent_init(self):  # 4-A: 상위 묶음 __init__.py도 검사한다
        self.assertCaught({
            "domain/__init__.py": "__import__('src.adapters.pose')\n",
        }, "'__import__'")

    def test_catches_importlib_outside_bootstrap(self):  # 4-A
        self.assertCaught({
            "presentation/main.py": "import importlib\n",
        }, "'importlib'")
        self.assertCaught({
            "adapters/pressure/receiver.py": "from importlib.util import spec_from_file_location\n",
        }, "'importlib'")

    def test_bootstrap_may_import_by_name(self):  # 4-A: bootstrap은 구현체를 골라 조립하므로 허용
        root = self._make({
            "bootstrap/main.py": "import importlib\nm = __import__('src.presentation')\n",
        })
        self.assertEqual(find_violations(root), [])


if __name__ == "__main__":
    unittest.main()
