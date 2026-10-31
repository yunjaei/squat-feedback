"""분석하기가 쓰는 저장 영상 자세 인식 규약."""

from dataclasses import dataclass
from typing import Protocol

from src.domain.models.pose import PoseLandmark


@dataclass(frozen=True)
class SavedVideoPoses:
    """저장 영상 하나를 처음부터 끝까지 인식한 결과."""

    width: int  # 영상 가로 픽셀. 평가가 각도·몸통 길이를 구할 때 쓴다(약속서 3절)
    height: int
    landmarks: list[PoseLandmark]  # 장면마다 관절 33행 또는 미검출 1행(약속서 1절)


class SavedVideoPoseReader(Protocol):
    """저장 영상 자세 인식. 구현은 adapters/pose."""

    def read(self, video_path: str) -> SavedVideoPoses:
        """영상 전체를 인식한다. 영상을 열거나 읽을 수 없으면 OSError를 일으킨다."""
