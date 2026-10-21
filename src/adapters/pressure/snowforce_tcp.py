"""SnowForce3 TCP에서 Raw ADC 압력 행렬을 받는 어댑터."""

from __future__ import annotations

import socket


class SnowForceProtocolError(ValueError):
    """SnowForce3 패킷이 예상한 Raw ADC 형식과 맞지 않을 때 발생합니다."""


class SnowForceTcpReceiver:
    """SnowForce3의 TCP 스트림에서 프레임별 Raw ADC 행렬을 읽습니다.

    수신 구현은 표준 라이브러리만 사용합니다. 반환 행렬은 내부 실행용이며,
    모듈 간 압력 데이터 형식은 Q12 결정 후 별도로 맞춰야 합니다.
    """

    _MAGIC = b"\x7e\x7e\x7e\x7e"
    _HEADER_SIZE = 96

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 3800,
        timeout: float = 3.0,
        max_packet_size: int = 1_000_000,
    ) -> None:
        if not 1 <= port <= 65535:
            raise ValueError("TCP 포트는 1~65535 범위여야 합니다.")
        if timeout <= 0:
            raise ValueError("대기 시간은 0보다 커야 합니다.")
        if max_packet_size < self._HEADER_SIZE:
            raise ValueError("최대 패킷 크기는 헤더보다 커야 합니다.")

        self.host = host
        self.port = port
        self.timeout = timeout
        self.max_packet_size = max_packet_size
        self._socket: socket.socket | None = None
        self._buffer = bytearray()
        self._rows: int | None = None
        self._columns: int | None = None
        self._first_packet: bytes | None = None

    @property
    def connected(self) -> bool:
        """TCP 소켓이 열려 있는지 반환합니다."""
        return self._socket is not None

    @property
    def shape(self) -> tuple[int, int]:
        """연결 시 확인한 행렬의 (행, 열) 크기를 반환합니다."""
        if self._rows is None or self._columns is None:
            raise RuntimeError("먼저 SnowForce3에 연결해야 합니다.")
        return self._rows, self._columns

    def connect(self) -> None:
        """SnowForce3 TCP 서버에 연결하고 첫 패킷에서 행렬 크기를 읽습니다."""
        if self.connected:
            return

        self._socket = socket.create_connection(
            (self.host, self.port), timeout=self.timeout
        )
        self._socket.settimeout(self.timeout)

        try:
            packet = self._read_packet()
            rows = int.from_bytes(packet[88:91], byteorder="little")
            columns = int.from_bytes(packet[92:95], byteorder="little")
            if rows <= 0 or columns <= 0:
                raise SnowForceProtocolError(
                    f"센서 행렬 크기가 올바르지 않습니다: {rows}x{columns}"
                )
            if rows * columns > self.max_packet_size - self._HEADER_SIZE:
                raise SnowForceProtocolError("센서 행렬 크기가 허용 한도를 넘었습니다.")
            if rows * columns + 200 < len(packet):
                raise SnowForceProtocolError(
                    "Raw ADC가 아닌 데이터 형식으로 보입니다. "
                    "SnowForce3의 API 설정을 확인하세요."
                )
            if len(packet) < self._HEADER_SIZE + rows * columns:
                raise SnowForceProtocolError(
                    "첫 패킷에 행렬 데이터가 충분히 들어 있지 않습니다."
                )

            self._rows = rows
            self._columns = columns
            self._first_packet = packet
        except Exception:
            self.close()
            raise

    def read_matrix(self) -> tuple[tuple[int, ...], ...]:
        """다음 Raw ADC 행렬을 행 우선 순서의 불변 튜플로 반환합니다."""
        if not self.connected:
            raise RuntimeError("먼저 SnowForce3에 연결해야 합니다.")

        packet = self._first_packet
        if packet is not None:
            self._first_packet = None
        else:
            packet = self._read_packet()

        rows, columns = self.shape
        values_start = self._HEADER_SIZE
        values_end = values_start + rows * columns
        if len(packet) < values_end:
            raise SnowForceProtocolError(
                "패킷에 행렬 데이터가 충분히 들어 있지 않습니다."
            )

        values = packet[values_start:values_end]
        return tuple(
            tuple(values[row * columns : (row + 1) * columns])
            for row in range(rows)
        )

    def close(self) -> None:
        """TCP 연결을 닫습니다."""
        connection = self._socket
        self._socket = None
        self._first_packet = None
        if connection is not None:
            connection.close()

    def __enter__(self) -> SnowForceTcpReceiver:
        self.connect()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def _receive(self) -> None:
        connection = self._socket
        if connection is None:
            raise RuntimeError("SnowForce3 TCP 연결이 닫혀 있습니다.")
        chunk = connection.recv(4096)
        if not chunk:
            raise ConnectionError("SnowForce3 TCP 연결이 종료됐습니다.")
        self._buffer.extend(chunk)
        if len(self._buffer) > self.max_packet_size * 2:
            raise SnowForceProtocolError("수신 버퍼가 허용 크기를 넘었습니다.")

    def _read_packet(self) -> bytes:
        while True:
            start = self._buffer.find(self._MAGIC)
            if start < 0:
                if len(self._buffer) > len(self._MAGIC) - 1:
                    del self._buffer[: -(len(self._MAGIC) - 1)]
                self._receive()
                continue
            if start:
                del self._buffer[:start]

            while len(self._buffer) < 7:
                self._receive()

            packet_size = int.from_bytes(self._buffer[4:7], byteorder="little") + 8
            if packet_size < self._HEADER_SIZE or packet_size > self.max_packet_size:
                del self._buffer[0]
                continue

            while len(self._buffer) < packet_size:
                self._receive()

            packet = bytes(self._buffer[:packet_size])
            del self._buffer[:packet_size]
            return packet
