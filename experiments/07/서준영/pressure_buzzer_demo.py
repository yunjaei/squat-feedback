"""SnowForce3 압력값을 받아 발 들림 알림을 보내는 7주차 시험 코드."""

from __future__ import annotations

import importlib.util
import statistics
import time
from pathlib import Path

import serial


# 시험용 설정: 아두이노 포트는 Tinn의 COM5와 다를 수 있습니다.
ARDUINO_PORT = "COM4"
BAUD_RATE = 9600
SNOWFORCE_IP = "127.0.0.1"
SNOWFORCE_PORT = 3800

# 임시값: 시작 때 누르고 있는 기준값의 50% 이하이면 들림 알림을 보냅니다.
BASELINE_SECONDS = 2.0
LIFT_RATIO = 0.50
REARM_RATIO = 0.80


def load_klib_class():
    """키트로닉스 예제 파일에서 KLib 클래스를 불러옵니다."""
    candidates = [
        Path(__file__).with_name("klib2-python.py"),
        Path.home() / "Documents" / "codex_folder" / "klib2-python.py",
    ]
    library_path = next((path for path in candidates if path.is_file()), None)
    if library_path is None:
        raise FileNotFoundError(
            "klib2-python.py를 이 파일과 같은 폴더 또는 "
            "문서/codex_folder에 두세요."
        )

    spec = importlib.util.spec_from_file_location("klib2_python", library_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"KLib 예제를 불러올 수 없습니다: {library_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.KLib


def get_pressure_sum(klib) -> int:
    """현재 센서 행렬의 ADC 원시값 합계를 반환합니다."""
    if klib.dataType != "Raw":
        raise RuntimeError(
            f"Raw ADC 데이터가 아닙니다: {klib.dataType}. "
            "SnowForce3 API 설정을 확인하세요."
        )
    if not klib.dataMatrix:
        raise RuntimeError("센서 데이터 행렬이 비어 있습니다.")
    return sum(int(value) for value in klib.dataMatrix)


def main() -> None:
    klib_class = load_klib_class()
    klib = klib_class(SNOWFORCE_IP, SNOWFORCE_PORT)
    arduino = None

    try:
        arduino = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=1)
        # UNO R3는 직렬 포트를 열면 재시작될 수 있습니다.
        time.sleep(2)
        arduino.reset_input_buffer()

        print("SnowForce3 API에 연결합니다. Send Data TCP를 켜고 연결하세요.")
        klib.start()
        if not klib.check_tcp_connection():
            raise ConnectionError("SnowForce3 TCP 연결에 실패했습니다.")

        print(
            f"센서를 누른 채 {BASELINE_SECONDS:.0f}초 동안 유지하세요. "
            "기준값을 측정합니다."
        )
        readings = []
        calibration_started = time.monotonic()
        while time.monotonic() - calibration_started < BASELINE_SECONDS:
            klib.read()
            readings.append(get_pressure_sum(klib))

        baseline = statistics.mean(readings)
        if baseline <= 0:
            raise RuntimeError(
                "기준 압력이 0입니다. 센서를 누르고 있는지 확인하고 다시 실행하세요."
            )

        lift_threshold = baseline * LIFT_RATIO
        rearm_threshold = baseline * REARM_RATIO
        print(f"기준 합계: {baseline:.1f} (임시 들림 기준: {lift_threshold:.1f})")
        print("센서를 눌렀다가 떼어 보세요. 종료하려면 Ctrl+C를 누르세요.")

        alert_sent = False
        while True:
            klib.read()
            pressure_sum = get_pressure_sum(klib)
            print(
                f"\r현재 합계: {pressure_sum:4d} / "
                f"기준 합계: {baseline:6.1f}",
                end="",
                flush=True,
            )

            if not alert_sent and pressure_sum <= lift_threshold:
                arduino.write(b"H\n")
                arduino.flush()
                alert_sent = True
                print("\n압력이 기준보다 낮아져 Arduino에 H를 보냈습니다.")
            elif alert_sent and pressure_sum >= rearm_threshold:
                alert_sent = False
                print("\n압력이 회복되어 다음 알림을 받을 준비가 됐습니다.")

    except KeyboardInterrupt:
        print("\n사용자가 시험을 종료했습니다.")
    except Exception as error:
        print(f"\n시험 중 오류: {error}")
        print(
            "KLib 예제 자체에서 멈추거나 오류가 나면 증상과 화면을 기록하세요. "
            "이번 시험에서는 예제 수정이 필수는 아닙니다."
        )
    finally:
        if klib.check_tcp_connection():
            klib.stop()
        if arduino is not None and arduino.is_open:
            arduino.close()
        print("연결을 닫았습니다.")


if __name__ == "__main__":
    main()
