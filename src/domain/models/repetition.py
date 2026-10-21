"""데이터 약속서 2절: 촬영 중·촬영 후 공통으로 쓰는 반복 정보."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Repetition:
    rep_index: int
    start_ms: int
    bottom_ms: int | None
    end_ms: int | None
    complete: bool
    source: Literal["live", "final"]
