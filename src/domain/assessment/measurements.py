"""좌표만 받아 계산한다. 파일·화면·반복 인식과 평가 임계값에 의존하지 않는다."""

import math


def _observable(*values: float | None) -> bool:
    """임시 관측 조건: 누락·비유한 값·화면 밖 좌표는 계산에 사용하지 않는다.

    범위 안 좌표가 정확하다는 뜻은 아니다. 가시성·반복별 보류는 별도로 판단한다.
    """
    return all(value is not None and math.isfinite(value) and 0 <= value <= 1
               for value in values)


def depth_difference(hip_y: float | None, knee_y: float | None) -> float | None:
    """무릎 y − 엉덩이 y. 화면 높이 비율이며 양수는 엉덩이가 위라는 뜻이다."""
    if not _observable(hip_y, knee_y):
        return None
    return knee_y - hip_y


def trunk_angle(
    shoulder_x: float | None,
    shoulder_y: float | None,
    hip_x: float | None,
    hip_y: float | None,
    *,
    width: float,
    height: float,
) -> float | None:
    """화면 위쪽 수직선 기준 기울기 크기(도). 영상 축척은 호출자가 명시한다.

    0도는 위쪽 수직, 90도는 수평이다. 앞뒤 방향·카메라 기울기는 보정하지 않는다.
    """
    if not all(math.isfinite(value) and value > 0 for value in (width, height)):
        raise ValueError("영상 가로·세로 크기는 유한한 양수여야 합니다.")
    if not _observable(shoulder_x, shoulder_y, hip_x, hip_y):
        return None
    dx = (shoulder_x - hip_x) * width
    up = (hip_y - shoulder_y) * height
    if math.hypot(dx, up) == 0:
        return None
    return math.degrees(math.atan2(abs(dx), up))


def hip_shoulder_rise_difference(
    bottom_shoulder_x: float | None,
    bottom_shoulder_y: float | None,
    bottom_hip_x: float | None,
    bottom_hip_y: float | None,
    shoulder_y: float | None,
    hip_y: float | None,
    *,
    width: float,
    height: float,
) -> float | None:
    """최저점 대비 (엉덩이 상승량 − 어깨 상승량) / 최저점 몸통 길이.

    양수는 엉덩이가 상대적으로 더 올라왔다는 뜻이다. 시간 지연이나 힘은 아니다.
    y는 아래로 커진다. 화면 비율 좌표를 픽셀로 바꿔 길이와 상승량의 축척을 맞춘다.
    음수도 그대로 반환하며, 반복 대표값에서만 양의 최댓값을 선택한다.
    """
    if not all(math.isfinite(value) and value > 0 for value in (width, height)):
        raise ValueError("영상 가로·세로 크기는 유한한 양수여야 합니다.")
    if not _observable(bottom_shoulder_x, bottom_shoulder_y, bottom_hip_x,
                       bottom_hip_y, shoulder_y, hip_y):
        return None
    length = math.hypot((bottom_shoulder_x - bottom_hip_x) * width,
                        (bottom_shoulder_y - bottom_hip_y) * height)
    if length == 0:
        return None
    hip_rise = (bottom_hip_y - hip_y) * height
    shoulder_rise = (bottom_shoulder_y - shoulder_y) * height
    value = (hip_rise - shoulder_rise) / length
    return value if math.isfinite(value) else None
