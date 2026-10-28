"""촬영하기가 쓰는 카메라·녹화·자세 인식 규약과 데이터 약속서 7절 영상 프레임."""

from dataclasses import dataclass
from typing import Protocol

from src.domain.models.pose import PoseLandmark


@dataclass(frozen=True)
class VideoFrame:
    session_id: str
    frame: int
    time_ms: int
    image: object  # OpenCV가 읽은 numpy 배열(BGR). 응용은 내용을 보지 않고 넘기기만 한다


class Camera(Protocol):
    """웹캠 입력. 구현은 adapters/video."""

    def open(self, session_id: str) -> None:
        """카메라를 연다. 열 수 없으면 OSError를 일으킨다."""

    def read(self) -> VideoFrame | None:
        """다음 장면을 돌려준다. 받지 못하면 None."""

    def close(self) -> None:
        """카메라를 닫는다. 여러 번 불러도 된다."""


class Recorder(Protocol):
    """영상 파일 기록. 구현은 adapters/video."""

    def start(self, session_id: str) -> None:
        """새 영상 파일을 연다. 실패하면 OSError를 일으킨다."""

    def write(self, frame: VideoFrame) -> None:
        """장면 하나를 기록한다. 실패하면 OSError를 일으킨다."""

    def finish(self) -> str:
        """파일을 마감하고 영상 파일 위치를 돌려준다. 실패하면 OSError를 일으킨다."""


class PoseRecognizer(Protocol):
    """자세 인식. 구현은 adapters/pose."""

    def recognize(self, frame: VideoFrame) -> list[PoseLandmark] | None:
        """관절 33행 또는 미검출 1행(약속서 1절). 이 장면을 처리하지 않았으면 None."""
