# PR 올리는 방법

GitHub를 처음 쓰는 사람도 따라 할 수 있게 순서대로 적었습니다.

- **처음 한 번만**: [3단계](#3-처음-한-번만-준비하기)(저장소 받기, gh 설치·로그인)
- **작업할 때마다**: [4. 작업 전](#4-작업-전-최신-develop인지-확인하기) → 작업 → [5. 작업 후](#5-작업-후-브랜치-만들고-pr-올리기) → [6. 리뷰와 머지](#6-리뷰받고-머지하기) → [7. 머지 후 정리](#7-머지-후-정리하기)
- 막히면 혼자 붙잡지 말고, 화면을 캡처해서 디스코드에 올려 주세요.

## 목차

1. [먼저 알아 둘 말](#1-먼저-알아-둘-말)
2. [지켜야 할 규칙](#2-지켜야-할-규칙)
3. [처음 한 번만: 준비하기](#3-처음-한-번만-준비하기)
4. [작업 전: 최신 develop인지 확인하기](#4-작업-전-최신-develop인지-확인하기)
5. [작업 후: 브랜치 만들고 PR 올리기](#5-작업-후-브랜치-만들고-pr-올리기)
6. [리뷰받고 머지하기](#6-리뷰받고-머지하기)
7. [머지 후 정리하기](#7-머지-후-정리하기)
8. [문제 해결](#8-문제-해결)

---

## 1. 먼저 알아 둘 말

| 말 | 쉬운 뜻 |
|---|---|
| **저장소** | 우리 프로젝트 파일이 모여 있는 곳 |
| **로컬** | **내 컴퓨터**에 있는 저장소 복사본. 여기서 고친 내용은 올리기 전까지 나만 볼 수 있습니다. |
| **오리진(origin)** | **GitHub에 있는** 팀 공용 저장소. 모두가 보는 곳입니다. |
| **브랜치** | 원본을 건드리지 않고 따로 작업하는 **나만의 작업 줄기** |
| **`develop`** | 팀의 원본 브랜치. 직접 고칠 수 없고 PR로만 합칩니다. |
| **커밋(commit)** | 고친 내용을 로컬에 "저장 지점"으로 남기는 것 |
| **푸시(push)** | 로컬의 커밋을 오리진(GitHub)으로 **올리는** 것 |
| **풀(pull)** | 오리진의 최신 내용을 로컬로 **받아 오는** 것 |
| **PR(Pull Request)** | "내 브랜치 내용을 `develop`에 합쳐 주세요"라는 **요청서** |
| **리뷰** | 윤재이가 PR 내용을 확인하고 "머지해도 된다" 또는 "고쳐 주세요"라고 알려 주는 것 |
| **머지(merge)** | PR을 `develop`에 합치는 것. **윤재이가 리뷰한 뒤 PR을 올린 본인이** 합니다. |
| **Git Bash** | Git 명령어를 입력하는 검은 창. Git을 설치할 때 함께 설치됩니다. |
| **gh (GitHub CLI)** | GitHub의 PR 만들기 같은 일을 명령어로 하게 해 주는 프로그램. AI가 PR을 올릴 때도 이것을 씁니다. |

```text
내 컴퓨터 (로컬)                          GitHub (오리진)
develop ──(pull: 받기)────────────────── develop
   └─ 내아이디/주제 ──(push: 올리기)──→ 내아이디/주제 ──(PR → 윤재이 리뷰 → 본인이 머지)──→ develop
```

## 2. 지켜야 할 규칙

1. **작업 전에는 항상 최신 `develop`을 받습니다.** ([4단계](#4-작업-전-최신-develop인지-확인하기))
2. **`develop`에서는 커밋하지 않습니다.** 작업이 끝나면 내 브랜치를 만들어서 거기에 커밋합니다.
3. **다른 사람 브랜치(예: `yunjaei/...`)에서 작업하지 않습니다.** 브랜치 이름은 영어로 `내GitHub아이디/주제`입니다. 앞부분이 PR을 올린 사람의 아이디와 다르면 자동 검사가 실패합니다.
4. **윤재이가 "머지해도 돼요"라고 한 뒤에 본인이 머지합니다.** 머지 버튼은 리뷰 전에도 켜져 있지만, 리뷰 전에는 누르지 않습니다. (윤재이의 PR은 윤재이가 직접 리뷰하고 머지합니다.)
5. **영상 파일은 커밋하지 않습니다.** 새로 찍은 영상은 PR 본문 입력칸에 끌어다 놓아 첨부합니다. 11주차까지의 영상은 구글 드라이브 공유 폴더에 있습니다.

| 팀원 | GitHub 아이디 (브랜치 앞부분) |
|---|---|
| 윤재이 | `yunjaei` |
| 노지연 | `jiyeonlove04-wq` |
| 오윤식 | `ohyoonsik` |
| 장필규 | `JangPilKyu` |
| 서준영 | `kinaitosa` |

## 3. 처음 한 번만: 준비하기

### 3-1. Git Bash 열기

Windows 키를 누르고 `Git Bash`를 입력한 뒤 Enter. 검은 창이 열립니다. 이 문서의 명령어는 모두 이 창에 입력합니다.

> VS Code 안에서 쓰려면 **Terminal → New Terminal**을 연 뒤, 터미널 오른쪽 위 `+` 옆의 ▼를 눌러 **Git Bash**를 고릅니다.

### 3-2. 저장소 받기

이미 받아 둔 사람은 3-3으로 건너뛰세요. 아래를 한 줄씩 붙여 넣고 Enter. (Git Bash에서 붙여 넣기는 **Shift + Insert** 또는 마우스 오른쪽 버튼 → Paste)

```bash
cd ~/Documents
git clone https://github.com/yunjaei/squat-feedback.git
cd squat-feedback
```

문서 폴더 안에 `squat-feedback` 폴더가 생깁니다. VS Code에서는 **File → Open Folder** → `문서\squat-feedback`을 엽니다.

> 예전에 `project-name-tbd`라는 이름으로 받아 둔 사람은 그 폴더에서 `git remote set-url origin https://github.com/yunjaei/squat-feedback.git`을 한 번 입력하세요. 저장소 이름이 바뀌었기 때문입니다.

### 3-3. 내 이름 설정

커밋에 누가 했는지 남기기 위한 것입니다. `홍길동`과 이메일을 내 것으로 바꿔 입력합니다. 이메일은 GitHub에 가입한 이메일을 씁니다.

```bash
git config --global user.name "홍길동"
git config --global user.email "내이메일@example.com"
git config --global core.quotepath false
```

> 마지막 줄은 `git status`에서 한글 파일·폴더 이름(예: `experiments/06/노지연`)이 `"experiments/06/\353\205\270..."`처럼 숫자로 깨져 보이지 않게 하는 설정입니다.

### 3-4. gh(GitHub CLI) 설치

**방법 A (명령어)**: Git Bash에 입력합니다.

```bash
winget install --id GitHub.cli --accept-source-agreements --accept-package-agreements
```

`Successfully installed`가 나오면 설치된 것입니다.

**방법 B (설치 파일)**: 방법 A가 안 되면 [cli.github.com](https://cli.github.com/)에서 **Download for Windows**를 눌러 받은 파일을 실행하고 **Next**를 계속 누릅니다.

설치가 끝나면 **Git Bash를 닫았다가 다시 열고** 확인합니다.

```bash
gh --version
```

`gh version 2.xx.x`처럼 버전이 나오면 성공입니다.

### 3-5. gh 로그인

```bash
gh auth login --hostname github.com --git-protocol https --web
```

1. 질문이 나오면 Enter(또는 `Y`)를 누릅니다.
2. 화면에 `XXXX-XXXX` 같은 **일회용 코드**가 나옵니다. 메모하고 Enter를 누르면 브라우저가 열립니다.
3. 브라우저에서 GitHub에 로그인한 뒤 코드를 입력하고 **Authorize**를 누릅니다.
4. Git Bash로 돌아와 확인합니다.

```bash
gh auth status
```

`Logged in to github.com account 내아이디`가 나오면 성공입니다.

> 3-4·3-5의 설치·로그인 과정은 아직 팀원 PC에서 직접 따라 해 보지 않았습니다. 다른 화면이 나오면 캡처해서 디스코드에 올려 주세요.

## 4. 작업 전: 최신 develop인지 확인하기

작업을 **시작하기 전에 매번** 합니다. 다른 팀원이 합친 내용을 먼저 받아야 내 작업이 최신 파일 위에서 시작됩니다. **이걸 빼먹으면 나중에 충돌이 납니다.**

Git Bash에서 저장소 폴더로 이동한 뒤 입력합니다. 3-2대로 받았다면 `cd ~/Documents/squat-feedback`, 예전에 받아 둔 `project-name-tbd` 폴더를 그대로 쓴다면 그 폴더의 실제 위치로 이동합니다(예: `cd ~/Documents/project-name-tbd`).

> 이미 올린 PR을 리뷰 받아 **고치는 중**이라면 4단계를 하지 않습니다. develop으로 가지 말고 [6단계](#6-리뷰받고-머지하기)대로 그 PR의 브랜치에서 고칩니다.

**4-1. 지금 브랜치 확인**

```bash
git status
```

| 첫 줄 | 할 일 |
|---|---|
| `On branch develop` | 4-2로 갑니다. |
| `On branch 다른이름` (지난 작업 브랜치 등) | 아래 "develop이 아닐 때"를 먼저 합니다. |

**develop이 아닐 때**
- `git status`에 `nothing to commit, working tree clean`이 보이면 develop으로 이동합니다.
  ```bash
  git switch develop
  ```
- `nothing to commit, working tree clean`이 **안 보이면**(빨간 글씨든 초록 글씨든 파일 이름이 보이면) 아직 커밋하지 않은 변경이 있는 것입니다. **이동하지 말고 멈춥니다.** 무엇인지 모르겠으면 화면을 캡처해 디스코드에 올립니다.

**4-2. 최신 내용 받기**

```bash
git pull origin develop
```

`Already up to date.` 또는 받아 온 파일 목록이 나오면 준비 끝입니다. 이제 작업합니다. **작업 중에는 커밋하지 않습니다.**

**AI로 준비할 때**: 위 4-1·4-2를 아래처럼 부탁해도 됩니다.

> 지금 git 브랜치가 develop인지 확인해 줘. develop이 아니면 develop으로 이동해 줘. 커밋하지 않은 변경이 있으면 이동하지 말고 멈춰서 알려 줘. develop이면 `git pull origin develop`으로 최신 내용을 받아 줘. develop에서는 커밋하지 마. 준비가 끝나면 `git status` 결과를 보여 줘.

## 5. 작업 후: 브랜치 만들고 PR 올리기

작업을 다 했으면 **① 내 브랜치를 만들어 커밋·push하고 → ② AI에게 PR을 올려 달라고 하고 → ③ GitHub에서 확인·수정합니다.** 커밋하지 않은 변경은 새 브랜치를 만들 때 그대로 따라가므로, 작업이 끝난 뒤에 브랜치를 만들어도 됩니다.

### 5-1. 브랜치 만들고 커밋·push하기

명령어를 직접 입력해도 되고, AI에게 부탁해도 됩니다.

**직접 명령어로**: `jiyeonlove04-wq/week06-pose`, `experiments/06/노지연`, 커밋 메시지는 내 것으로 바꿉니다.

```bash
git switch -c jiyeonlove04-wq/week06-pose
git status
git add experiments/06/노지연
git commit -m "docs: 6주차 노지연 관절 좌표 결과"
git push -u origin jiyeonlove04-wq/week06-pose
```

| 명령 | 하는 일 |
|---|---|
| `git switch -c 내아이디/주제` | 내 브랜치를 새로 만들고 그 브랜치로 이동 (영어만) |
| `git status` | 바뀐 파일 확인. **영상 파일이나 다른 사람 폴더 파일이 보이면 멈춥니다** |
| `git add 내폴더` | 올릴 파일 고르기 (내 폴더만) |
| `git commit -m "종류: 설명"` | 저장 지점 만들기. 종류는 아래 표 |
| `git push -u origin 내아이디/주제` | GitHub에 올리기 |

| 커밋·PR 종류 | 언제 |
|---|---|
| `docs` | 결과표, CSV, 촬영 메모, 문서 (설명·관찰과 캡처는 PR 본문에) |
| `feat` | 새 기능 코드 |
| `fix` | 고장 난 코드 고치기 |

**AI에게 부탁할 때**: `< >` 부분을 바꿔서 붙여 넣습니다.

> 내 작업이 끝났어. AGENTS.md의 Git 규칙대로 `<내GitHub아이디/주제>` 이름으로 작업 브랜치를 만들어 줘(영어만). 내가 작업한 파일만 커밋해 줘. 영상 파일과 내 폴더 밖의 파일은 넣지 마. 커밋 전에 넣을 파일 목록을 보여 줘. 그다음 작업 브랜치를 push해 줘.

### 5-2. AI에게 PR 올려 달라고 하기

> `.github/pull_request_template.md` 양식을 참고해 PR 제목(`종류: 설명`)과 본문을 써서 `gh pr create --base develop`으로 PR을 올려 줘. 양식 칸을 다 채울 필요는 없고, 내 작업에 맞지 않는 칸은 빼도 돼. 요약, 무엇을 했고 무엇을 봤는지, 관련 이슈는 꼭 써. 내가 한 일과 본 것: `<예: 01_normal 영상에서 4회 중 4회를 셌고, 03_occluded는 가려진 구간에서 1회를 놓쳤다>`. 관련 이슈는 이번 주 작업지시서(라벨 `작업`, 열려 있는 이슈)를 찾아서 `Refs #번호`로 써. 올린 뒤 PR 링크를 알려 줘. 머지는 하지 마.

> 관련 이슈에 `Closes`는 쓰지 않습니다. 쓰면 머지될 때 그 주 작업지시서 이슈 전체가 닫힙니다.

### 5-3. GitHub에서 확인하고 수정하기

AI가 알려 준 PR 링크를 열어 확인합니다.

1. 위쪽에 `develop` ← `내아이디/주제`로 되어 있는지 확인합니다.
2. **Files changed** 탭에서 **내 파일만** 들어갔는지 확인합니다.
3. **제목**이 `종류: 설명` 형식이고 내 작업과 맞는지 확인합니다. 고치려면 제목 오른쪽 **Edit**을 눌러 고치고 **Save**를 누릅니다.
4. **본문**이 내 작업과 맞는지 확인합니다. 고치려면 본문 오른쪽 위 **···** → **Edit**을 눌러 고치고 **Update comment**를 누릅니다. 맨 아래 관련 이슈가 `Refs #이번주작업지시서번호`인지도 봅니다.
5. **캡처나 영상**이 있으면 본문 **Edit** 화면에서 본문 맨 아래(관련 이슈 아래)를 클릭하고, 사진 파일을 끌어다 놓거나 복사한 뒤 **Ctrl+V**로 붙여 넣습니다. `![image](https://...)` 같은 글자가 생기면 업로드가 끝난 것입니다. 사진마다 위 줄에 무엇을 찍은 것인지 한 줄 적고 **Update comment**를 누릅니다. 영상(mp4)도 같은 방법으로 끌어다 놓습니다. 사진과 영상은 저장소에 커밋하지 않습니다.

### 5-4. 자동 검사 확인하고 알리기

1. **자동 검사 확인**: 잠시 뒤 PR 아래쪽에 초록 체크 3개가 뜨면 통과입니다. 빨간 X가 뜨면 [8단계](#8-문제-해결)를 봅니다.
2. **디스코드에 알리기**: PR 알림 채널에 올립니다.

```text
PR 올렸습니다: docs: 6주차 노지연 관절 좌표 결과
https://github.com/yunjaei/squat-feedback/pull/번호
```

## 6. 리뷰받고 머지하기

**수정 요청(Request changes)이 오면**: 새 브랜치를 만들지 말고, **같은 브랜치**에서 고친 뒤 커밋하고 push합니다. 같은 PR에 자동으로 반영됩니다. 고쳤으면 디스코드에 다시 알립니다.

```bash
git add 내폴더
git commit -m "docs: 리뷰 반영"
git push
```

**"머지해도 돼요"라는 리뷰를 받으면 본인이 머지합니다.**
1. 내 PR 페이지에 윤재이의 리뷰(**Approved** 표시 또는 "머지해도 돼요" 댓글)가 있는지, 아래쪽에 자동 검사 초록 체크 3개가 있는지 확인합니다.
2. **Squash and merge** 버튼을 누릅니다. 버튼 이름이 다르면 옆의 ▼를 눌러 **Squash and merge**를 고릅니다.
3. **Confirm squash and merge**를 누릅니다. 보라색 **Merged** 표시가 뜨면 성공입니다.
4. 작업지시서 이슈에서 내 체크박스를 체크합니다.

> 머지 버튼이 회색이면 자동 검사가 아직 끝나지 않았거나 실패한 것입니다. 기다리거나 [8단계](#8-문제-해결)를 봅니다. 머지 버튼은 리뷰 전에도 켜져 있으니, **리뷰를 받기 전에는 누르지 않습니다.**

**리뷰하는 방법** (윤재이)
1. PR 페이지에서 **Files changed** 탭을 눌러 바뀐 파일을 확인합니다.
2. 오른쪽 위 **Review changes**(또는 **Submit review**)를 누릅니다.
3. 머지해도 되면 **Approve**, 고칠 것이 있으면 **Request changes**를 고르고, 한 줄 의견을 적은 뒤 **Submit review**를 누릅니다.
4. 디스코드의 PR 알림 글에 "머지해도 돼요" 또는 "수정 요청 남겼어요"라고 답합니다.

**윤재이 본인의 PR**: GitHub에서는 본인 PR에 Approve를 누를 수 없습니다. **Files changed**에서 직접 확인한 뒤, PR에 "확인했습니다. 머지합니다." 같은 댓글을 남기고 머지합니다.

## 7. 머지 후 정리하기

GitHub(오리진)의 내 브랜치는 머지될 때 **자동으로 지워집니다.** 내 컴퓨터(로컬)만 정리합니다.

```bash
git switch develop
git pull origin develop
git branch -D jiyeonlove04-wq/week06-pose
git fetch --prune
```

| 명령 | 하는 일 |
|---|---|
| `git switch develop` | 원본 브랜치로 돌아가기 |
| `git pull origin develop` | 내 작업이 합쳐진 최신 develop 받기 |
| `git branch -D 내아이디/주제` | 로컬의 작업 브랜치 지우기 |
| `git fetch --prune` | GitHub에서 지워진 브랜치 기록을 내 컴퓨터에서도 지우기 |

> `-d`(소문자) 대신 `-D`(대문자)를 쓰는 이유: 우리 팀은 PR을 **squash 머지**(여러 커밋을 하나로 합쳐서 머지)합니다. 그래서 Git이 내 브랜치가 합쳐졌는지 알아보지 못해 `-d`로는 "not fully merged" 오류가 납니다. **머지된 것을 GitHub에서 확인한 뒤에만** `-D`를 씁니다.

**정상 상태 확인**

```bash
git status
git branch
```

- `git status` 첫 줄: `On branch develop`, 둘째 줄: `Your branch is up to date with 'origin/develop'.`
- `git branch` 결과: `* develop`만 있으면 됩니다.

**머지된 브랜치는 다시 쓰지 않습니다.** 다음 작업은 [4단계](#4-작업-전-최신-develop인지-확인하기)부터 다시 시작합니다.

## 8. 문제 해결

### A. develop(또는 다른 사람 브랜치)에서 커밋해 버렸어요

더 진행하지 말고 디스코드에 알립니다. 윤재이가 함께 정리합니다. **커밋 전이라면** 바로 `git switch -c 내아이디/주제`를 입력하면 됩니다. 고친 내용이 그대로 새 브랜치로 따라옵니다.

### B. 자동 검사에 빨간 X가 떴어요

| 실패한 검사 | 원인 | 해결 |
|---|---|---|
| `pr-rules` › 브랜치 이름 검사 | 브랜치 이름에 한글이 있거나 `아이디/주제` 형식이 아님, 또는 **브랜치 앞부분이 내 아이디가 아님**(다른 사람 브랜치에서 작업함) | 디스코드에 알립니다. 최신 develop에서 `내아이디/주제` 브랜치를 새로 만들어 다시 올려야 합니다. |
| `pr-rules` › PR 제목 검사 | PR 제목이 `종류: 설명` 형식이 아님 | PR 화면에서 제목 옆 **Edit**을 눌러 고치면 다시 검사합니다. |
| `pr-rules` › 합칠 대상 브랜치 검사 | `main`으로 PR을 보냄 | PR 화면에서 제목 옆 **Edit** → base를 `develop`으로 바꿉니다. |
| `import-rules` | 코드가 허용되지 않은 방향으로 다른 폴더를 import함 | 검사 로그의 파일 이름·줄 번호를 보고 import를 고칩니다. 설계상 맞는 import라고 생각되면 디스코드에 알립니다. |
| `import-rules-approval` | `tests/` 아래 파일이나 import 검사 워크플로를 바꿨는데, 윤재이의 **Approve**가 없거나 승인 뒤에 새로 push함 | 윤재이에게 리뷰를 요청합니다. 이 검사는 댓글이 아니라 마지막 커밋에 대한 **Approve**를 받아야 통과합니다. 승인을 받으면 PR의 **Checks** 탭에서 이 검사의 **Re-run**을 누릅니다. 승인만으로는 다시 검사하지 않습니다. 승인 뒤 **Update branch**를 눌러도 새 커밋이 생기므로 다시 승인을 받아야 합니다. |

### C. `git pull`에서 "Your local changes would be overwritten"이 나와요

커밋하지 않은 수정이 있어서 그렇습니다. 무엇인지 모르겠으면 디스코드에 화면을 올려 주세요. **아무 명령이나 시도하지 않습니다.**

### D. push에서 "rejected"나 "Permission denied"가 나와요

- `gh auth status`로 로그인되어 있는지 확인합니다. 안 되어 있으면 [3-5](#3-5-gh-로그인)를 다시 합니다.
- `develop`으로 push하려 했다면 막힌 게 정상입니다. 5단계부터 내 브랜치를 만들어 다시 합니다.

### E. `gh: command not found`가 나와요

gh가 설치되지 않았거나, 설치 후 Git Bash를 다시 열지 않은 것입니다. Git Bash를 닫았다가 다시 열고, 그래도 안 되면 [3-4](#3-4-ghgithub-cli-설치)를 다시 합니다.

### F. "CONFLICT"(충돌)라는 말이 나와요

같은 파일의 같은 부분을 두 사람이 고쳐서 생깁니다. 혼자 해결하지 말고 디스코드에 알려 주세요.
