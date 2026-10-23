"""압력값으로 뒤꿈치 들림 변화를 판정하는 규칙."""

from __future__ import annotations

import math
from collections.abc import Iterable


class HeelLiftDetector:
    """기준 압력 대비 임시 비율로 들림과 회복을 감지합니다."""

    def __init__(
        self,
        lift_ratio: float = 0.50,
        recovery_ratio: float = 0.80,
    ) -> None:
        if not 0 <= lift_ratio < recovery_ratio:
            raise ValueError("들림 비율은 회복 비율보다 작아야 합니다.")
        self.lift_ratio = lift_ratio
        self.recovery_ratio = recovery_ratio
        self._baseline: float | None = None
        self._armed = True

    @property
    def baseline(self) -> float | None:
        """측정한 기준 압력을 반환합니다."""
        return self._baseline

    def calibrate(self, samples: Iterable[float]) -> float:
        """기준 측정 구간의 평균 압력을 저장합니다."""
        values = [float(sample) for sample in samples]
        if not values:
            raise ValueError("기준 압력 측정값이 없습니다.")
        if any(not math.isfinite(value) or value < 0 for value in values):
            raise ValueError("압력값은 유한한 0 이상의 숫자여야 합니다.")

        baseline = sum(values) / len(values)
        if baseline <= 0:
            raise ValueError("기준 압력이 0입니다. 센서를 누르고 다시 측정하세요.")

        self._baseline = baseline
        self._armed = True
        return baseline

    def update(self, pressure_value: float) -> bool:
        """새 압력값을 반영하고 새 들림 알림이 필요한 순간에만 참을 반환합니다."""
        if self._baseline is None:
            raise RuntimeError("판정 전에 기준 압력을 측정해야 합니다.")

        value = float(pressure_value)
        if not math.isfinite(value) or value < 0:
            raise ValueError("압력값은 유한한 0 이상의 숫자여야 합니다.")

        # 임시값: 기준값의 80% 이상으로 회복되어야 다음 알림을 준비합니다.
        if not self._armed:
            if value >= self._baseline * self.recovery_ratio:
                self._armed = True
            return False

        # 임시값: 기준값의 50% 이하로 떨어지면 들림 알림을 한 번 발생시킵니다.
        if value <= self._baseline * self.lift_ratio:
            self._armed = False
            return True
        return False
