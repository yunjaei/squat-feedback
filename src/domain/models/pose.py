"""데이터 약속서 1절: 관절 하나를 나타내는 신체 위치 자료형."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PoseLandmark:
    """미검출 장면은 관절 필드가 모두 None인 한 행, 건너뛴 장면은 행 없음."""

    frame: int
    time_ms: int
    landmark: int | None
    x: float | None
    y: float | None
    z: float | None
    visibility: float | None
