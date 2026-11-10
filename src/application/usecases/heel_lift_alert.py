"""촬영 중 뒤꿈치 들림 알림 UseCase: 압력 → 들림 판정 → 부저(D15·D16·D36).

녹화·자세 인식과 따로 도는 흐름(threading)에서 실행한다(아키텍처 2절). 압력 읽기(최대 100ms)나
부저 ACK 대기(최대 500ms) 때문에 녹화가 멈추지 않게 하려는 것이다.
센서나 부저가 없거나 끊겨도 예외를 밖으로 내지 않는다. 촬영은 알림 없이 계속한다(D36).
규약은 OSError만 내기로 했지만, 어댑터 실수로 다른 오류가 나도 촬영이 멈추지 않게 모든 오류를 잡아
알림만 끄고 이유를 message에 남긴다(아키텍처 5절: 알림 장치 문제를 따로 표시).

쓰는 순서:
1. 실행 파일(bootstrap)이 프로그램을 켤 때 prepare()를 한 번 부른다. 부저 연결은 아두이노 재시작 때문에
   몇 초 걸리므로 촬영 전에 해 둔다.
2. 촬영하기가 촬영마다 녹화 첫 장면을 받은 순간 start(origin_ns), 촬영이 끝나면 stop()을 부른다.
3. 프로그램을 끌 때 실행 파일이 close()를 부른다.
"""

import threading
from dataclasses import dataclass

from src.application.ports.pressure import Buzzer, PressureSource
from src.domain.models.pressure import PressureFrame
from src.domain.pressure.heel_lift import HeelLiftDetector
from src.domain.pressure.pressure_value import calculate_pressure_sum

# 임시값: 녹화 시작 뒤 처음 2초를 센서 위에 가만히 선 구간으로 보고 본인 기준값을 잰다(L09와 같은 구간).
# 그래서 녹화가 시작될 때 이미 센서 위에 서 있어야 한다.
BASELINE_MS = 2000
_STOP_WAIT_SECONDS = 2.0  # 임시값: stop()이 흐름이 끝나기를 기다리는 최대 시간(읽기 100ms + ACK 500ms보다 넉넉히)


@dataclass(frozen=True)
class HeelLiftSummary:
    """촬영 한 번의 알림 결과. 압력 기록 저장(11주차 연결)과 L15 채점에 쓴다."""

    frames: tuple[PressureFrame, ...]  # 받은 압력 기록 전체(약속서 6절). 시각은 녹화 첫 장면 기준
    baseline: float | None  # 본인 기준값(처음 2초의 합계 평균). 못 쟀으면 None
    lift_ms: tuple[int, ...]  # 들림을 감지한 압력 기록의 time_ms
    acked_ms: tuple[int, ...]  # 그중 부저가 ACK로 답한 것. 부저가 없으면 빈 튜플
    message: str | None  # 알림이 꺼졌거나 도중에 멈춘 이유. 문제가 없으면 None


class _Run:
    """촬영 한 번의 알림 흐름이 쓰는 멈춤 신호와 기록. 촬영마다 새로 만든다.

    지난 촬영의 흐름이 늦게 끝나도 자기 신호만 보고 멈추고, 이번 촬영의 기록을 건드리지 않게 하려는 것이다.
    """

    def __init__(self, message: str | None) -> None:
        self.stop_event = threading.Event()
        self.frames: list[PressureFrame] = []
        self.baseline: float | None = None
        self.lift_ms: list[int] = []
        self.acked_ms: list[int] = []
        self.message = message

    def summary(self) -> HeelLiftSummary:
        return HeelLiftSummary(
            frames=tuple(self.frames),
            baseline=self.baseline,
            lift_ms=tuple(self.lift_ms),
            acked_ms=tuple(self.acked_ms),
            message=self.message,
        )


class HeelLiftAlert:
    def __init__(
        self,
        source: PressureSource,
        buzzer: Buzzer | None = None,  # None이면 부저 없이 기록·감지만 한다(L15 채점 촬영, D15)
        baseline_ms: int = BASELINE_MS,
    ) -> None:
        self._source = source
        self._buzzer = buzzer
        self._baseline_ms = baseline_ms
        self._sensor_ready = False
        self._buzzer_ready = False
        self._setup_message: str | None = None
        self._thread: threading.Thread | None = None
        self._run_state = _Run(None)

    @property
    def setup_message(self) -> str | None:
        """prepare()에서 센서나 부저를 연결하지 못한 이유. 모두 연결됐으면 None."""
        return self._setup_message

    def prepare(self) -> bool:
        """센서와 부저를 연결한다. 센서가 연결되면 True. 부저 연결 실패는 알림 소리만 빠진다."""
        self._setup_message = None
        try:
            self._source.open()
            self._sensor_ready = True
        except Exception as error:  # 규약은 OSError뿐이지만 어댑터 실수도 막는다
            self._sensor_ready = False
            self._setup_message = f"압력 센서에 연결하지 못해 뒤꿈치 들림 알림 없이 촬영합니다. ({_describe(error)})"
            return False
        if self._buzzer is not None:
            try:
                self._buzzer_ready = self._buzzer.connect() is True
            except Exception as error:
                self._buzzer_ready = False
                self._setup_message = f"부저에 연결하지 못해 소리 없이 뒤꿈치 들림만 기록합니다. ({_describe(error)})"
            else:
                if not self._buzzer_ready:
                    self._setup_message = "부저에 연결하지 못해 소리 없이 뒤꿈치 들림만 기록합니다."
        return True

    def start(self, origin_ns: int) -> None:
        """origin_ns(녹화 첫 장면을 받은 순간의 time.monotonic_ns())를 0ms로 두고 알림 흐름을 시작한다."""
        self.stop()  # 지난 촬영의 흐름이 남아 있으면 먼저 멈춘다
        run = _Run(self._setup_message)
        self._run_state = run
        if not self._sensor_ready:
            return
        try:
            self._source.start(origin_ns)
        except Exception as error:  # 촬영하기의 step()까지 오류가 올라가 녹화가 멈추지 않게 한다
            run.message = f"압력 기록을 시작하지 못해 뒤꿈치 들림 알림 없이 촬영합니다. ({_describe(error)})"
            return
        self._thread = threading.Thread(target=self._run, args=(run,), name="heel-lift-alert", daemon=True)
        self._thread.start()

    def stop(self) -> HeelLiftSummary:
        """알림 흐름을 멈추고 이번 촬영의 결과를 돌려준다. 장치는 닫지 않는다(다음 촬영에 다시 쓴다)."""
        run = self._run_state
        run.stop_event.set()
        thread = self._thread
        if thread is not None:
            thread.join(_STOP_WAIT_SECONDS)  # 시간 안에 안 끝나도 그 흐름은 자기 신호를 보고 곧 멈춘다
            self._thread = None
        return run.summary()

    def close(self) -> None:
        """흐름을 멈추고 센서·부저를 닫는다. 여러 번 불러도 된다."""
        self.stop()
        for device in (self._source, self._buzzer):
            if device is None:
                continue
            try:
                device.close()
            except Exception:  # 프로그램을 끄는 중이라 닫기 실패는 무시한다
                pass
        self._sensor_ready = self._buzzer_ready = False

    def _run(self, run: _Run) -> None:
        """따로 도는 흐름. 받은 값은 모두 run에 기록하고, 기준값을 잰 뒤부터 들림을 판정한다."""
        detector = HeelLiftDetector()  # 임시값: 기준값의 50% 이하면 들림, 80% 이상이면 다음 알림 준비
        baseline_values: list[int] = []
        detecting = True  # 기준값을 잴 수 없으면 기록만 계속한다(L15 채점에는 기록이 필요하다)
        while not run.stop_event.is_set():
            try:
                frame = self._source.read()
            except OSError as error:
                run.message = f"압력 센서 연결이 끊겨 뒤꿈치 들림 알림을 멈췄습니다. ({_describe(error)})"
                return
            except Exception as error:  # 규약 밖의 오류. 흐름이 조용히 죽지 않게 이유를 남긴다
                run.message = f"압력 센서에서 알 수 없는 오류가 나 뒤꿈치 들림 알림을 멈췄습니다. ({_describe(error)})"
                return
            if frame is None or run.stop_event.is_set():  # 기다리는 동안 멈추라고 했으면 기록하지 않는다
                continue
            run.frames.append(frame)
            if not detecting:
                continue
            value = calculate_pressure_sum(frame)  # 뒤꿈치 압력 값: 센서 전체 행렬의 합계(D40)
            if run.baseline is None:
                if frame.time_ms < self._baseline_ms:
                    baseline_values.append(value)
                    continue
                try:
                    run.baseline = detector.calibrate(baseline_values)
                except ValueError as error:  # 처음 2초에 값이 없었거나 합계가 0(센서 위에 서 있지 않음)
                    run.message = f"본인 기준값을 재지 못해 뒤꿈치 들림 알림 없이 기록만 합니다. ({error})"
                    detecting = False
                    continue
            if detector.update(value):
                run.lift_ms.append(frame.time_ms)
                if self._buzzer_ready and self._buzzer is not None:
                    try:
                        if self._buzzer.send_heel_lift() is True:
                            run.acked_ms.append(frame.time_ms)
                    except Exception as error:  # 규약 밖의 오류. 소리만 끄고 기록·감지는 계속한다
                        self._buzzer_ready = False  # 다음 촬영에도 부저를 쓰지 않으므로 안내도 이어서 남긴다
                        self._setup_message = run.message = (
                            f"부저에서 오류가 나 이후로는 소리 없이 뒤꿈치 들림만 기록합니다. ({_describe(error)})"
                        )


def _describe(error: Exception) -> str:
    """안내 문구에 붙일 오류 설명. 오류 종류도 함께 적어 11주차에 원인을 찾기 쉽게 한다."""
    return f"{type(error).__name__}: {error}"
