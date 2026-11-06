"""SnowForce3 압력 기록·오프라인 재판정·부저 연결 실험 스크립트."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from src.adapters.pressure.json_recorder import PressureJsonRecorder
from src.adapters.pressure.snowforce_tcp import SnowForceTcpReceiver
from src.domain.models.pressure import PressureFrame
from src.domain.pressure.heel_lift import HeelLiftDetector
from src.domain.pressure.pressure_value import calculate_pressure_sum


SNOWFORCE_HOST = "127.0.0.1"
SNOWFORCE_PORT = 3800
BASELINE_MS = 2_000
DEFAULT_JSON = Path(__file__).with_name("pressure_capture.json")


def pressure_score(frame: PressureFrame) -> int:
    """D40의 전체 행렬 합계 계산을 도메인에 맡깁니다."""
    return calculate_pressure_sum(frame)


def choose_buzzer() -> HeelBuzzer | None:
    """UNO R3 포트를 선택해 연결하고, 실패하면 센서 기록만 진행합니다."""
    from serial.tools import list_ports

    from src.adapters.device.heel_buzzer import HeelBuzzer

    ports = list(list_ports.comports())
    if not ports:
        print("시리얼 포트가 없어 부저 없이 기록합니다.")
        return None

    print("연결된 시리얼 포트:")
    for index, port in enumerate(ports, start=1):
        print(f"  {index}. {port.device} — {port.description}")
    print("부저 시험을 건너뛰려면 Enter를 누르세요.")

    while True:
        selection = input("UNO R3 포트 번호: ").strip()
        if not selection:
            return None
        if selection.isdigit() and 1 <= int(selection) <= len(ports):
            buzzer = HeelBuzzer(ports[int(selection) - 1].device)
            if buzzer.connect():
                print("UNO R3 확인 완료. 들림 감지 때 부저를 울립니다.")
                return buzzer
            print("UNO R3 확인에 실패했습니다. 부저 없이 기록합니다.")
            buzzer.close()
            return None
        print("목록 번호를 입력하거나 Enter를 누르세요.")


def record_live(output: Path) -> None:
    """실시간 행렬을 JSON으로 저장하고 임시 들림 판정을 실행합니다."""
    buzzer = choose_buzzer()
    recorder = PressureJsonRecorder()
    # 임시값: 들림 50%·회복 80%는 기존 비율을 유지합니다.
    detector = HeelLiftDetector(lift_ratio=0.50, recovery_ratio=0.80)
    baseline_samples: list[int] = []
    calibrated = False

    try:
        print(
            "SnowForce3에서 센서와 포트를 선택하고 Send Data TCP를 체크한 뒤 "
            "Connect를 누르세요."
        )
        print("기준 측정 2초 동안 센서를 계속 누르세요. 종료는 Ctrl+C입니다.")
        with SnowForceTcpReceiver(SNOWFORCE_HOST, SNOWFORCE_PORT) as receiver:
            rows, columns = receiver.shape
            print(f"센서 행렬 크기: {rows}행 x {columns}열")

            while True:
                matrix = receiver.read_matrix()
                frame = recorder.record_matrix(matrix)
                score = pressure_score(frame)

                if frame.time_ms < BASELINE_MS:
                    baseline_samples.append(score)
                    continue

                if not calibrated:
                    baseline = detector.calibrate(baseline_samples)
                    calibrated = True
                    print(f"기준 압력 평균: {baseline:.1f} (임시값)")
                    print("실시간 수신 및 판정을 시작했습니다.")

                if detector.update(score):
                    print(f"압력 {score}: 임시 들림 기준 감지")
                    if buzzer is not None and not buzzer.send_heel_lift():
                        print("부저 ACK가 없거나 연결이 끊겼습니다. 재전송하지 않습니다.")
                else:
                    print(f"경과 {frame.time_ms}ms, 압력 합계 {score}", end="\r", flush=True)
    except KeyboardInterrupt:
        print("\n수집을 종료합니다.")
    except (ConnectionError, OSError, RuntimeError, ValueError) as error:
        print(f"수집 중 오류: {error}")
    finally:
        if recorder.frames:
            saved = recorder.save_json(output)
            print(f"압력 프레임 {len(recorder.frames)}개를 저장했습니다: {saved}")
        else:
            print("저장할 압력 프레임이 없습니다.")
        if buzzer is not None:
            buzzer.close()


def load_frames(path: Path) -> tuple[PressureFrame, ...]:
    """데이터 약속서 6절 레코드 배열을 검증해 읽습니다."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("JSON 최상위 값은 압력 프레임 배열이어야 합니다.")

    frames = tuple(
        PressureFrame.from_dict(record)
        for record in payload
        if isinstance(record, dict)
    )
    if len(frames) != len(payload) or not frames:
        raise ValueError("JSON에 올바른 압력 프레임이 없습니다.")
    if any(left.time_ms > right.time_ms for left, right in zip(frames, frames[1:])):
        raise ValueError("압력 프레임의 time_ms는 오름차순이어야 합니다.")
    return frames


def replay(path: Path) -> None:
    """저장된 압력 프레임을 HeelLiftDetector에 다시 입력합니다."""
    frames = load_frames(path)
    baseline_frames = tuple(frame for frame in frames if frame.time_ms < BASELINE_MS)
    if not baseline_frames:
        raise ValueError("처음 2초 안에 기준 압력 프레임이 없습니다.")

    # 임시값: 들림 50%·회복 80%는 기존 비율을 유지합니다.
    detector = HeelLiftDetector(lift_ratio=0.50, recovery_ratio=0.80)
    baseline = detector.calibrate(pressure_score(frame) for frame in baseline_frames)
    events: list[int] = []
    for frame in frames:
        if frame.time_ms >= BASELINE_MS and detector.update(pressure_score(frame)):
            events.append(frame.time_ms)

    print(f"파일: {path}")
    print(f"프레임 수: {len(frames)}")
    print(f"기준 프레임 수: {len(baseline_frames)} (0~{BASELINE_MS - 1}ms)")
    print(f"기준 압력 평균: {baseline:.1f} (임시값)")
    print(f"임시 들림 판정 횟수: {len(events)}")
    if events:
        print("감지 시각(ms): " + ", ".join(map(str, events)))


def main() -> None:
    parser = argparse.ArgumentParser(description="압력 JSON 기록 및 오프라인 판정")
    subparsers = parser.add_subparsers(dest="command", required=True)
    record_parser = subparsers.add_parser("record", help="실시간 수신·저장·판정")
    record_parser.add_argument("--output", type=Path, default=DEFAULT_JSON)
    replay_parser = subparsers.add_parser("replay", help="JSON 파일로 오프라인 재판정")
    replay_parser.add_argument("json_file", nargs="?", type=Path, default=DEFAULT_JSON)
    args = parser.parse_args()

    if args.command == "record":
        record_live(args.output)
    else:
        replay(args.json_file)


if __name__ == "__main__":
    main()
