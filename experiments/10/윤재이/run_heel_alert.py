"""뒤꿈치 들림 알림 흐름을 실제 센서·부저 없이 확인하는 실행 스크립트.

저장소 맨 위 폴더에서: python -X utf8 experiments/10/윤재이/run_heel_alert.py
1. 서준영 9주차 L09 압력 기록을 가짜 센서로 다시 내보내, 감지 시각이 서준영 계산
   (l09_retake_calculation.json의 sensor_events_json_ms)과 같은지 본다. 기다리지 않고 바로 재생한다.
2. 센서·부저가 없거나 끊기는 경우, 규약 밖의 오류(ValueError 등)를 내는 경우에도 예외 없이 끝나는지 본다(D36).
3. 촬영하기(RecordSquat)에 붙였을 때 첫 장면에서 시작하고 촬영이 끝나면 멈추는지 본다.
4. 지난 촬영의 흐름이 stop()의 기다림보다 늦게 끝나도 다음 촬영의 기록·부저와 섞이지 않는지 본다.
"""

import json
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from src.application.policies.stop_policy import StopPolicy
from src.application.ports.capture import VideoFrame
import src.application.usecases.heel_lift_alert as heel_lift_alert
from src.application.usecases.heel_lift_alert import HeelLiftAlert
from src.application.usecases.record_squat import RecordSquat
from src.domain.models.pressure import PressureFrame

L09 = ROOT / "experiments" / "09" / "서준영"
# 영상 시각 = 압력 기록 time_ms + 832ms(PR #126). 결과 표와 맞춰 보려고만 쓴다
OFFSET_MS = 832


class ReplaySource:
    """압력 기록 JSON을 한 장씩 돌려주는 가짜 센서. 다 내보내면 finished가 켜진다."""

    def __init__(self, frames, *, fail_open=False, fail_after=None, bad_error=None):
        self._frames = frames
        self._bad_error = bad_error  # (단계, 오류): 그 단계에서 규약 밖의 오류를 낸다
        self.delay = 0.0  # read()가 이만큼 늦게 돌아온다(규약보다 오래 기다리는 어댑터 흉내)
        self._fail_open = fail_open
        self._fail_after = fail_after  # 이만큼 내보낸 뒤 연결이 끊긴 것처럼 OSError
        self.finished = threading.Event()
        self.origin_ns = None
        self.closed = 0

    def open(self):
        self._raise_bad("open")
        if self._fail_open:
            raise OSError("가짜 센서: 연결할 수 없음")

    def start(self, origin_ns):
        self._raise_bad("start")
        self.origin_ns = origin_ns
        self._index = 0
        self.finished.clear()

    def read(self):
        if self.delay:
            time.sleep(self.delay)
        if self._bad_error and self._bad_error[0] == "read" and self._index >= 100:
            self.finished.set()
            raise self._bad_error[1]
        if self._fail_after is not None and self._index >= self._fail_after:
            self.finished.set()
            raise OSError("가짜 센서: 연결 끊김")
        if self._index >= len(self._frames):
            self.finished.set()
            time.sleep(0.01)  # 실제 어댑터처럼 기다리다가 None
            return None
        frame = self._frames[self._index]
        self._index += 1
        return frame

    def close(self):
        self.closed += 1

    def _raise_bad(self, step):
        if self._bad_error and self._bad_error[0] == step:
            self.finished.set()
            raise self._bad_error[1]


class FakeBuzzer:
    def __init__(self, *, connect_ok=True, ack=True, bad_error=None):
        self._connect_ok = connect_ok
        self._ack = ack
        self._bad_error = bad_error  # (단계, 오류): 그 단계에서 규약 밖의 오류를 낸다
        self.sent = 0

    def connect(self):
        if self._bad_error and self._bad_error[0] == "connect":
            raise self._bad_error[1]
        return self._connect_ok

    def send_heel_lift(self):
        self.sent += 1
        if self._bad_error and self._bad_error[0] == "send":
            raise self._bad_error[1]
        return self._ack

    def close(self):
        pass


def run_alert(frames, buzzer=None, **source_options):
    source = ReplaySource(frames, **source_options)
    alert = HeelLiftAlert(source, buzzer)
    ready = alert.prepare()
    alert.start(time.monotonic_ns())
    source.finished.wait(5)
    summary = alert.stop()
    alert.close()
    return ready, summary


def check_l09(frames):
    expected = json.loads((L09 / "l09_retake_calculation.json").read_text(encoding="utf-8"))
    buzzer = FakeBuzzer()
    ready, summary = run_alert(frames, buzzer)
    print(f"[L09 재생] 센서 연결 {ready}, 압력 {len(summary.frames)}장(원본 {len(frames)}장), "
          f"기준값 {summary.baseline:.1f}(서준영 {expected['baseline']:.1f})")
    print(f"    감지 시각(압력 기록) {list(summary.lift_ms)}")
    print(f"    서준영 9주차 계산과 같음: {list(summary.lift_ms) == expected['sensor_events_json_ms']}, "
          f"부저 보냄 {buzzer.sent}번, ACK {len(summary.acked_ms)}번, 안내 {summary.message}")
    print(f"    영상 시각으로 바꾼 감지 {[t + OFFSET_MS for t in summary.lift_ms]}")


def check_failures(frames):
    ready, summary = run_alert(frames, FakeBuzzer(), fail_open=True)
    print(f"[센서 연결 실패] 센서 연결 {ready}, 압력 {len(summary.frames)}장, 안내 {summary.message}")
    ready, summary = run_alert(frames, None)
    print(f"[부저 없음] 감지 {len(summary.lift_ms)}번, ACK {len(summary.acked_ms)}번, 안내 {summary.message}")
    buzzer = FakeBuzzer(connect_ok=False)
    ready, summary = run_alert(frames, buzzer)
    print(f"[부저 연결 실패] 감지 {len(summary.lift_ms)}번, 부저 보냄 {buzzer.sent}번, 안내 {summary.message}")
    buzzer = FakeBuzzer(ack=False)
    ready, summary = run_alert(frames, buzzer)
    print(f"[ACK 없음] 감지 {len(summary.lift_ms)}번, 부저 보냄 {buzzer.sent}번, ACK {len(summary.acked_ms)}번")
    ready, summary = run_alert(frames, FakeBuzzer(), fail_after=100)
    print(f"[도중 끊김] 압력 {len(summary.frames)}장 기록 후 멈춤, 안내 {summary.message}")
    protocol_error = ValueError("가짜 센서: 패킷 형식이 틀림")
    for step in ("open", "start", "read"):
        ready, summary = run_alert(frames, FakeBuzzer(), bad_error=(step, protocol_error))
        print(f"[센서가 {step}에서 ValueError] 예외 없이 끝남, 압력 {len(summary.frames)}장, 안내 {summary.message}")
    for step in ("connect", "send"):
        buzzer = FakeBuzzer(bad_error=(step, RuntimeError("가짜 부저: 포트 오류")))
        ready, summary = run_alert(frames, buzzer)
        print(f"[부저가 {step}에서 RuntimeError] 예외 없이 끝남, 압력 {len(summary.frames)}장, "
              f"감지 {len(summary.lift_ms)}번, 부저 보냄 {buzzer.sent}번, 안내 {summary.message}")
    empty = [PressureFrame(f.time_ms, f.rows, f.columns, (0,) * len(f.values)) for f in frames]
    ready, summary = run_alert(empty, FakeBuzzer())
    print(f"[센서 위에 서 있지 않음] 압력 {len(summary.frames)}장 기록, 기준값 {summary.baseline}, "
          f"감지 {len(summary.lift_ms)}번, 안내 {summary.message}")


class FakeCamera:
    def __init__(self, count):
        self._count = count

    def open(self, session_id):
        self._session_id, self._index = session_id, 0

    def read(self):
        if self._index >= self._count:
            return None
        frame = VideoFrame(self._session_id, self._index, self._index * 33, np.zeros((4, 4, 3), np.uint8))
        self._index += 1
        return frame

    def close(self):
        pass


class FakeRecorder:
    def start(self, session_id):
        pass

    def write(self, frame):
        pass

    def finish(self):
        return "fake.mp4"


class NoPose:
    def recognize(self, frame):
        return None


def check_record_squat(frames):
    for title, count in (("수동 종료", 30), ("카메라 끊김", 5)):
        source = ReplaySource(frames)
        alert = HeelLiftAlert(source, FakeBuzzer())
        alert.prepare()
        usecase = RecordSquat(FakeCamera(count), FakeRecorder(), NoPose(), StopPolicy(target_reps=99), heel_alert=alert)
        before = time.monotonic_ns()
        usecase.start()
        assert source.origin_ns is None, "첫 장면 전에는 시작하지 않는다"
        steps = 0
        while usecase.progress().state == "recording":
            steps += 1
            if steps == 20:
                source.finished.wait(5)
                usecase.request_stop()
            usecase.step()
        summary = usecase.heel_lift
        print(f"[촬영하기 {title}] 상태 {usecase.progress().state}, 시작 시각이 촬영 시작 뒤: "
              f"{source.origin_ns is not None and source.origin_ns >= before}, "
              f"알림 결과 있음: {summary is not None}, 압력 {len(summary.frames) if summary else 0}장")
        alert.close()


def check_late_stop(frames):
    heel_lift_alert._STOP_WAIT_SECONDS = 0.05  # 확인용으로 기다림을 짧게 줄여 늦게 끝나는 흐름을 만든다
    source = ReplaySource(frames)
    buzzer = FakeBuzzer()
    alert = HeelLiftAlert(source, buzzer)
    alert.prepare()
    source.delay = 0.3
    alert.start(time.monotonic_ns())
    time.sleep(0.1)
    first = alert.stop()  # 지난 흐름은 아직 read() 안에서 기다리는 중
    old_threads = [t for t in threading.enumerate() if t.name == "heel-lift-alert"]
    source.delay = 0.0
    alert.start(time.monotonic_ns())
    source.finished.wait(5)
    second = alert.stop()
    for thread in old_threads:
        thread.join(1)
    times = [frame.time_ms for frame in second.frames]
    print(f"[지난 흐름이 늦게 끝남] 첫 촬영 stop() 때 흐름이 남아 있었음: {bool(old_threads)}, "
          f"그 흐름이 결국 멈춤: {not any(t.is_alive() for t in old_threads)}")
    print(f"    둘째 촬영 압력 {len(second.frames)}장(원본 {len(frames)}장), 시각이 겹치거나 거꾸로 된 곳 없음: "
          f"{all(a < b for a, b in zip(times, times[1:]))}, 감지 {len(second.lift_ms)}번, "
          f"부저 보냄 {buzzer.sent}번(첫 촬영 {len(first.lift_ms)}번 포함)")
    alert.close()
    heel_lift_alert._STOP_WAIT_SECONDS = 2.0


def main():
    records = json.loads((L09 / "pressure_l09_retake.json").read_text(encoding="utf-8"))
    frames = [PressureFrame.from_dict(record) for record in records]
    check_l09(frames)
    check_failures(frames)
    check_record_squat(frames)
    check_late_stop(frames)


if __name__ == "__main__":
    main()
