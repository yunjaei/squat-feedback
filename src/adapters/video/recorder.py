"""VideoFrame을 영상 파일로 기록하고 마감한 파일 위치를 돌려준다."""

import math
from pathlib import Path

import cv2

from src.application.ports.capture import VideoFrame


class Recorder:
    """입력 시간에 맞춰 고정 fps 칸을 채운다. 원본 입력보다 fps가 낮으면 일부 장면이 빠진다.

    시험 영상은 입력 fps와 같은 값을 넘겨 장면 수와 시간축을 함께 확인한다.
    실시간 처리 분리와 최종 기록 방식은 Q15에서 정한다.
    """

    def __init__(self, output_dir: str | Path, fps: float = 30.0):
        if not math.isfinite(fps) or not 0 < fps <= 1000:
            raise ValueError("녹화 fps는 0 초과 1000 이하여야 합니다.")
        self._output_dir = Path(output_dir)
        self._fps = fps  # 임시값: 기본 30fps. 최종 형식·fps는 Q15에서 정한다
        self._session_id = None
        self._writer = None

    def start(self, session_id: str) -> None:
        if self._session_id is not None:
            raise OSError("이미 녹화 중입니다.")
        if not session_id or any(char in session_id for char in '/\\:') or session_id in ('.', '..'):
            raise OSError("촬영 식별자는 파일 이름으로 사용할 수 있어야 합니다.")
        self._output_dir.mkdir(parents=True, exist_ok=True)
        # 임시값: mp4 컨테이너·mp4v 코덱. 최종 녹화 형식은 Q15에서 정한다
        self._path = self._output_dir / f"{session_id}.mp4"
        if self._path.exists():
            raise OSError("동일한 촬영 파일이 이미 있습니다.")
        self._session_id = session_id
        self._slots = 0
        self._last_ms = -1
        self._last_frame = -1
        self._previous = None
        self._size = None
        self._failure = None

    def write(self, frame: VideoFrame) -> None:
        if self._session_id is None:
            raise OSError("녹화를 먼저 시작해 주세요.")
        if self._failure is not None:
            raise OSError(f"앞선 영상 기록이 실패했습니다: {self._failure}")
        try:
            if (frame.session_id != self._session_id or frame.time_ms <= self._last_ms
                    or frame.frame <= self._last_frame or frame.time_ms < 0):
                raise OSError("촬영 식별자·장면 번호·시각이 올바르지 않습니다.")
            image = frame.image
            if (getattr(image, 'ndim', 0) != 3 or image.shape[2] != 3
                    or str(image.dtype) != 'uint8' or min(image.shape[:2]) <= 0):
                raise OSError("영상은 세로×가로×3 uint8 BGR 배열이어야 합니다.")
            height, width = image.shape[:2]
            if self._writer is None:
                self._size = (width, height)
                self._writer = cv2.VideoWriter(str(self._path),
                    cv2.VideoWriter_fourcc(*'mp4v'), self._fps, self._size)
                if not self._writer.isOpened():
                    raise OSError("영상 기록기를 열 수 없습니다.")
            if (width, height) != self._size:
                raise OSError("녹화 도중 영상 크기가 바뀌었습니다.")
            target = round(frame.time_ms * self._fps / 1000)
            # 빈 영상 시간 칸은 직전 영상으로 채운다. 관절 좌표는 보간하지 않는다.
            while self._slots < target:
                self._writer.write(self._previous if self._previous is not None else image)
                self._slots += 1
            if self._slots == target:
                self._writer.write(image)
                self._slots += 1
            self._previous = image.copy()
            self._last_ms = frame.time_ms
            self._last_frame = frame.frame
        except Exception as error:
            self._failure = error
            raise OSError(f"영상 기록 실패: {error}") from error

    def finish(self) -> str:
        if self._session_id is None:
            raise OSError("시작한 녹화가 없습니다.")
        self._session_id = None
        if self._writer is not None:
            self._writer.release()
            self._writer = None
        if self._failure is not None:
            raise OSError(f"영상 기록 실패: {self._failure}")
        if not self._path.is_file() or self._path.stat().st_size == 0:
            raise OSError("기록된 영상이 없습니다.")
        # VideoWriter.write는 성공 여부를 돌려주지 않아 마감 뒤 첫 장면을 다시 읽는다.
        check = cv2.VideoCapture(str(self._path))
        try:
            if not check.isOpened() or not check.read()[0]:
                raise OSError("마감한 영상의 첫 장면을 재생할 수 없습니다.")
        finally:
            check.release()
        return str(self._path.resolve())
