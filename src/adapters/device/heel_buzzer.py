"""D36 규격으로 UNO R3의 뒤꿈치 들림 부저를 제어한다."""

from __future__ import annotations

import time

import serial


DEVICE_ID = "ID,HEEL_BUZZER,1"
BAUD_RATE = 9600
ACK_TIMEOUT_SECONDS = 0.5  # 임시값: ACK 대기를 500ms로 제한해 센서 기록이 오래 막히지 않게 합니다.


class HeelBuzzer:
    """ID 확인 후 뒤꿈치 들림 신호를 한 번씩 전달하는 시리얼 어댑터."""

    def __init__(
        self,
        port: str,
        *,
        baudrate: int = BAUD_RATE,
        timeout: float = 0.1,
        identify_timeout: float = 5.0,
        identify_interval: float = 0.5,
        ack_timeout: float = ACK_TIMEOUT_SECONDS,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.identify_timeout = identify_timeout
        self.identify_interval = identify_interval
        self.ack_timeout = ack_timeout
        self._connection: serial.Serial | None = None

    @property
    def is_connected(self) -> bool:
        return self._connection is not None and self._connection.is_open

    def connect(self) -> bool:
        """포트를 열고 장치 ID 응답을 받을 때까지 ID?를 재전송한다."""
        self.close()
        try:
            connection = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=self.timeout,
                write_timeout=1.0,
            )
        except Exception:  # 규약: 라이브러리 실패는 예외 대신 False로 처리합니다.
            return False

        self._connection = connection
        try:
            deadline = time.monotonic() + self.identify_timeout
            next_identify = 0.0
            while time.monotonic() < deadline:
                now = time.monotonic()
                if now >= next_identify:
                    connection.write(b"ID?\n")
                    connection.flush()
                    next_identify = now + self.identify_interval

                response = connection.readline().decode("ascii", errors="replace").strip()
                if response == DEVICE_ID:
                    return True
        except Exception:  # 규약: 라이브러리 실패는 예외 대신 False로 처리합니다.
            self.close()
            return False

        self.close()
        return False

    def send_heel_lift(self) -> bool:
        """H를 한 번 보내고 최대 500ms ACK를 기다린다. 시간 초과 시 재전송하지 않는다."""
        connection = self._connection
        original_timeout = None
        try:
            if not self.is_connected or connection is None:
                return False
            original_timeout = connection.timeout
            connection.write(b"H\n")
            connection.flush()
            deadline = time.monotonic() + self.ack_timeout
            while time.monotonic() < deadline:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                connection.timeout = min(self.timeout, remaining)
                response = connection.readline().decode("ascii", errors="replace").strip()
                if response == "ACK":
                    return True
        except Exception:  # 규약: 라이브러리 실패는 예외 대신 False로 처리합니다.
            self.close()
        finally:
            try:
                if connection is not None and self._connection is connection and connection.is_open:
                    connection.timeout = original_timeout
            except Exception:
                self.close()

        return False

    def close(self) -> None:
        """열린 시리얼 포트를 닫는다."""
        if self._connection is not None:
            try:
                if self._connection.is_open:
                    self._connection.close()
            except Exception:  # 규약: 라이브러리 실패는 예외 대신 False로 처리합니다.
                pass
            finally:
                self._connection = None
