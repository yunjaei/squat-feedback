"""화면에 돌려주는 진행 상태(약속서 4절)."""

from dataclasses import asdict, dataclass

from src.application.policies.capture_session import SessionState


@dataclass(frozen=True)
class Progress:
    state: SessionState
    rep_count: int
    elapsed_ms: int
    message: str | None

    def to_dict(self) -> dict:
        """약속서 4절 형식의 dict. 화면은 이 값만 받아 그린다."""
        return asdict(self)
