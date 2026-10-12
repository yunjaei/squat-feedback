# AGENTS.md

AI(Codex·Claude)가 이 저장소에서 지킬 운영 규칙이다. `CLAUDE.md`는 이 파일을 불러온다. 맨몸 스쿼트 한 세트를 측면 웹캠으로 찍어 잘한 점·개선할 점을 근거 영상 구간과 함께 보여 주는 PC 프로그램 + 아두이노 프로토타입(대학 융합프로젝트, 5명). 팀원 대부분이 개발 경험이 없다.

## 먼저 읽을 문서

- `docs/00-gap-analysis.md`: 결정(D)·미결(Q)·확인(C)·검증(V/L). **결정이 바뀌면 이 문서를 먼저 고친다.**
- `docs/02-architecture.md` 3절: 모듈별 담당자와 경계. 코드 작업 전에 읽는다.
- `docs/05-data-contract.md`: 모듈끼리 주고받는 데이터 형식. 예시는 `samples/`.
- 그 밖: `01-prd`(목적·범위), `03-dev-setup`(설치), `04-roadmap`(주차 흐름·학사 일정), `06-pr-guide`(PR 순서 자세히), `07-test-strategy`(테스트 기준·단계별 시작 조건), `research/`(조사 결과)
- 이번 주 할 일: GitHub 이슈 `[N주차] 작업지시서`(라벨 `작업`). 미결 사항: 이슈(라벨 `미결사항`), 다룰 주는 작업지시서에 링크로 적힌다. 주차는 2026-09-01 수업 주를 1주차로 센다.

## 코드·문서 규칙

1. **내 모듈 폴더 안에서만 고친다.** 다른 모듈이나 `docs/05-data-contract.md`를 바꿔야 하면 먼저 이슈로 알리고 담당자 검토를 받는다.
2. **데이터 형식은 `05-data-contract.md`를 따른다.** 없는 필드 이름·단위를 새로 만들지 않는다.
3. **핵심 분석(`src/domain`)은 UI·MediaPipe·카메라·파일 저장·직렬 통신을 직접 호출하지 않는다.**
4. **Python 3.12.10, MediaPipe 1.0.1(D28).** 1.0.1에는 `mp.solutions`가 없다. Tasks 방식(`PoseLandmarker` + 모델 파일)만 쓴다(C11).
5. **새 라이브러리 설치나 버전 변경 전에 이슈로 알린다.** 팀 전원의 환경이 같아야 한다.
6. **영상 파일은 커밋하지 않는다.** 구글 드라이브 공유 폴더에 둔다. 실험 결과물은 `experiments/주차/이름/`.
7. 다른 모듈이 없으면 `samples/` 예시 파일로 혼자 시험할 수 있게 만든다.
8. **결정과 검증을 구분한다.** 만들었다거나 계획했다고 검증 완료로 적지 않는다.
9. **범위를 넓히지 않는다.** 추후 기능이나 미확정 수치를 문서에 임의로 넣지 않고, 미결 사항(Q)은 담당자가 정하기 전까지 확정하지 않는다. 같은 내용을 여러 문서에 반복하지 않는다.
10. 코드 주석, 화면 문구, 문서, 설명은 한국어로 쓴다. 전문 용어는 처음 쓸 때 쉬운 말로 풀고, 확인하지 않은 것은 확인하지 않았다고 말한다.

## Git 규칙

- **새 작업 전**: 현재 브랜치가 `develop`인지 확인하고 `git pull origin develop`으로 최신 내용을 받는다. `develop`이 아니면 `develop`으로 이동하되, 커밋하지 않은 변경이 있으면 이동하지 말고 사용자에게 알린다. 단, 이미 올린 PR을 리뷰 받아 고칠 때는 develop으로 가지 않고 **그 PR의 작업 브랜치에서** 고쳐 커밋·push한다.
- **`develop`에서는 커밋하지 않는다.** 작업이 끝나면 `영어 GitHub 아이디/주제` 브랜치(예: `jiyeonlove04-wq/week06-pose`)를 새로 만들어 커밋한다. 앞부분은 PR을 올리는 사용자의 아이디여야 하며, 다른 사람 브랜치에서는 커밋하지 않는다.
- **커밋·PR 제목**: `종류: 한국어 설명` (종류: feat, fix, docs, refactor, test, chore, style, perf, build, ci, remove). 사용자가 작업한 파일만 커밋하고, 커밋 전에 파일 목록을 보여 준다.
- **PR**: 사용자가 요청하면 `.github/pull_request_template.md` 양식으로 제목·본문을 쓰고 `gh pr create --base develop`으로 올린 뒤 링크를 알려 준다. 관련 이슈는 이번 주 작업지시서를 `gh issue list --label 작업 --state open`으로 찾아 `Refs #번호`로 적는다(`Closes` 금지). 한 번에 올릴 수 있는 작업은 PR 하나로 모은다. 다른 팀원이 먼저 받아야 하는 결과물이거나 공통 문서·다른 모듈을 고칠 때만 나눈다. 이 분리 사유에 해당하지 않고, 같이 올릴 작업의 PR이 머지 전으로 열려 있으면 새 PR 대신 그 브랜치에 커밋을 추가한다.
- **머지**: 윤재이가 리뷰하고 "머지해도 된다"고 한 뒤 PR을 올린 사람이 **squash 머지**한다(팀 약속, 윤재이의 PR은 본인이 리뷰). AI는 사용자가 시키기 전에는 머지하지 않는다. `develop`에 직접 push하지 않는다.
- **머지 후**: `develop`으로 이동 → `git pull origin develop` → 작업 브랜치 삭제(squash 머지라 `git branch -D`) → `git fetch --prune`. 머지한 브랜치는 다시 쓰지 않는다.
- **자동 검사**(통과해야 `develop`에 머지, `main`은 `import-rules-approval` 등록 전): `check-branch-name`(형식과 브랜치 주인), `validate-pr-title`(제목 형식), `pr-base-check`(`main`으로는 `develop`만), `import-rules`(import 방향, 직접 실행: `python -m unittest discover -s tests`), `import-rules-approval`(`tests/`나 import 검사 워크플로를 바꾸면 윤재이 승인, 승인 뒤 Re-run).
