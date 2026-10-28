"""촬영 한 번의 세션 상태."""

from dataclasses import dataclass
from typing import Literal

SessionState = Literal["ready", "recording", "analyzing", "done", "error"]  # 약속서 4절 state


@dataclass
class CaptureSession:
    session_id: str
    state: SessionState = "ready"
    rep_count: int = 0  # 촬영 중 실시간으로 센 완료 횟수
    last_rep_end_ms: int | None = None
    elapsed_ms: int = 0
    message: str | None = None
    stop_requested: bool = False
