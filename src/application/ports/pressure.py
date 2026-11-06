"""촬영 중 뒤꿈치 들림 알림이 쓰는 압력 수신·부저 규약(약속서 5·6절)."""

from typing import Protocol

from src.domain.models.pressure import PressureFrame


class PressureSource(Protocol):
    """압력 센서 실시간 수신. 구현은 adapters/pressure.

    open()·start()·read()는 아래 적은 OSError 말고 다른 오류를 내지 않는다. 형식이 틀린 패킷 같은
    값 하나의 문제는 그 값을 버리고 다음 값을 기다린다. 다른 라이브러리 오류는 OSError로 바꿔 넘긴다.
    """

    def open(self) -> None:
        """센서에 연결한다. 연결할 수 없으면 OSError를 일으킨다."""

    def start(self, origin_ns: int) -> None:
        """time.monotonic_ns() 값 origin_ns를 0ms로 두고 기록을 시작한다.

        촬영하기는 녹화 첫 장면을 받은 순간을 넘긴다(D39). 이 뒤에 받은 값만 read()가 돌려준다.
        open()은 프로그램을 켤 때 한 번, start()는 촬영마다 부른다. 다시 부르면 그 전에 받은 값은 버린다.
        """

    def read(self) -> PressureFrame | None:
        """다음 압력 한 장(약속서 6절)을 돌려준다.

        새 값을 최대 100ms(임시값) 기다리고, 없으면 None(0으로 채우지 않는다).
        끝이 있게 기다려야 알림 흐름이 촬영 종료를 확인하고 멈출 수 있다.
        쌓인 값이 여러 장이면 받은 순서대로 한 장씩 돌려준다.
        OSError는 연결이 닫히거나 끊겼을 때만 일으킨다. 값이 늦게 오는 것은 끊김으로 보지 않는다.
        OSError가 나면 그 촬영은 들림 알림 없이 계속한다(D36).
        """

    def close(self) -> None:
        """연결을 닫는다. 여러 번 불러도 된다."""


class Buzzer(Protocol):
    """뒤꿈치 들림 부저(약속서 5절, D36). 구현은 adapters/device."""

    def connect(self) -> bool:
        """장치를 열고 ID 응답을 확인한다. 장치가 없거나 응답이 없으면 False(예외 없음)."""

    def send_heel_lift(self) -> bool:
        """H를 한 번 보내고 ACK를 받으면 True. 받지 못하면 False이며 다시 보내지 않는다."""

    def close(self) -> None:
        """연결을 닫는다. 여러 번 불러도 된다."""
