# 맨몸 스쿼트 피드백 장치

맨몸 스쿼트 한 세트를 측면 웹캠으로 촬영하고, 잘한 점·개선할 점을 근거 영상 구간과 함께 보여 주는 PC 프로그램 + 아두이노 프로토타입. 대학 융합프로젝트(5명, 2026년 2학기).

## 처음 왔다면

1. [개발 환경 세팅](docs/03-dev-setup.md)을 따라 Python 3.12.10, MediaPipe 1.0.1, VS Code를 설치한다. 이어서 [PR 올리는 방법](docs/06-pr-guide.md) 3절로 저장소를 받고 gh를 설치·로그인한다.
2. [이슈 목록](https://github.com/yunjaei/squat-feedback/issues?q=is%3Aissue+is%3Aopen+label%3A%EC%9E%91%EC%97%85)에서 이번 주 `[N주차] 작업지시서`를 열고 내 이름이 붙은 부분을 찾는다.
3. "하는 방법"을 읽고 직접 해 본다. 막히는 부분은 AI에게 물어본다. 끝나면 내 체크박스를 클릭해 체크한다.

## 문서

| 문서 | 내용 |
|---|---|
| [기획서](docs/01-prd.md) | 무엇을 왜 만드는지 |
| [아키텍처](docs/02-architecture.md) | 모듈을 어떻게 나누는지, 누가 무엇을 맡는지 |
| [개발 환경 세팅](docs/03-dev-setup.md) | Python·MediaPipe·VS Code·Git 설치 |
| [로드맵](docs/04-roadmap.md) | 15주차까지의 흐름과 진행 방식 |
| [데이터 약속서](docs/05-data-contract.md) | 모듈끼리 주고받는 데이터 형식 (예시: [`samples/`](samples/)) |
| [PR 올리는 방법](docs/06-pr-guide.md) | gh 설치, 작업 전·후 순서, 리뷰와 머지 |
| [결정사항 및 검증 내역](docs/00-gap-analysis.md) | 정한 것(D), 정할 것(Q), 확인한 것(C), 확인할 것(V·L) |
| [조사 결과](docs/research/) | 출처에서 확인한 조사 내용 (압력 센서 등) |

## 코드 폴더

코드 폴더 구조는 [아키텍처](docs/02-architecture.md) 3절을 본다.

## AI로 작업할 때

- **Codex**: 저장소 맨 위 폴더에서 실행한다. 맨 위의 `AGENTS.md`(공통 규칙)를 자동으로 읽는다.
- **Claude Code**: `CLAUDE.md`가 같은 `AGENTS.md`를 불러온다.
- AI가 만든 코드나 문서는 왜 그렇게 했는지 설명을 듣고 이해한 뒤 커밋한다.

## PR 올리기

처음부터 끝까지의 순서와 AI에게 시킬 문장은 **[PR 올리는 방법](docs/06-pr-guide.md)**에 있다. 요약:

1. **작업 전**: `develop`인지 확인하고 `git pull origin develop`으로 최신 내용을 받는다. `develop`에서는 커밋하지 않는다.
2. **작업 후**: 내 브랜치(`영어 GitHub 아이디/주제`)를 새로 만들어 내 파일만 커밋하고 push한다. 직접 명령어로 하거나 AI에게 부탁한다.
3. AI에게 무엇을 했고 무엇을 봤는지 알려 주고 PR을 올려 달라고 한다(양식 칸은 다 채우지 않아도 됨, 관련 이슈는 `Refs #번호`). 올라간 PR을 GitHub에서 확인하고 제목·본문을 필요하면 고친다. 캡처는 PR 본문 맨 아래에 붙인다. 디스코드에 알린다.
4. 윤재이가 리뷰하고 "머지해도 된다"고 하면 **PR을 올린 본인이 squash 머지**한다. 머지 후 `develop`으로 이동 → `git pull origin develop` → 작업 브랜치 삭제 → `git fetch --prune` 순서로 정리한다.

**영상 파일은 올리지 않는다.** [구글 드라이브 공유 폴더](https://drive.google.com/drive/folders/17eDTYQAeKu0G8-7UqFwctzV0BpEb1GMa)에 둔다. 초대받은 팀원만 열 수 있다. 폴더 구조는 [로드맵의 진행 방식](docs/04-roadmap.md#진행-방식)을 따른다.

## 실행 방법

아직 프로그램 코드가 없다. 모듈을 처음 연결하는 11주차에 실행 명령과 시험 영상으로 확인하는 방법을 여기에 적는다.
