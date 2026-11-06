"""촬영 중 미리보기 형식(약속서 8절, D39). 화면은 이 값만 받아 그린다."""

from dataclasses import dataclass
from typing import Literal

from src.domain.models.pose import PoseLandmark

# 미리보기에 그릴 가까운 쪽 관절(D38): 어깨·팔꿈치·손목·엉덩이·무릎·발목·뒤꿈치·발끝
_LEFT = {"shoulder": 11, "elbow": 13, "wrist": 15, "hip": 23, "knee": 25, "ankle": 27, "heel": 29, "foot": 31}
_RIGHT = {name: index + 1 for name, index in _LEFT.items()}
_BONES = (
    ("shoulder", "elbow"), ("elbow", "wrist"), ("shoulder", "hip"), ("hip", "knee"),
    ("knee", "ankle"), ("ankle", "heel"), ("heel", "foot"), ("ankle", "foot"),
)


@dataclass(frozen=True)
class PreviewPoint:
    landmark: int  # MediaPipe 관절 번호(약속서 1절)
    x: float  # 0~1 비율 좌표. y는 위→아래로 커진다
    y: float
    visibility: float | None


@dataclass(frozen=True)
class PreviewFrame:
    """가장 최근 장면 하나와, 가장 최근에 인식한 장면의 가까운 쪽 관절."""

    frame: int  # 이 장면의 번호와 시각(약속서 7절)
    time_ms: int
    width: int  # 장면 가로·세로 픽셀(세로 촬영이면 720×1280, D38)
    height: int
    image_bgr: bytes  # 위 줄부터 한 줄씩, 점마다 B·G·R 1바이트씩. 길이 = width × height × 3
    pose_time_ms: int | None  # points를 인식한 장면의 시각. 인식을 건너뛰면 장면보다 이전일 수 있다
    points: tuple[PreviewPoint, ...]  # 사람을 못 찾았거나 아직 인식 전이면 빈 튜플
    connections: tuple[tuple[int, int], ...]  # 선으로 이을 관절 번호 쌍. 두 점이 모두 있을 때만 긋는다


def near_side_landmarks(side: Literal["left", "right"]) -> dict[str, int]:
    return dict(_LEFT if side == "left" else _RIGHT)


def build_preview(
    frame: int, time_ms: int, image: object,
    landmarks: list[PoseLandmark] | None, side: Literal["left", "right"],
) -> PreviewFrame:
    """카메라 장면(numpy BGR 배열)과 인식 결과를 화면용 형식으로 바꾼다.

    응용은 numpy를 import하지 않으므로 배열의 shape·tobytes()만 쓴다(약속서 7절 형식).
    """
    height, width = image.shape[:2]  # type: ignore[attr-defined]
    joints = near_side_landmarks(side)
    wanted = set(joints.values())
    points = tuple(
        PreviewPoint(row.landmark, row.x, row.y, row.visibility)
        for row in landmarks or []
        if row.landmark in wanted and row.x is not None and row.y is not None
    )
    return PreviewFrame(
        frame=frame,
        time_ms=time_ms,
        width=int(width),
        height=int(height),
        image_bgr=image.tobytes(),  # type: ignore[attr-defined]
        pose_time_ms=landmarks[0].time_ms if landmarks else None,
        points=points,
        connections=tuple((joints[a], joints[b]) for a, b in _BONES),
    )
