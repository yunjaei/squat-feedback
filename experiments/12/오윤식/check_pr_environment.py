"""공식 안내·실행 코드·제출 JSON과 PR 환경 안내를 게시 전후에 대조한다.

검사 대상은 이 비교 실험의 보호된 실행 안내 구역이다. 임의의 모든 문장을 해석하지 않는다.
구역 밖에서 venv-lo를 다시 정의하는 문장은 거부한다. 새 조건은 근거와 함께 구역을 갱신한다.
"""

import argparse
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
START = "<!-- comparison-environments:start -->"
END = "<!-- comparison-environments:end -->"


def required_versions(source):
    versions = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name in ("run_example", "run_team"):
            for part in ast.walk(node):
                if (isinstance(part, ast.Compare) and isinstance(part.left, ast.Attribute)
                        and isinstance(part.left.value, ast.Name) and part.left.value.id == "mp"
                        and part.left.attr == "__version__" and len(part.comparators) == 1
                        and isinstance(part.ops[0], ast.NotEq)
                        and isinstance(part.comparators[0], ast.Constant)):
                    versions[node.name] = part.comparators[0].value
    if set(versions) != {"run_example", "run_team"}:
        raise ValueError("실행 코드의 버전 검사 구조가 달라졌습니다. 근거를 다시 확인하세요.")
    return versions


def source_contract(root=ROOT):
    example_doc = (root / "experiments/06/오윤식/LearnOpenCV 예제 실행기록.md").read_text(encoding="utf-8")
    team_doc = (root / "docs/03-dev-setup.md").read_text(encoding="utf-8")
    source = (root / "experiments/12/오윤식/compare_example.py").read_text(encoding="utf-8")
    example = re.search(r"pip install mediapipe==([\d.]+)", example_doc)
    environment = re.search(r"py -3\.12 -m venv ([-\w]+)", example_doc)
    team = re.search(r"pip install mediapipe==([\d.]+)", team_doc)
    if not all((example, environment, team)):
        raise ValueError("공식 문서에서 환경 이름·버전 근거를 읽지 못했습니다.")
    versions = required_versions(source)
    if example[1] != versions["run_example"] or team[1] != versions["run_team"]:
        raise ValueError("공식 설치 안내와 실행 코드의 MediaPipe 조건이 다릅니다.")
    output = root / "experiments/12/오윤식/outputs"
    for name in ("01_normal", "02_shallow", "03_occluded"):
        for kind, version in (("example", example[1]), ("team", team[1])):
            record = json.loads((output / f"{name}_{kind}.json").read_text(encoding="utf-8-sig"))
            if record["mediapipe"] != version or record["python"] != "3.12.10":
                raise ValueError(f"제출 JSON과 실행 조건이 다릅니다: {name}_{kind}")
    return environment[1], example[1], team[1]


def environment_block(contract):
    name, example, team = contract
    return f"""{START}
### 실행 환경 구분

- LearnOpenCV 예제(`example`·`verify_example_sequence`): **`{name}`**, Python 3.12.10·MediaPipe **{example}**. 이름·설치 버전의 근거는 `experiments/06/오윤식/LearnOpenCV 예제 실행기록.md`입니다.
- 우리 프로그램(`team`): Python 3.12.10·MediaPipe **{team}** Tasks. 실제 분석은 Python 실행기에 이 버전의 패키지 경로를 지정해 수행했습니다. 이 실행에 별도 가상환경 이름을 붙이지 않았습니다. 필요한 버전은 `docs/03-dev-setup.md`·`run_team()`·`*_team.json`으로 확인했습니다.
- 두 명령은 각 MediaPipe 버전을 확인한 뒤 별도 실행 환경에서 실행합니다. 예제용 환경을 그대로 켠 채 `team`을 실행하지 않습니다.

```powershell
# 예제 환경: {name}, MediaPipe {example}
python -c "import mediapipe; assert mediapipe.__version__ == '{example}'"
python -X utf8 -B -m experiments.12.오윤식.compare_example example --video '영상폴더/01_normal.mp4' --example-dir '저장소밖/learnopencv-squat' --output 'experiments/12/오윤식/outputs/01_normal_example.json'

# 우리 프로그램 실행 환경: MediaPipe {team} Tasks
python -c "import mediapipe; assert mediapipe.__version__ == '{team}'"
python -X utf8 -B -m experiments.12.오윤식.compare_example team --video '영상폴더/01_normal.mp4' --model '모델폴더/pose_landmarker_full.task' --output 'experiments/12/오윤식/outputs/01_normal_team.json'
python -X utf8 -B -m experiments.12.오윤식.compare_example join --example 'experiments/12/오윤식/outputs/01_normal_example.json' --team 'experiments/12/오윤식/outputs/01_normal_team.json' --output 'experiments/12/오윤식/outputs/01_normal_comparison.csv'
```
{END}"""


def check_body(body, contract):
    body = body.replace("\r\n", "\n")
    if body.count(START) != 1 or body.count(END) != 1:
        raise ValueError("환경 안내 보호 구역이 없거나 중복됐습니다.")
    first, last = body.index(START), body.index(END) + len(END)
    if body[first:last] != environment_block(contract):
        raise ValueError("환경 안내의 이름·버전·명령이 공식 근거와 다릅니다.")
    outside = body[:first] + body[last:]
    if re.search(r"venv[-_]lo\b", outside, flags=re.I):
        raise ValueError("보호 구역 밖에서 예제 환경 이름을 다시 정의하지 마세요.")
    if re.search(r"lo312|week10-mp|[A-Z]:[/\\]Users[/\\]", body, flags=re.I):
        raise ValueError("PR 본문에 불필요한 개인 환경 이름·경로가 포함됐습니다.")
    if "Refs #158" not in body or "Closes #158" in body:
        raise ValueError("관련 이슈는 Refs #158로 적으세요.")


def check_published(body, published, contract):
    check_body(published, contract)
    if body.replace("\r\n", "\n") != published.replace("\r\n", "\n"):
        raise ValueError("게시된 본문이 검사한 파일과 다릅니다.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--body", type=Path, required=True)
    parser.add_argument("--published", type=Path, help="게시 후 gh pr view --json body 응답")
    args = parser.parse_args()
    try:
        contract = source_contract()
        body = args.body.read_text(encoding="utf-8-sig")
        check_body(body, contract)
        if args.published:
            posted = json.loads(args.published.read_text(encoding="utf-8-sig"))["body"]
            check_published(body, posted, contract)
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"게시 검사 중단: {error}\n")
    print("환경 이름·공식 설치 버전·실행 조건·제출 JSON·본문 검사 통과")


if __name__ == "__main__":
    main()
