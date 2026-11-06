"""D40: 센서 전체 행렬의 합계로 뒤꿈치 압력 값을 계산합니다."""

from src.domain.models.pressure import PressureFrame


def calculate_pressure_sum(frame: PressureFrame) -> int:
    """검증된 압력 프레임의 모든 원시 ADC 값을 더합니다."""
    return sum(frame.values)
