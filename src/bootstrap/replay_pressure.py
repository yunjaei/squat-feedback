"""가짜 압력 센서: 압력 기록 JSON(약속서 6절)을 녹화 시각에 맞춰 다시 내보낸다.

실제 센서(Snowforce3) 없이 첫 연결을 돌려 볼 때 쓴다. 실행 구성(bootstrap)만 고르는 시험용 부품이라
외부 연결(adapters/pressure)이 아니라 이 폴더에 둔다. 압력 수신 규약(PressureSource)을 따른다.
"""

import json
import time
from pathlib import Path

from src.domain.models.pressure import PressureFrame

_READ_WAIT_SECONDS = 0.1  # 규약: 새 값을 최대 100ms 기다리고 없으면 None


class ReplayPressureSource:
    """start(origin_ns)를 0ms로 두고, 기록의 time_ms가 되면 그 압력을 돌려준다.

    기록을 다 내보낸 뒤에는 센서 값이 오지 않는 것처럼 None만 돌려준다(끊김으로 보지 않는다).
    """

    def __init__(self, json_path: str | Path) -> None:
        self._path = Path(json_path)
        self._frames: list[PressureFrame] = []
        self._origin_ns: int | None = None
        self._index = 0

    def open(self) -> None:
        try:
            records = json.loads(self._path.read_text(encoding="utf-8"))
            self._frames = [PressureFrame.from_dict(record) for record in records]
        except (OSError, ValueError, TypeError) as error:
            raise OSError(f"압력 기록 파일을 읽지 못했습니다: {self._path} ({error})") from error
        if not self._frames:
            raise OSError(f"압력 기록 파일에 값이 없습니다: {self._path}")

    def start(self, origin_ns: int) -> None:
        self._origin_ns = origin_ns
        self._index = 0

    def read(self) -> PressureFrame | None:
        if self._origin_ns is None:
            raise OSError("압력 기록을 먼저 시작해야 합니다.")
        if self._index >= len(self._frames):
            time.sleep(_READ_WAIT_SECONDS)
            return None
        frame = self._frames[self._index]
        wait = (self._origin_ns + frame.time_ms * 1_000_000 - time.monotonic_ns()) / 1e9
        if wait > _READ_WAIT_SECONDS:
            time.sleep(_READ_WAIT_SECONDS)
            return None
        if wait > 0:
            time.sleep(wait)
        self._index += 1
        return frame

    def close(self) -> None:
        self._origin_ns = None
