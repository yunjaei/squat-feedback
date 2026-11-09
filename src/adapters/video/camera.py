"""웹캠 번호와 영상 파일을 같은 Camera 규약으로 읽는다."""

import math
from pathlib import Path
from time import monotonic_ns

import cv2

from src.application.ports.capture import VideoFrame


class Camera:
    """파일은 고정 fps, 웹캠은 첫 수신 장면 기준 PC 단조 시계로 시각을 매긴다.

    웹캠에 1280×720·30fps를 요청하고, 필요하면 읽은 장면을 회전한다(D38·D39).
    장치가 다른 해상도를 반환해도 실제 장면 크기를 보존한다.
    """

    def __init__(self, source: int | str | Path = 0, *, rotation: int = 0):
        """rotation은 시계 방향 각도다. 90은 반시계 방향으로 설치한 웹캠용이다."""
        rotations = {0: None, 90: cv2.ROTATE_90_CLOCKWISE,
                     -90: cv2.ROTATE_90_COUNTERCLOCKWISE, 180: cv2.ROTATE_180}
        if rotation not in rotations:
            raise ValueError("영상 회전 각도는 0, 90, -90, 180 중 하나여야 합니다.")
        self._rotation = rotations[rotation]
        self._source = str(source) if isinstance(source, Path) else source
        self._capture = None
        self._session_id = None
        self._file_input = not isinstance(source, int)

    def open(self, session_id: str) -> None:
        self.close()
        try:
            self._capture = cv2.VideoCapture(self._source)
            if not self._capture.isOpened():
                raise OSError(f"영상 입력을 열 수 없습니다: {self._source}")
            if not self._file_input:
                self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                self._capture.set(cv2.CAP_PROP_FPS, 30)
            self._fps = self._capture.get(cv2.CAP_PROP_FPS)
            if self._file_input and (not math.isfinite(self._fps) or not 0 < self._fps <= 1000):
                raise OSError("영상 fps를 정수 ms 시간축으로 처리할 수 없습니다.")
        except (cv2.error, OSError) as error:
            self.close()
            raise OSError(f"영상 입력 시작 실패: {error}") from error
        self._session_id = session_id
        self._number = 0
        self._start_ns = None
        self._last_ms = -1

    def read(self) -> VideoFrame | None:
        if self._capture is None:
            return None
        try:
            ok, image = self._capture.read()
        except cv2.error:
            return None
        if not ok or image is None:
            return None
        if self._file_input:
            time_ms = round(self._number * 1000 / self._fps)
        else:
            now = monotonic_ns()
            if self._start_ns is None:
                self._start_ns = now
            time_ms = max(self._last_ms + 1, (now - self._start_ns) // 1_000_000)
        if self._rotation is not None:
            image = cv2.rotate(image, self._rotation)
        frame = VideoFrame(self._session_id, self._number, time_ms, image)
        self._number += 1
        self._last_ms = time_ms
        return frame

    def close(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

