# PySide6 설치 및 빈 창 확인 · 장필규

## 환경

- 운영체제: Windows
- Python: 3.12.10
- MediaPipe: 1.0.1
- PySide6: 6.12.0

## 확인 결과

- 팀 기본 Python 환경에 `PySide6==6.12.0`을 설치했다.
- `python -m pip check` 결과: `No broken requirements found.`
- PySide6와 MediaPipe를 같은 Python에서 import했고 각각 `6.12.0`, `1.0.1`을 출력했다.
- `experiments/07/장필규/pyside6_blank_window.py`를 실행해 빈 창이 화면에 뜬 것을 눈으로 확인했고 정상 작동했다. 확인 후 창을 닫았다.
- 화면 캡처는 이 실행 환경에서 확인할 수 없어 첨부하지 않았다.

이번 확인은 설치·import·빈 창 실행 범위다. 결과 화면과 근거 영상의 재생은 별도 실행으로 확인한다.
