"""SnowForce3 압력 수신과 임시 뒤꿈치 들림 기준을 확인하는 실행 스크립트."""

from __future__ import annotations

import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from src.adapters.pressure.snowforce_tcp import SnowForceTcpReceiver
from src.domain.pressure.heel_lift import HeelLiftDetector


SNOWFORCE_HOST = "127.0.0.1"
SNOWFORCE_PORT = 3800
BASELINE_SECONDS = 2.0

# 임시값: 7주차 시연과 동일하게 전체 Raw ADC 합계와 50%/80% 비율을 씁니다.
# 센서 전체 합계 또는 뒤꿈치 측정점만 사용할지는 Q03에서 정합니다.


def pressure_score(matrix: tuple[tuple[int, ...], ...]) -> int:
    """현재 시험용 점수로 전체 Raw ADC 행렬의 합계를 계산합니다."""
    return sum(value for row in matrix for value in row)


def main() -> None:
    detector = HeelLiftDetector(lift_ratio=0.50, recovery_ratio=0.80)
    baseline_samples: list[int] = []

    print(
        "SnowForce3에서 Send Data TCP를 켜고 센서를 연결하세요. "
        "기준 측정 중에는 센서를 계속 누르세요."
    )
    with SnowForceTcpReceiver(SNOWFORCE_HOST, SNOWFORCE_PORT) as receiver:
        rows, columns = receiver.shape
        print(f"센서 행렬 크기: {rows}행 x {columns}열")
        baseline_started = time.monotonic()
        while time.monotonic() - baseline_started < BASELINE_SECONDS:
            baseline_samples.append(pressure_score(receiver.read_matrix()))

        baseline = detector.calibrate(baseline_samples)
        print(f"기준 압력 평균: {baseline:.1f} (임시값)")
        print("센서를 눌렀다 떼어 보세요. 끝내려면 Ctrl+C를 누르세요.")

        while True:
            current = pressure_score(receiver.read_matrix())
            if detector.update(current):
                print(f"압력 {current}: 임시 들림 기준 감지")
            else:
                print(f"현재 압력 합계: {current}", end="\r", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n사용자가 시험을 종료했습니다.")
    except (ConnectionError, OSError, RuntimeError, ValueError) as error:
        print(f"시험 중 오류: {error}")
