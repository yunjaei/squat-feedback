# 맨몸 스쿼트 피드백 장치

맨몸 스쿼트 한 세트를 측면 웹캠으로 촬영하고, 잘한 점·개선할 점을 근거 영상 구간과 함께 보여 주는 PC 프로그램 + 아두이노 프로토타입. 대학 융합프로젝트(5명, 2026년 2학기).

## 처음 왔다면

1. [개발 환경 세팅](docs/03-dev-setup.md)을 따라 Python 3.12.10, MediaPipe 1.0.1, VS Code를 설치한다.
2. [Projects 보드](https://github.com/users/yunjaei/projects/1)의 "이번 주 보드"에서 내 이름이 붙은 카드를 연다. 카드 하나가 작업 지시서 하나다.
3. 작업 지시서의 "하는 방법"을 따라 하거나, 내용을 통째로 AI에게 붙여 넣는다.

## 문서

| 문서 | 내용 |
|---|---|
| [기획서](docs/01-prd.md) | 무엇을 왜 만드는지 |
| [아키텍처](docs/02-architecture.md) | 모듈을 어떻게 나누는지, 누가 무엇을 맡는지 |
| [데이터 약속서](docs/05-data-contract.md) | 모듈끼리 주고받는 데이터 형식 (예시: [`samples/`](samples/)) |
| [로드맵](docs/04-roadmap.md) | 15주차까지의 흐름과 진행 방식 |
| [결정사항 및 검증 내역](docs/00-gap-analysis.md) | 정한 것(D), 정할 것(Q), 확인한 것(C), 확인할 것(V·L) |

## 폴더

| 폴더 | 내용 | 담당 |
|---|---|---|
| `src/domain/repetition` | 반복 인식 | 노지연 |
| `src/domain/assessment` | 자세 분석 | 오윤식 |
| `src/domain/models` | 공통 자료형 | 노지연·오윤식 |
| `src/application` | 촬영·분석 진행 관리, 저장 인터페이스 | 윤재이 |
| `src/adapters/video`, `src/adapters/pose` | 영상 입력·녹화, MediaPipe 연결 | 노지연 |
| `src/adapters/repository` | 기록·결과 저장 | 윤재이 |
| `src/adapters/device` | 아두이노 통신 (PC 쪽) | 서준영 |
| `src/presentation` | 화면 | 장필규 |
| `src/bootstrap` | 프로그램 조립 | 윤재이 |
| `arduino` | 아두이노 프로그램 | 서준영 |
| `experiments/주차/이름` | 주차별 실험 결과물 | 각자 |

`src/`와 `arduino/`는 코드를 처음 만들 때 생긴다. 모듈별 책임과 하면 안 되는 것은 [아키텍처](docs/02-architecture.md) 2절에 있다.

## AI로 작업할 때

- **Codex**: 저장소 맨 위 폴더에서 실행한다. 맨 위의 `AGENTS.md`(공통 규칙)를 자동으로 읽는다.
- **Claude Code**: `CLAUDE.md`가 같은 `AGENTS.md`를 불러온다.
- 작업 지시서 이슈의 내용을 통째로 붙여 넣고 시작한다.

## 결과물 올리기

- 브랜치 `내이름/주제`를 만들어 커밋하고 `develop`으로 PR을 올린다.
- 실험 결과물은 `experiments/주차/내이름/`에 넣는다.
- **영상 파일은 올리지 않는다.** 구글 드라이브 공유 폴더에 둔다. 폴더 구조는 [로드맵의 진행 방식](docs/04-roadmap.md#진행-방식)을 따른다.

## 실행 방법

아직 프로그램 코드가 없다. 모듈을 처음 연결하는 11주차에 실행 명령과 시험 영상으로 확인하는 방법을 여기에 적는다.
