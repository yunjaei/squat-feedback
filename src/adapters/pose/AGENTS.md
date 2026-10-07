# 자세 인식 (MediaPipe) — 담당: 노지연

MediaPipe로 장면에서 관절 위치를 찾아 신체 위치 데이터로 바꾼다.

- **입력**: 장면 (`src/adapters/video`)
- **출력**: 신체 위치 (`docs/05-data-contract.md` 1절)
- **하면 안 되는 것**:
  - **MediaPipe 1.0.1의 Tasks 방식(`PoseLandmarker`)만 쓴다. `mp.solutions`는 없다.**
  - 반복 판단이나 자세 평가를 하지 않는다.
- **시험 방법**: 시험 영상으로 실행해 6주차 좌표 파일과 같은 형식의 CSV가 나오는지 확인한다.

공통 규칙은 저장소 맨 위의 `AGENTS.md`를 따른다. Codex는 **이 폴더에서 실행해야** 이 파일을 읽는다.
