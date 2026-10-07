# 핵심 분석 계층 — 담당: 노지연·오윤식 (하위 폴더별 담당)

운동의 의미와 규칙을 순수 계산으로 다룬다. 하위 폴더: `models`(공통 자료형), `repetition`(반복 인식), `assessment`(자세 분석).

- **입력**: 하위 폴더 문서 참고
- **출력**: 하위 폴더 문서 참고
- **하면 안 되는 것**:
  - MediaPipe(`mediapipe`), OpenCV(`cv2`), 카메라, 파일 읽기·쓰기, 직렬 통신(`serial`), 화면 라이브러리를 **import하지 않는다.** 이런 일은 `src/adapters`가 한다(아키텍처 2절).
  - `src/application`, `src/adapters`, `src/presentation`의 코드를 가져다 쓰지 않는다.
- **시험 방법**: 카메라나 화면 없이 `samples/`의 예시 데이터만으로 실행해 결과를 확인한다.

공통 규칙은 저장소 맨 위의 `AGENTS.md`를 따른다. Codex는 **이 폴더에서 실행해야** 이 파일을 읽는다.
