# AGENTS.md

AI(Codex·Claude)가 이 저장소에서 지킬 운영 규칙이다. `CLAUDE.md`는 이 파일을 불러온다. 맨몸 스쿼트 한 세트를 측면 웹캠으로 찍어 잘한 점·개선할 점을 근거 영상 구간과 함께 보여 주는 PC 프로그램 + 아두이노 프로토타입(대학 융합프로젝트, 5명). 팀원 대부분이 개발 경험이 없다.

이 파일에는 잘 바뀌지 않는 규칙만 둔다. 결정·문서 안내는 `README.md`와 `docs/00-gap-analysis.md`를 본다.

## 작업 규칙

1. **내 모듈 폴더 안에서만 고친다.** 다른 모듈이나 공통 문서(`docs/05-data-contract.md` 등)를 바꿔야 하면 먼저 이슈로 알리고 담당자 검토를 받는다. 모듈별 담당은 `docs/02-architecture.md` 3절을 따른다.
2. **영상 파일은 커밋하지 않는다.** 구글 드라이브 공유 폴더에 둔다.
3. 코드 주석, 화면 문구, 문서, 커밋·PR, 설명은 한국어로 쓴다.

## Git 규칙

- **새 작업 전**: 현재 브랜치가 `develop`인지 확인하고 `git pull origin develop`으로 최신 내용을 받는다. `develop`이 아니면 `develop`으로 이동하되, 커밋하지 않은 변경이 있으면 이동하지 말고 사용자에게 알린다. 단, 이미 올린 PR을 리뷰 받아 고칠 때는 develop으로 가지 않고 **그 PR의 작업 브랜치에서** 고쳐 커밋·push한다.
- **`develop`에서는 커밋하지 않는다.** 작업이 끝나면 `영어 GitHub 아이디/주제` 브랜치(예: `jiyeonlove04-wq/week06-pose`)를 새로 만들어 커밋한다. 앞부분은 PR을 올리는 사용자의 아이디여야 하며, 다른 사람 브랜치에서는 커밋하지 않는다.
- **커밋·PR 제목**: `종류: 한국어 설명` (종류: feat, fix, docs, refactor, test, chore, style, perf, build, ci, remove). 사용자가 작업한 파일만 커밋하고, 커밋 전에 파일 목록을 보여 준다.
- **PR**: 사용자가 요청하면 `.github/pull_request_template.md` 양식으로 제목·본문을 쓰고 `gh pr create --base develop`으로 올린 뒤 링크를 알려 준다. 관련 이슈는 이번 주 작업지시서를 `gh issue list --label 작업 --state open`으로 찾아 `Refs #번호`로 적는다(`Closes` 금지). 한 번에 올릴 수 있는 작업은 PR 하나로 모은다. 다른 팀원이 먼저 받아야 하는 결과물이거나 공통 문서·다른 모듈을 고칠 때만 나눈다. 이 분리 사유에 해당하지 않고, 같이 올릴 작업의 PR이 머지 전으로 열려 있으면 새 PR 대신 그 브랜치에 커밋을 추가한다.
- **머지**: 윤재이가 리뷰하고 "머지해도 된다"고 한 뒤 PR을 올린 사람이 **squash 머지**한다(팀 약속, 윤재이의 PR은 본인이 리뷰). AI는 사용자가 시키기 전에는 머지하지 않는다. `develop`에 직접 push하지 않는다.
- **머지 후**: `develop`으로 이동 → `git pull origin develop` → 작업 브랜치 삭제(squash 머지라 `git branch -D`) → `git fetch --prune`. 머지한 브랜치는 다시 쓰지 않는다.
- **자동 검사**: 통과해야 `develop`에 머지된다. 검사별 뜻과 실패했을 때 할 일은 `docs/06-pr-guide.md` 8단계를 본다. import 방향 검사는 `python -m unittest discover -s tests`로 직접 돌려 볼 수 있다.
