"""SnowForce3 TCP에서 Raw ADC 압력 행렬을 받는 어댑터."""

from __future__ import annotations

import socket
import select
import threading
import time
from collections import deque

from src.domain.models.pressure import PressureFrame


class SnowForceProtocolError(ValueError):
    """SnowForce3 패킷이 예상한 Raw ADC 형식과 맞지 않을 때 발생합니다."""


class SnowForceTcpReceiver:
    """SnowForce3의 TCP 스트림에서 프레임별 Raw ADC 행렬을 읽습니다.

    수신 구현은 표준 라이브러리만 사용합니다. 반환 행렬은 내부 실행용이며,
    이전 실험의 read_matrix 경로를 유지합니다. 촬영 규약에는 SnowForcePressureSource를 씁니다.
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


READ_WAIT_SECONDS = 0.1  # 임시값: 새 압력 프레임을 최대 100ms 기다립니다.


class SnowForcePressureSource:
    """촬영별 원점과 수신 시각을 보존하는 PressureSource 구현.

    open() 한 번 뒤 start()를 촬영마다 부릅니다. 수신 흐름은 소비자(부저 ACK 대기)와
    별개이며, 각 패킷의 마지막 바이트를 읽은 시각으로 time_ms를 매깁니다.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 3800,
                 timeout: float = 3.0, max_packet_size: int = 1_000_000) -> None:
        self.host, self.port = host, port
        self.timeout, self.max_packet_size = timeout, max_packet_size
        self._condition = threading.Condition()
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._buffer = bytearray()
        self._frames: deque[PressureFrame] = deque()
        self._origin_ns: int | None = None
        self._error: OSError | None = None

    def open(self) -> None:
        """연결하고 수신 흐름을 시작합니다. 오류는 OSError로 전달합니다."""
        with self._condition:
            if self._socket is not None:
                if self._error is not None:
                    raise OSError(str(self._error))
                return
            connection = None
            try:
                if self.timeout <= 0 or self.max_packet_size < 96:
                    raise ValueError("연결 대기·최대 패킷 크기가 올바르지 않습니다.")
                connection = socket.create_connection((self.host, self.port), timeout=self.timeout)
                connection.setblocking(False)
                self._socket = connection
                self._error = None
                self._origin_ns = None
                self._buffer.clear()
                self._frames.clear()
                self._thread = threading.Thread(target=self._receive_loop, args=(connection,), daemon=True,
                                                name="snowforce-pressure")
                self._thread.start()
            except Exception as error:
                self._socket = None
                if connection is not None:
                    try: connection.close()
                    except Exception: pass
                raise OSError(f"압력 수신 연결 실패: {error}") from error

    def start(self, origin_ns: int) -> None:
        """대기 프레임·부분 패킷·소켓 잔여값을 버리고 새 촬영 원점을 적용합니다.

        폐기량이 최대 패킷 크기의 2배를 넘으면 시작 초기화 실패를 OSError로 알립니다.
        이 경우 촬영 알림은 시작하지 않습니다. read()의 idle·연결 끊김 판정과는 별개입니다.
        """
        with self._condition:
            try:
                connection = self._socket
                if connection is None or self._error is not None:
                    raise OSError("압력 연결이 닫혀 있습니다.")
                if type(origin_ns) is not int or not 0 <= origin_ns <= time.monotonic_ns():
                    raise ValueError("원점은 과거 또는 현재의 monotonic_ns 정수여야 합니다.")
                self._origin_ns = None
                self._frames.clear()
                self._buffer.clear()
                # 계속 송신하는 서버에서도 start가 무한히 기다리지 않도록 폐기량을 제한합니다.
                discarded = 0
                while True:
                    try: chunk = connection.recv(4096)
                    except BlockingIOError: break
                    if not chunk: raise OSError("압력 연결이 종료됐습니다.")
                    discarded += len(chunk)
                    if discarded > self.max_packet_size * 2:
                        raise OSError("촬영 전 대기 데이터를 비우지 못했습니다.")
                self._origin_ns = origin_ns
                self._condition.notify_all()
            except Exception as error:
                raise OSError(f"압력 기록 시작 실패: {error}") from error

    def read(self) -> PressureFrame | None:
        """FIFO 한 장을 반환하며 지연만 있는 경우 100ms 뒤 None을 반환합니다."""
        deadline = time.monotonic() + READ_WAIT_SECONDS
        with self._condition:
            try:
                while True:
                    if self._socket is None:
                        raise OSError("압력 연결이 닫혀 있습니다.")
                    if self._origin_ns is None:
                        raise OSError("압력 기록을 먼저 시작해야 합니다.")
                    if self._frames:
                        return self._frames.popleft()
                    if self._error is not None:
                        raise OSError(str(self._error))
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return None
                    self._condition.wait(remaining)
            except Exception as error:
                raise OSError(f"압력 읽기 실패: {error}") from error

    def close(self) -> None:
        """수신을 깨워 종료합니다. 반복 호출해도 됩니다."""
        with self._condition:
            connection, thread = self._socket, self._thread
            self._socket = self._thread = None
            self._origin_ns = None
            self._buffer.clear()
            self._frames.clear()
            self._condition.notify_all()
        if connection is not None:
            try: connection.shutdown(socket.SHUT_RDWR)
            except Exception: pass
            try: connection.close()
            except Exception: pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(0.2)  # 임시값: 선택 대기 20ms보다 넉넉한 종료 대기

    def _receive_loop(self, connection: socket.socket) -> None:
        try:
            while True:
                with self._condition:
                    if self._socket is not connection: return
                ready, _, _ = select.select([connection], [], [], 0.02)  # 임시값: 종료 확인 간격
                if not ready: continue
                with self._condition:
                    if self._socket is not connection: return
                    try: chunk = connection.recv(4096)
                    except BlockingIOError: continue
                    received_ns = time.monotonic_ns()
                    if not chunk: raise OSError("압력 연결이 종료됐습니다.")
                    self._buffer.extend(chunk)
                    self._parse_received(received_ns)
        except Exception as error:
            with self._condition:
                if self._socket is connection:
                    self._error = OSError(f"압력 수신 실패: {error}")
                    self._condition.notify_all()

    def _parse_received(self, received_ns: int) -> None:
        """불완전 패킷은 다음 recv까지 보관하고 잘못된 완성 패킷은 건너뜁니다."""
        buffer = self._buffer
        magic, header_size = SnowForceTcpReceiver._MAGIC, SnowForceTcpReceiver._HEADER_SIZE
        while True:
            position = buffer.find(magic)
            if position < 0:
                if len(buffer) > 3: del buffer[:-3]
                return
            if position: del buffer[:position]
            if len(buffer) < 7: return
            size = int.from_bytes(buffer[4:7], "little") + 8
            if not header_size <= size <= self.max_packet_size:
                del buffer[0]
                continue
            if len(buffer) < header_size: return
            rows = int.from_bytes(buffer[88:91], "little")
            columns = int.from_bytes(buffer[92:95], "little")
            cells = rows * columns
            # 잘못된 큰 길이 때문에 뒤의 정상 패킷까지 계속 기다리지 않게 헤더부터 확인합니다.
            if (rows <= 0 or columns <= 0 or cells > self.max_packet_size - header_size
                    or size < header_size + cells or cells + 200 < size):
                del buffer[0]
                continue
            if len(buffer) < size: return
            packet = bytes(buffer[:size])
            del buffer[:size]
            origin = self._origin_ns
            if origin is None or received_ns < origin: continue
            frame = PressureFrame(time_ms=(received_ns-origin)//1_000_000,
                                  rows=rows, columns=columns,
                                  values=tuple(packet[header_size:header_size+cells]))
            self._frames.append(frame)
            self._condition.notify_all()
