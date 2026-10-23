"""수신한 압력 행렬을 데이터 약속서 6절 JSON으로 기록합니다."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Sequence

from src.domain.models.pressure import PressureFrame


PressureMatrix = Sequence[Sequence[int]]


class PressureJsonRecorder:
    """받은 행렬만 PC 경과 시각과 함께 저장합니다.

    수신기를 연결한 뒤 이 객체를 만들고, ``read_matrix()``가 반환한 행렬마다
    ``record_matrix()``를 호출합니다. 읽기가 실패하거나 프레임을 받지 못하면
    호출하지 않으므로 누락값을 0으로 기록하지 않습니다.
    """

    def __init__(self) -> None:
        # 첫 정상 프레임을 수집 시작점(0ms)으로 둡니다.
        self._started_at_ns: int | None = None
        self._frames: list[PressureFrame] = []

    @property
    def frames(self) -> tuple[PressureFrame, ...]:
        """기록된 압력 프레임을 불변 튜플로 반환합니다."""
        return tuple(self._frames)

    def record_matrix(self, matrix: PressureMatrix) -> PressureFrame:
        """방금 수신한 행렬 한 장을 기록하고 자료형으로 반환합니다."""
        received_at_ns = time.perf_counter_ns()
        started_at_ns = self._started_at_ns
        time_ms = (
            0
            if started_at_ns is None
            else (received_at_ns - started_at_ns) // 1_000_000
        )
        frame = PressureFrame.from_matrix(time_ms=time_ms, matrix=matrix)
        if started_at_ns is None:
            self._started_at_ns = received_at_ns
        self._frames.append(frame)
        return frame

    def save_json(self, path: str | Path) -> Path:
        """기록된 프레임을 compact JSON 배열로 저장합니다."""
        if not self._frames:
            raise ValueError("받은 압력 프레임이 없어 JSON 파일을 만들 수 없습니다.")

        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        payload = [frame.to_dict() for frame in self._frames]
        destination.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        return destination
