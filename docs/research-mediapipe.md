# MediaPipe 조사 결과 — 졸음운전 경고 시스템

| 과목 | 담당교수 | 작성일 |
|---|---|---|
| 융합프로젝트 | 김남우 | 2026-09-21 |

> MediaPipe **공식 문서와 라이브러리 소스에서 확인된 사실만** 기록한다.
> 기준 버전: **mediapipe 1.0.1**

---

## 1. 패키지와 실행 환경

| 항목 | 확인 결과 |
|---|---|
| 설치 명령 | `pip install mediapipe` |
| 최신 버전 | 1.0.1 |
| 지원 Python | **3.9 / 3.10 / 3.11 / 3.12** (PyPI 분류자 기준) |
| `requires_python` | **미지정** — pip이 3.13 이상 설치를 막지 않는다 |

**제공되는 설치 파일 (1.0.1)**

| 플랫폼 | 제공 여부 |
|---|---|
| Windows x86-64 (`win_amd64`) | ⭕ |
| Windows ARM64 (`win_arm64`) | ⭕ |
| Linux x86-64 / ARM64 | ⭕ |
| macOS Apple Silicon (`macosx_11_0_arm64`) | ⭕ |
| **macOS Intel (x86-64)** | ❌ **없음** |

설치 파일은 `py3-none-<플랫폼>` 형식이다. 즉 Python 버전별로 파일이 나뉘어 있지 않다.

---

## 2. 사용할 API

**레거시 Solutions API는 지원이 종료되었다.**

| 구분 | 내용 |
|---|---|
| 지원 종료일 | **2023년 3월 1일** |
| 종료된 것 | `Face Mesh`, `Iris` 등 Legacy Solutions |
| 대체 | **Face landmark detection (Tasks API)** |

→ **대체 코드와 항목 대응표는 9-1에 있다. 랜드마크 인덱스 번호는 그대로 쓸 수 있다.**

**현재 사용해야 하는 클래스**

```
mediapipe.tasks.vision.FaceLandmarker
mediapipe.tasks.vision.FaceLandmarkerOptions
mediapipe.tasks.vision.RunningMode
mediapipe.tasks.BaseOptions
```

**실행 모드와 호출 메서드**

| RunningMode | 메서드 |
|---|---|
| `IMAGE` (기본값) | `detect(mp_image)` |
| `VIDEO` | `detect_for_video(mp_image, timestamp_ms)` |
| `LIVE_STREAM` | `detect_async(mp_image, timestamp_ms)` + `result_callback` |

**모델 파일은 패키지에 포함되지 않는다.** 별도로 받아야 한다. (확보 방법은 9-2)

| 항목 | 내용 |
|---|---|
| 파일명 | `face_landmarker.task` |
| 주소 | `https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task` |
| 지정 방법 | `BaseOptions(model_asset_path=...)` |

**번들에 포함된 세 모델**

| 모델 | 입력 크기 | 역할 |
|---|---|---|
| FaceDetector | 192 × 192 | 얼굴 위치 검출 |
| FaceMesh-V2 | 256 × 256 | 478개 랜드마크 산출 |
| Blendshape | 1 × 146 × 2 | 52종 표정 계수 |

---

## 3. 랜드마크

| 항목 | 확인 결과 |
|---|---|
| 개수 | **478개** (메시 468 + 홍채 10) |
| 차원 | 3차원 (x, y, z) |
| 홍채 포함 여부 | **기본 포함** — 별도 옵션 불필요 |
| 공식 인덱스 번호표 | **제공되지 않음.** 다이어그램 이미지만 제공된다 → 9-3에서 소스로 확보 |

---

## 4. 눈꺼풀 좌표

인덱스 번호는 라이브러리 소스 `mediapipe/python/solutions/face_mesh_connections.py`의
`FACEMESH_LEFT_EYE` · `FACEMESH_RIGHT_EYE` 연결 정의에서 확인된다.

각 눈은 **두 개의 호(arc)가 양쪽 끝점에서 만나는 고리** 구조다.
양쪽 호가 공유하는 두 점이 눈의 좌우 끝이고, 나머지 두 호가 각각 윗눈꺼풀과 아랫눈꺼풀이다.

### 오른쪽 눈 (`FACEMESH_RIGHT_EYE`)

| 구분 | 인덱스 |
|---|---|
| **좌우 끝점** | `33`, `133` |
| 호 A | `246`, `161`, `160`, `159`, `158`, `157`, `173` |
| 호 B | `7`, `163`, `144`, `145`, `153`, `154`, `155` |

### 왼쪽 눈 (`FACEMESH_LEFT_EYE`)

| 구분 | 인덱스 |
|---|---|
| **좌우 끝점** | `263`, `362` |
| 호 A | `466`, `388`, `387`, `386`, `385`, `384`, `398` |
| 호 B | `249`, `390`, `373`, `374`, `380`, `381`, `382` |

> **소스에는 어느 호가 윗눈꺼풀인지 표기되어 있지 않다.**
> 화면에 점을 그려 직접 확인해야 한다.

**EAR 계산에 필요한 점은 모두 존재한다.** 좌우 끝점 2개(가로)와
윗·아랫눈꺼풀에서 각각 고른 점(세로)으로 계산할 수 있다.

---

## 5. 좌표계

| 항목 | 확인 결과 |
|---|---|
| 좌표 형식 | **정규화 좌표 (0 ~ 1)** |
| 타입 | `NormalizedLandmark` |
| 픽셀 값 | 제공되지 않음 → **변환식은 9-4에 있다** |

**영상 비율이 1:1이 아니면 x축과 y축의 실제 배율이 다르다.**
EAR은 `세로 ÷ 가로`이므로, 정규화 좌표를 그대로 나누면 비율이 왜곡된다.

---

## 6. 설정 옵션 (`FaceLandmarkerOptions`)

| 옵션 | 값 | 기본값 |
|---|---|---|
| `running_mode` | IMAGE / VIDEO / LIVE_STREAM | IMAGE |
| `num_faces` | 1 이상의 정수 | **1** |
| `min_face_detection_confidence` | 0.0 ~ 1.0 | 0.5 |
| `min_face_presence_confidence` | 0.0 ~ 1.0 | 0.5 |
| `min_tracking_confidence` | 0.0 ~ 1.0 | 0.5 |
| `output_face_blendshapes` | Boolean | False |
| `output_facial_transformation_matrixes` | Boolean | False |
| `result_callback` | ResultListener | — |

눈 주변 정밀도를 따로 높이는 옵션은 없다. 홍채 10점이 기본으로 포함되어 있다.

---

## 7. 결과 객체와 예외 상황

**`FaceLandmarkerResult`의 필드**

```python
face_landmarks: List[List[NormalizedLandmark]]
face_blendshapes: List[List[Category]]
facial_transformation_matrixes: List[np.ndarray]
```

| 상황 | 반환값 |
|---|---|
| **얼굴 미검출** | 세 필드 모두 **빈 리스트** |
| 얼굴 검출 | `face_landmarks[0]`이 첫 번째 얼굴의 478개 점 |
| 여러 얼굴 | `num_faces` 기본값이 **1**이므로 한 명만 반환된다 |

바깥 리스트가 얼굴 단위, 안쪽 리스트가 랜드마크 단위다.

---

## 8. 설계에 반영할 사항

**아래 항목은 모두 해결 방법이 확인되었다. 구체적인 방법은 9절에 있다.**

| # | 반영 내용 | 근거 |
|---|---|---|
| 1 | **팀 전체 Python을 3.9 ~ 3.12로 통일한다** | 분류자가 3.12까지이며 `requires_python`이 없어 pip이 막지 않는다 |
| 2 | **인텔 맥 사용자는 참여 방식을 따로 정한다** | 1.0.1에 macOS x86-64 설치 파일이 없다 |
| 3 | **Tasks API로 작성한다. 인터넷 예제는 그대로 쓰지 않는다** | 레거시 Solutions는 2023-03-01 지원 종료 |
| 4 | **모델 파일(`face_landmarker.task`) 확보 절차를 정한다** | 패키지에 포함되지 않는다 |
| 5 | **랜드마크를 픽셀 좌표로 변환한 뒤 EAR을 계산한다** | 출력이 정규화 좌표다 |
| 6 | **눈꺼풀 상하를 구분하지 않고, 두 호의 k번째 점끼리 짝지어 계산한다** | EAR은 거리만 쓰므로 상하 구분이 불필요하다 (9-3) |
| 7 | **얼굴 미검출을 "눈 감김"과 분리해 처리한다** | 미검출 시 빈 리스트가 반환되므로, EAR 값이 없는 것을 감김으로 처리하면 오경보가 발생한다 |
| 8 | **웹캠 입력에는 VIDEO 또는 LIVE_STREAM 모드를 쓴다** | 두 모드는 타임스탬프 인자가 필요하다 |

**7번은 기획서에 없던 새 항목이다.** 운전자가 고개를 돌리거나 조명이 나빠 얼굴을 놓쳤을 때
"눈을 감았다"로 처리하면 부저가 잘못 울린다. 판정 로직에 **미검출 상태**를 따로 두어야 한다.

---

## 9. 확인된 문제와 해결 방안

### 9-1. 레거시 API — Tasks API로 대체한다

레거시 `mp.solutions.face_mesh`의 대체 코드는 공식 Python 가이드에 명시되어 있다.

```python
import mediapipe as mp

BaseOptions          = mp.tasks.BaseOptions
FaceLandmarker       = mp.tasks.vision.FaceLandmarker
FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
VisionRunningMode    = mp.tasks.vision.RunningMode

options = FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=model_path),
    running_mode=VisionRunningMode.VIDEO)

with FaceLandmarker.create_from_options(options) as landmarker:
    result = landmarker.detect_for_video(mp_image, frame_timestamp_ms)
```

**웹캠 프레임을 입력으로 만드는 방법**

```python
mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=numpy_image)
```

**대응 관계**

| 레거시 | Tasks API |
|---|---|
| `mp.solutions.face_mesh.FaceMesh(...)` | `FaceLandmarker.create_from_options(options)` |
| `face_mesh.process(image)` | `landmarker.detect_for_video(mp_image, timestamp_ms)` |
| `results.multi_face_landmarks` | `result.face_landmarks` |
| `max_num_faces` | `num_faces` |
| `min_detection_confidence` | `min_face_detection_confidence` |
| `refine_landmarks=True` | 옵션 없음 — 홍채 10점이 기본 포함 |

**랜드마크 인덱스 번호는 그대로 쓸 수 있다.** 모델이 출력하는 점의 순서가 바뀌지 않았다.

### 9-2. 모델 파일 — 받아서 경로를 지정한다

공식 문서에는 다운로드 명령이 제시되어 있지 않다. 주소를 직접 받아 경로로 지정한다.

```bash
curl -o face_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
```

```python
model_path = '/absolute/path/to/face_landmarker.task'
options = FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=model_path), ...)
```

문서는 `model_path`에 **절대 경로**를 지정하도록 안내한다.

### 9-3. 눈꺼풀 상하 구분 — EAR 계산에는 구분이 필요 없다

**EAR은 두 점 사이의 거리만 쓴다.** 어느 쪽이 위인지는 결과에 영향을 주지 않는다.
필요한 것은 상하 구분이 아니라 **세로로 마주 보는 점끼리 짝짓는 것**이다.

짝은 연결 정의에서 도출된다. 두 호는 **같은 끝점에서 출발해 같은 개수(7개)의 점을 지난다.**
따라서 **각 호의 k번째 점끼리** 마주 본다.

**오른쪽 눈** — 끝점 `33` → `133`

| k | 호 A | 호 B |
|---|---|---|
| 1 | 246 | 7 |
| 2 | 161 | 163 |
| **3** | **160** | **144** |
| 4 | 159 | 145 |
| **5** | **158** | **153** |
| 6 | 157 | 154 |
| 7 | 173 | 155 |

**왼쪽 눈** — 끝점 `263` → `362`

| k | 호 A | 호 B |
|---|---|---|
| 1 | 466 | 249 |
| 2 | 388 | 390 |
| **3** | **387** | **373** |
| 4 | 386 | 374 |
| **5** | **385** | **380** |
| 6 | 384 | 381 |
| 7 | 398 | 382 |

**EAR 계산에 쓸 점**

| | 가로 (끝점) | 세로 1 (k=3) | 세로 2 (k=5) |
|---|---|---|---|
| 오른쪽 눈 | 33 – 133 | 160 – 144 | 158 – 153 |
| 왼쪽 눈 | 263 – 362 | 387 – 373 | 385 – 380 |

**시각적으로 확인이 필요한 경우** 두 가지 방법이 있다.

1. **y 좌표 비교** — 두 호의 y 평균을 비교한다. 정규화 좌표가 이미지 세로 길이에 대응하므로 화면상의 위아래가 판별된다.
2. **표준 얼굴 모델 파일 확인** — 저장소에 `canonical_face_model.obj`와
   `canonical_face_model_uv_visualization.png`가 제공된다. 각 점의 위치를 직접 확인할 수 있다.

### 9-4. 정규화 좌표 → 픽셀 변환

라이브러리가 사용하는 변환식이다.

```python
x_px = min(math.floor(normalized_x * image_width),  image_width  - 1)
y_px = min(math.floor(normalized_y * image_height), image_height - 1)
```

**x는 영상 가로 길이, y는 세로 길이에 대응한다.**
EAR은 이 픽셀 좌표로 계산해야 비율이 왜곡되지 않는다.

---

## 출처

- [Face Landmarker — Python 가이드](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker/python)
- [Face Landmarker — 개요 및 모델 번들](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker)
- [MediaPipe Solutions 가이드 (레거시 지원 종료 공지)](https://developers.google.com/edge/mediapipe/solutions/guide)
- [PyPI — mediapipe](https://pypi.org/project/mediapipe/)
- [소스 — `face_mesh_connections.py`](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/python/solutions/face_mesh_connections.py)
- [소스 — `face_landmarker.py`](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/python/vision/face_landmarker.py)
- [소스 — `drawing_utils.py` (픽셀 변환식)](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/python/solutions/drawing_utils.py)
- [소스 — 표준 얼굴 모델 파일](https://github.com/google-ai-edge/mediapipe/tree/master/mediapipe/modules/face_geometry/data)
