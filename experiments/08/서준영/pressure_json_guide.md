# 압력 JSON 기록 및 재판정 안내

## 실시간 기록과 센서 판정

1. SnowForce3에서 센서와 포트를 선택합니다.
2. **Connect를 누르기 전에** `Send Data TCP` 체크박스를 켭니다.
3. `Connect`를 눌러 연결합니다.
4. 부저도 시험할 때는 Arduino UNO R3에 `arduino/heel_buzzer/heel_buzzer.ino`를 올리고 시리얼 모니터를 닫습니다. 부저 없이 기록하려면 실행 중 포트 선택에서 Enter를 누릅니다.
5. 아래 저장소 루트에서 `python experiments/08/서준영/run_pressure_json.py record`를 실행합니다.
6. 센서를 계속 누른 채 기준 압력을 2초 측정합니다. 이후 센서를 눌렀다 떼며 감지와 부저 동작을 확인합니다.
7. Ctrl+C로 수집을 끝냅니다. 받은 행렬이 `experiments/08/서준영/pressure_capture.json`에 데이터 약속서 6절 형식으로 저장됩니다. JSON의 첫 프레임은 `time_ms: 0`이고, 이후 시각은 Python이 프레임을 받은 뒤 흐른 정수 ms입니다.

저장소 루트는 `README.md`, `src/`, `experiments/`가 있는 최상위 폴더입니다. 아래 명령은 그 폴더에서 실행합니다.

## 저장 파일로 오프라인 재판정

위 저장소 루트에서 다음 명령을 실행합니다.

```powershell
python experiments/08/서준영/run_pressure_json.py replay experiments/08/서준영/pressure_capture.json
```

첫 2초의 행렬 합계로 기준값을 다시 측정하고, 이후 각 프레임을 `HeelLiftDetector.update()`에 넣어 판정 횟수와 시각을 출력합니다. SnowForce3, 센서, 아두이노 연결은 필요하지 않습니다.

## 판정 임시값과 검증 상태

- 기준 측정 2초, 들림 50%, 회복 80%, 전체 행렬 합계는 7주차 임시값입니다. 뒤꿈치 측정점과 기준은 Q03에서 정합니다.
- 이 안내와 스크립트는 실행 절차입니다. 실제 센서 JSON을 만들고 오프라인 재판정을 확인한 뒤, 결과와 실행 환경을 `실행 메모.md`에 기록해야 합니다.
