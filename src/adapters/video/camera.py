"""웹캠 번호와 영상 파일을 같은 Camera 규약으로 읽는다."""

import math
from pathlib import Path
from time import monotonic_ns

import cv2

from src.application.ports.capture import VideoFrame


class Camera:
    """파일은 고정 fps, 웹캠은 첫 수신 장면 기준 PC 단조 시계로 시각을 매긴다.

    파일의 가변 fps 지원과 실제 웹캠 처리 분리는 Q15에서 정한다.
    이번 주에는 read → write 확인 스크립트에서 동기 처리한다.
    """

    def __init__(self, source: int | str | Path = 0):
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
        frame = VideoFrame(self._session_id, self._number, time_ms, image)
        self._number += 1
        self._last_ms = time_ms
        return frame

    def close(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

