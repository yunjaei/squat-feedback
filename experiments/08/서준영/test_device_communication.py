"""UNO R3와 부저의 D36 통신을 한 번 확인하는 수동 시험 스크립트."""

from pathlib import Path
import sys

from serial.tools import list_ports

# 저장소 루트에서 스크립트를 직접 실행해도 src 패키지를 찾도록 경로를 설정합니다.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.adapters.device.heel_buzzer import HeelBuzzer


def main() -> None:
    ports = list(list_ports.comports())
    if not ports:
        print("사용 가능한 시리얼 포트가 없습니다.")
        return

    print("연결된 시리얼 포트:")
    for index, port in enumerate(ports, start=1):
        print(f"  {index}. {port.device} — {port.description}")

    while True:
        selection = input("UNO R3 포트 번호를 선택하세요: ").strip()
        if selection.isdigit() and 1 <= int(selection) <= len(ports):
            port_name = ports[int(selection) - 1].device
            break
        print("목록에 있는 번호를 입력하세요.")

    buzzer = HeelBuzzer(port_name)
    try:
        if not buzzer.connect():
            print("UNO R3의 ID 응답을 확인하지 못했습니다. H는 보내지 않았습니다.")
            return

        print("UNO R3 확인 완료. H 알림을 한 번 보냅니다.")
        if buzzer.send_heel_lift():
            print("ACK를 받았습니다. 부저 소리를 확인하세요.")
        else:
            print("ACK가 없거나 통신이 끊겼습니다. H는 재전송하지 않았습니다.")
    finally:
        buzzer.close()


if __name__ == "__main__":
    main()
