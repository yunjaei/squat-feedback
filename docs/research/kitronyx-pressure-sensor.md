# 조사 결과 — 카이트로닉스 압력 센서와 Snowforce3

- 조사일: 2026-10-06
- 범위: 교수님이 제공한 압력 센서(MS9724)와 컨트롤러(Tinn), 측정 프로그램 Snowforce3
- 이 문서에는 **출처에서 확인한 내용과 팀이 직접 시험한 내용만** 적는다. 확인하지 못한 항목과 앞으로 할 검증은 [결정사항 및 검증 내역](../00-gap-analysis.md)의 Q03·V07·L09에서 관리한다.
- 이 조사를 바탕으로 한 결정: [D16](../00-gap-analysis.md) (압력 센서를 뒤꿈치 들림의 정답 측정기와 실시간 들림 알림에 사용), [D29](../00-gap-analysis.md) (CSV 대신 실시간 수신)

## 1. 회사

카이트로닉스(Kitronyx)는 서울 금천구에 있는 압력 분포 센서 회사다. 얇은 필름 센서, 센서 값을 읽는 컨트롤러, PC 프로그램을 함께 판매한다. ([영문 사이트](https://www.kitronyx.com/software), [국문 사이트](https://www.kitronyx.co.kr/))

## 2. 센서 MS9724

출처: [MS9724 제품 페이지](https://www.kitronyx.co.kr/sensor_MS9724). 제공받은 실물 사진의 모델명(MS9724, Tinn)과 대조했다.

| 항목 | 값 |
|---|---|
| 종류 | 얇은 필름 형태의 FSR 센서(누르는 힘에 따라 저항이 바뀜) |
| 센서 크기 | 114 × 160 mm |
| 감지 영역 | **80 × 128 mm** |
| 두께 | 베젤 영역 780μm 이하, 감지 영역 680μm 이하 |
| 측정점 | 160개 (16 × 10) |
| 최소 감지 압력 | 0.4 kgf/cm² |
| 최대 압력 | **공개되어 있지 않음** (표의 칸이 비어 있음) |
| 호환 컨트롤러 | Tinn |
| 보관 | 습도에 민감. 습도 50% 이하 권장 |

참고로, 같은 회사의 발 전용 **깔창(Insole) 센서**는 크기 235·250·265·280 mm, 측정점 118개(16행 × 10열 배치), Tinn 호환이며, 최대 압력은 크기에 따라 4.4~6.94 kgf/cm²로 공개되어 있다. ([Insole 제품 페이지](https://www.kitronyx.co.kr/sensor_INSOLE))

## 3. 측정 프로그램 비교

출처: 각 프로그램의 국문 제품 페이지([Snowforce3](https://www.kitronyx.co.kr/sw_Snowforce3), [ForceLAB2](https://www.kitronyx.co.kr/sw_ForceLAB2), [MonoLAB](https://www.kitronyx.co.kr/sw_MonoLAB)). 모두 Windows용이다.

| 프로그램 | 가격 | 대상 |
|---|---|---|
| **Snowforce3** | 무료 | 매트릭스 센서(측정점이 바둑판처럼 깔린 센서) |
| ForceLAB2 | 유료 | 매트릭스 센서, 기능이 더 많음 |
| MonoLAB | 무료 | 단셀 센서(측정점 1개짜리) 최대 10개 + Tinn |

Snowforce3 제품 페이지의 ForceLAB2 비교표 중 Snowforce3 부분:

| 있음 | 없음 (ForceLAB2에만 있음) |
|---|---|
| 실시간 데이터 기록, 압력 분포 스냅샷, 실시간 2D 시각화, 무게 중심, 데이터 내보내기(API) | 시계열 데이터 차트, 데이터 비교, 접촉 면적, 전체 힘, 최대 힘, 접촉 압력, 3D 시각화, 로그 동영상 저장, 센서 캘리브레이션, 무선 장치 연결 |

유선 장치는 Snowforce3가 최대 2대, ForceLAB2가 최대 8대까지 연결한다.

## 4. Snowforce3 사용법

출처: [Snowforce3 사용자 매뉴얼](https://www.kitronyx.co.kr/manual/?bmode=view&idx=81018110) (Ver. 24.08.01 KOR, PDF 41쪽)

**설치**
- 카이트로닉스 홈페이지에 로그인한 뒤 Store → SnowForce3에서 `SnowForce3Setup.exe`를 무료로 내려받는다.
- 설치 중 FTDI CDM Drivers를 설치해야 한다. 설치하지 않으면 컨트롤러와 연결이 안 될 수 있다. .NET Framework는 자동으로 설치된다.
- 권장 환경은 Windows 10 (64bit)이다. Windows 7에서는 실행되지 않을 수 있다.

**연결**
- 컨트롤러 종류(Tinn은 `Tinn(Snowboard2)`), 센서 종류, Port(COM 번호)를 고른 뒤 Connect를 누른다.

**기록 (Log Start / Log End)**
- Log Start를 누르면 기록이 시작되고, Log End를 누르면 파일 저장이 끝난다. 컨트롤러가 연결된 상태여야 한다.
- 저장 위치: `문서/snowforce3/log/<기록 시작 시각>` 폴더. 폴더 이름은 기록을 시작한 시각이다. 예: `20240822T104415` = 2024년 8월 22일 10시 44분 15초.
- 폴더 안의 파일:
  - `…-1d.csv`: 한 프레임(한 장면)이 한 줄
  - `…-2d.csv`: 한 프레임이 센서 모양 그대로 행과 열로 저장
  - `metadata.txt`: 기록할 때의 설정 정보
- PC가 절전·대기 상태가 되면 통신이 끊겨 기록이 중단된다. 매뉴얼은 화면 끄기와 절전 모드를 "안 함"으로 설정하라고 안내한다.

**스냅샷**
- Snapshot 버튼을 누르면 그 순간 한 프레임을 `문서/snowforce3/snapshot/<시각>` 폴더에 이미지(JPG)와 CSV로 저장한다.

**화면에 실시간으로 나오는 값**
- ADC 값은 센서의 전기 신호를 0~255 단계의 숫자로 바꾼 값이다.
- ADC SUM(합계), MAX(최대), AVG(평균), MIN(최소), Logging Time(기록 시작 후 시간), Framerate(초당 장면 수), Active Node(값이 1 이상인 측정점 수)

**그 밖의 기능**
- Threshold: 설정값 이하의 값을 0으로 바꾸는 **잡음 제거** 기능이다. 예: 3으로 설정하면 0~3이 0이 된다. 들림 같은 판정 기능은 아니다.
- COF: 센서 전체에서 압력이 모인 위치(압력 중심)를 표시한다.
- API: TCP/IP로 다른 프로그램에 데이터를 보낸다. Connect 전에 "Send Data TCP"를 체크해야 한다. Python 예제는 [klib2-python](https://github.com/kitronyx/klib2-python)이다(Python 3.9 기준, 최대 30fps).

## 5. 카이트로닉스 샘플 기록 파일

출처: [kitronyx/kilb2-samplecode](https://github.com/kitronyx/kilb2-samplecode)의 `converted_log_data` 폴더

- 파일 이름에 기록 시작 시각이 붙는다. 예: `20240311T142511_AdcData-1d.csv`
- 첫 줄의 첫 열이 `Measurement Time (sec)`(기록 시작 후 경과 시간, 초)이고, 이어서 `R0C0`, `R0C1`, … 처럼 측정점별 값이 나온다.
- 이 샘플이 Snowforce3로 만든 파일인지는 표시되어 있지 않다.

## 6. 팀이 직접 시험한 것

| 날짜 | 시험 | 결과 |
|---|---|---|
| 2026-10-06 | 센서를 손으로 세게 누르고 발로 누름 | 누른 위치가 Snowforce3 화면에 감지되었다. |
