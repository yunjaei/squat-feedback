"""부저 알림 중 추가 H를 보내 ACK와 중복 알림 동작을 확인합니다."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from serial.tools import list_ports

from src.adapters.device.heel_buzzer import HeelBuzzer


def main() -> None:
    ports = list(list_ports.comports())
    if not ports:
        print("시리얼 포트를 찾지 못했습니다.")
        return

    print("연결된 시리얼 포트:")
    for index, port in enumerate(ports, start=1):
        print(f"  {index}. {port.device} - {port.description}")

    selection = input("UNO R3 포트 번호: ").strip()
    if not selection.isdigit() or not 1 <= int(selection) <= len(ports):
        print("목록에 있는 번호를 입력하세요.")
        return

    buzzer = HeelBuzzer(ports[int(selection) - 1].device)
    if not buzzer.connect():
        print("UNO R3 연결 또는 ID 확인에 실패했습니다.")
        buzzer.close()
        return

    print("첫 번째 H를 보냅니다. ACK 직후 두 번째 H를 연속으로 보냅니다.")
    try:
        first_ack = buzzer.send_heel_lift()
        print(f"첫 번째 ACK: {'확인' if first_ack else '미확인'}")
        if not first_ack:
            return

        second_ack = buzzer.send_heel_lift()
        print(f"알림 중 두 번째 H의 ACK: {'확인' if second_ack else '미확인'}")
        if second_ack:
            print("소리가 세 번 짧게 한 묶음만 나는지 확인하세요.")
            print("두 번째 H는 ACK만 받고 대기열에 넣지 않는 것이 기대 동작입니다.")
    finally:
        buzzer.close()


if __name__ == "__main__":
    main()
