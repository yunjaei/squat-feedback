<!--
PR 제목은 `<종류>: <설명>` 형식 (종류: feat, fix, docs, refactor, test, chore, style, perf, build, ci, remove).
자동 검사 5개: validate-pr-title(제목 형식), check-branch-name(브랜치가 `내아이디/주제`이고 앞부분이 PR 올린 사람 아이디), pr-base-check(main으로는 develop만), import-rules(import 방향), import-rules-approval(tests/나 import 검사 워크플로를 바꾸면 윤재이 승인).
제목은 squash 머지 후 develop의 커밋 메시지가 되므로 무엇을 했는지 알 수 있게 쓴다.
-->

## 요약

<!-- 무엇을, 왜 변경했는지 1–3줄. -->

## 변경 유형

- [ ] feat (신규 기능)
- [ ] fix (버그 수정)
- [ ] refactor (동작 변경 없는 리팩터)
- [ ] docs (문서만 변경)
- [ ] chore (빌드/CI/설정 변경)
- [ ] remove (파일·기능 제거)

## 변경 내용

<!-- 리뷰어가 훑어볼 수 있게 주요 변경점을 불릿으로. -->

## 검증

<!-- 어떻게 확인했는지: 실행한 명령·테스트와 그 결과. -->

## 체크리스트

- [ ] 바꾼 코드는 내 PC에서 직접 실행해 확인함 (`samples/` 예시 데이터나 시험 영상으로. `python -m unittest discover -s tests`도 통과)
- [ ] 관련 문서 갱신 (해당 시)
- [ ] 다른 사람 모듈이나 공통 문서(`docs/05-data-contract.md`)를 바꿨다면 아래에 무엇을 왜 바꿨는지 적고 담당자에게 알림

## 관련 이슈

<!-- 이번 주 작업지시서 번호를 Refs로 적는다. 예: Refs #85
     Closes를 쓰면 머지할 때 작업지시서가 통째로 닫히니 쓰지 않는다. -->

