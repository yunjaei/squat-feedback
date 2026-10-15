# PySide6 업로드 영상 분석 시안

## 범위

- 기존 Streamlit 시연 파일, 팀 모듈, `docs/05-data-contract.md`를 사용하거나 수정하지 않는 독립 시안이다.
- 실제 프로그램은 D01에 따라 웹캠으로 직접 촬영한다. 이 업로드 영상 화면은 기능을 설명하기 위한 발표 시연용이다.
- 업로드한 영상을 MediaPipe Tasks Pose Landmarker로 분석하고, 영상 위에 관절 연결선과 임시 경고 문구를 그린다.
- 분석 중에는 완료 횟수와 처리 진행만 표시한다. 분석이 끝난 뒤 반복별 결과, 근거 구간, 판단 보류 이유를 표에 표시한다.
- 분석 영상은 Qt Multimedia 플레이어에서 재생·일시정지하고 탐색 막대로 이동할 수 있다.
- UI의 분석 시작·종료는 업로드 영상 분석을 시작하거나 중단하는 조작이다. 실제 카메라 촬영 기능은 포함하지 않는다.

## 별도 가상환경 준비 (CMD)

저장소 루트에서 실행한다. 기존 팀 환경과 `venv-lo`는 사용하지 않는다.

```cmd
py -3.12 -m venv venv-pyside
venv-pyside\Scripts\python.exe --version
venv-pyside\Scripts\python.exe -m pip install mediapipe==1.0.1 PySide6==6.12.0
```

설치 중 디스크 공간 오류가 나면 설치를 반복하지 말고 먼저 공간을 확보한다. `venv-pyside/`는 개인 가상환경이므로 PR에 포함하지 않는다.

## 모델 파일

앱은 다음 사용자 로컬 경로의 Pose Landmarker 모델을 사용한다.

```text
%LOCALAPPDATA%\squat-feedback\models\pose_landmarker_lite.task
```

이미 파일을 내려받았다면 다시 받을 필요가 없다. 파일이 없다면 CMD에서 저장소 루트에서 실행한다.

```cmd
if not exist "%LOCALAPPDATA%\squat-feedback\models" mkdir "%LOCALAPPDATA%\squat-feedback\models"
curl.exe -L "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task" -o "%LOCALAPPDATA%\squat-feedback\models\pose_landmarker_lite.task"
dir "%LOCALAPPDATA%\squat-feedback\models\pose_landmarker_lite.task"
```

## 노트북 카메라 미리보기 확인

이 코드는 빈 창 대신 노트북 카메라 실시간 미리보기 기능을 확인한다. 별도 가상환경에 PySide6이 설치되어 있고, Windows에서 카메라 사용 권한을 허용한 상태에서 실행한다.

```cmd
venv-pyside\Scripts\python.exe experiments/07/장필규/pyside6_blank_window.py
```

창에서 **카메라 화면 시작**을 누른 뒤 노트북 카메라 영상이 실시간으로 표시되는 것을 확인했다. 캡처는 `01_웹캠 실시간 미리보기.png`다. 이 확인은 카메라 화면 표시 기능만 보는 것이며 측면 촬영이나 자세 분석 검증이 아니다.

`01_빈 창 캡처.png`는 카메라 미리보기를 추가하기 전의 빈 창 캡처다. 카메라 표시 확인 결과는 `01_웹캠 실시간 미리보기.png`를 본다.

## 분석 시안 실행

```cmd
venv-pyside\Scripts\python.exe experiments/07/장필규/pyside6_pose_demo.py
```

영상 선택 후 **분석 시작**을 누른다. **분석 종료**는 수동 중단이다. 시안은 영상 기준 최대 60초 또는 반복 5회에서 처리를 멈춘다. 분석 중 화면에는 반복 횟수와 진행 상태만 표시한다. 완료 뒤 생성 영상과 결과표를 확인한다.

## 임시 기준 및 미확인 사항

- `depth`와 `trunk_lean`의 각도 임계값 및 발끝 초과 추정은 시연용 임시값이며, 실제 평가 기준이 아니다. Q06에서 기준을 정하기 전에는 결과를 확정 판정으로 사용하지 않는다.
- 관절 가시성이 낮거나 동작 중 사람이 감지되지 않으면 일부 결과를 판단 보류한다. 가림·카메라 각도별 정확도는 아직 확인하지 않았다.
- 처리한 프레임 중 한쪽 어깨·엉덩이·무릎·발목·발끝이 모두 보인 비율이 60% 미만이거나, 반복을 찾지 못하거나, 핵심 항목(깊이·상체 기울기)의 판단 보류 비율이 50% 이상이면 결과 아래에 D11 재촬영 안내를 표시한다. 60%와 50%는 시연용 임시 기준이다. 항상 판단 보류인 미구현 항목(엉덩이·어깨 상승 관계, 뒤꿈치 들림)은 이 비율에 포함하지 않는다. 이 기준은 정보 부족을 추정하는 보조 신호일 뿐, 관절이 잘못 추정됐지만 신뢰도가 높게 나온 경우나 실제 반복 횟수와 검출 횟수의 차이를 모두 알아내지는 못한다.
- 반복 감지, 실제 영상의 MediaPipe 인식, Qt 플레이어 재생·탐색은 실행 확인이 필요하다.
- 노트북 카메라의 실시간 화면이 PySide6 창에 표시되는 것을 확인했다. 측면 촬영과 자세 분석 정확도는 확인하지 않았다.
- 실제 프로그램의 웹캠 촬영 시작·종료 조작과 D06의 전체 규칙은 구현하지 않았다. 이 시안의 분석 시작·수동 중단은 발표용 업로드 영상에만 적용한다.
- 시연 영상과 캡처는 직접 촬영해 팀 지침의 공유 위치에 저장한다. 영상 파일과 가상환경은 PR에 넣지 않는다.
