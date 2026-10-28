"""촬영 종료 정책: 5회·수동 종료·60초 제한(D06)."""

from dataclasses import dataclass
from typing import Literal

StopReason = Literal["manual", "time_limit", "target_reps"]


@dataclass(frozen=True)
class StopPolicy:
    target_reps: int = 5
    time_limit_ms: int = 60_000
    grace_ms: int = 1_000  # 임시값: 5번째 반복 뒤 여유 구간. Q07에서 정한다

    def stop_reason(
        self,
        rep_count: int,
        last_rep_end_ms: int | None,
        elapsed_ms: int,
        manual: bool,
    ) -> StopReason | None:
        """지금 촬영을 끝내야 하면 그 이유를, 계속하면 None을 돌려준다.

        반복 완료(end_ms)는 다시 선 상태가 확인된 순간이므로, 그 뒤 여유 구간이 지나면 끝낸다.
        """
        if manual:
            return "manual"
        if elapsed_ms >= self.time_limit_ms:
            return "time_limit"
        if (rep_count >= self.target_reps and last_rep_end_ms is not None
                and elapsed_ms - last_rep_end_ms >= self.grace_ms):
            return "target_reps"
        return None
