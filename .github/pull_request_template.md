<!--
PR 제목은 Conventional Commits 형식: `<type>: <설명>` (type 6종 — feat·fix·refactor·docs·chore·remove).
브랜치명·base 방향은 CI(pr-title / branch-name / pr-base)가 자동 검증한다.
제목은 squash 머지 후 대상 브랜치의 커밋 메시지가 되므로 신중히 작성할 것.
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

## <!-- 리뷰어가 훑어볼 수 있게 주요 변경점을 불릿으로. -->

## 검증

<!-- 어떻게 확인했는지: 실행한 명령·테스트와 그 결과. -->

## 체크리스트

- [ ] 프로젝트 검증 명령(빌드·린트·테스트) 로컬 통과
- [ ] 관련 문서 갱신 (해당 시)
- [ ] Breaking change 없음 (있다면 영향·마이그레이션을 아래에 기술)

## 관련 이슈

<!-- 예: Closes #123, Refs #456 -->

<!-- release/*·hotfix/*는 브랜치 prefix이지 제목 type이 아니다 — release PR 제목은 `chore(release):`, hotfix는 `fix:`. base=main + semver 태그는 사람 실행. 상세: docs/branching.md -->
