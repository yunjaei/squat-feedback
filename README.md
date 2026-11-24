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
| [최종 발표 구성](presentation/final-outline.md) | 14주차 발표 슬라이드의 장별 내용·발표자·재료 |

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
3. AI에게 무엇을 했고 무엇을 봤는지 알려 주고 PR을 올려 달라고 한다(양식 칸은 다 채우지 않아도 됨, 관련 이슈는 `Refs #번호`). 올라간 PR을 GitHub에서 확인하고 제목·본문을 필요하면 고친다. 캡처와 영상은 PR 본문 맨 아래에 붙인다. 디스코드에 알린다.
4. 윤재이가 리뷰하고 "머지해도 된다"고 하면 **PR을 올린 본인이 squash 머지**한다. 머지 후 `develop`으로 이동 → `git pull origin develop` → 작업 브랜치 삭제 → `git fetch --prune` 순서로 정리한다.

**영상 파일은 커밋하지 않는다.** 새로 찍은 영상은 PR 본문 입력칸에 끌어다 놓아 첨부한다. 저장소가 비공개라 팀원만 볼 수 있다. 11주차까지의 영상은 [구글 드라이브 공유 폴더](https://drive.google.com/drive/folders/17eDTYQAeKu0G8-7UqFwctzV0BpEb1GMa)에 있다(초대받은 팀원만 열 수 있다, 폴더 구조는 [로드맵의 진행 방식](docs/04-roadmap.md#진행-방식)).

## 실행 방법

웹캠으로 촬영하고 → 분석하고 → 결과 화면을 보는 프로그램을 실행하는 방법이다.

**처음 한 번만 준비**

1. 명령 프롬프트에서 `python --version`이 `Python 3.12.10`인지 본다. 다르면 [개발 환경 세팅](docs/03-dev-setup.md)을 먼저 따른다.
2. `python -m pip install PySide6 pyserial mediapipe==1.0.1`
3. MediaPipe 모델 [`pose_landmarker_full.task`](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task)를 내려받아 `다운로드` 폴더에 둔다. 다른 곳에 두면 실행할 때 `--model 위치`를 붙인다.

**장치 연결** (센서·부저를 쓸 때만)

1. 압력 센서 컨트롤러를 USB로 꽂고 Snowforce3를 켠 뒤 Raw ADC TCP 송신을 켠다(포트 3800).
2. 부저 아두이노를 USB로 꽂고, 장치 관리자 → 포트(COM & LPT)에서 COM 번호를 확인한다.
3. 웹캠을 세로로 돌려 사용자 왼쪽 측면에 두고, 머리부터 발끝까지 보이게 한다(D38). 센서는 왼발 뒤꿈치 아래에 두고 양말을 신는다(D29·D41).

**실행** (저장소 맨 위 폴더에서)

| 상황 | 명령 |
|---|---|
| 웹캠 + 센서 + 부저 | `python -m src.bootstrap.run_app --buzzer-port COM3` (COM3 자리에 확인한 번호) |
| 웹캠 + 센서 (부저 없음) | `python -m src.bootstrap.run_app` |
| 웹캠만 (센서 없음) | `python -m src.bootstrap.run_app --pressure none` |
| 웹캠 + 압력 기록 재생 (센서·부저 없이 시험) | `python -m src.bootstrap.run_app --pressure replay` |
| 고를 수 있는 값 전체 보기 | `python -m src.bootstrap.run_app --help` |

1. 처음에 `압력 센서 연결: 됨, 부저: COM3`이 나오는지 본다. `안내:` 줄이 나오면 연결하지 못한 이유다.
2. 센서 위에 먼저 선 뒤 **촬영 시작**을 누르고, 미리보기가 뜬 뒤 2초 넘게 가만히 선다. 녹화 시작 뒤 처음 2초로 본인 기준값을 잰다.
3. 스쿼트 5회를 하면 자동으로 끝나고, 분석 → 결과 화면으로 넘어간다. 중간에 멈추려면 **촬영 종료**를 누른다. 60초가 지나면 자동으로 끝난다.
4. **분석이 끝날 때까지 창을 닫지 않는다.** 닫으면 분석 결과 파일이 생기지 않는다.

**막히면**

- 미리보기가 거꾸로 서면 창을 닫고 `--rotation -90`을 붙여 다시 실행한다.
- 노트북 내장 카메라가 나오면 `--camera 1`을 붙인다.
- 웹캠 대신 영상 파일로 시험하려면 `--camera 영상위치 --rotation 0`을 넣는다. 이미 바로 선 영상이므로 돌리지 않는다. 영상이 5번째 반복 뒤 1초 안에 끝나면 "카메라 입력이 끊겼습니다" 오류로 끝나므로, 끝에 서 있는 구간이 있는 영상을 쓴다.

**끝나면 생기는 파일**: `C:\Users\(내 이름)\squat-feedback-records\` 폴더에 촬영마다 아래 파일이 생긴다(`--output-dir`로 바꿀 수 있다). 위치는 명령 프롬프트의 `저장:` 줄에도 나온다. 촬영 중 횟수가 바뀐 시각은 `_log.txt`에 남는다.

| 파일 | 내용 | 생기는 때 |
|---|---|---|
| `<세션>.mp4` | 녹화 영상(30fps) | 촬영이 끝나자마자 |
| `<세션>_pressure.json` | 압력 기록(약속서 6절). 시각은 녹화 첫 장면이 0ms | 촬영이 끝나자마자 (센서를 쓸 때). 촬영 오류로 끝나거나 촬영 중 프로그램을 꺼도 그때까지 받은 기록을 남긴다 |
| `<세션>_alert.json` | 본인 기준값, 들림 감지 시각, 부저 `ACK` 시각, 알림이 꺼진 이유 | 촬영이 끝나자마자 (센서를 쓸 때). 촬영 오류로 끝나거나 촬영 중 프로그램을 꺼도 남긴다 |
| `<세션>_analysis.json` | 분석 결과(반복·평가). 결과 화면이 받은 것과 같다(약속서 8절) | 분석이 끝난 뒤 |
| `<세션>_log.txt` | 명령 프롬프트에 찍힌 내용(실행 값, 센서·부저 연결, 촬영 중 횟수가 바뀐 시각, 저장·오류 안내)에 PC 시각을 붙인 것 | 촬영을 시작하면 바로 생기고 줄이 늘 때마다 다시 써진다. **촬영 오류로 끝나거나 중간에 프로그램을 꺼도 남는다** |
