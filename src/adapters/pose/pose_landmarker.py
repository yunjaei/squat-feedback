"""MediaPipe Tasks 결과를 공통 신체 위치 자료형으로 바꾼다."""

from collections.abc import Iterator
from contextlib import contextmanager
import math
from pathlib import Path

import cv2
import mediapipe as mp

from src.application.ports.analysis import SavedVideoPoses
from src.domain.models.pose import PoseLandmark


def to_landmarks(result, frame: int, time_ms: int) -> list[PoseLandmark]:
    """미검출은 None인 한 행으로 보존하고 가시성으로 좌표를 지우지 않는다."""
    if not result.pose_landmarks:
        return [PoseLandmark(frame, time_ms, None, None, None, None, None)]
    points = result.pose_landmarks[0]
    if len(points) != 33:
        raise ValueError("자세 인식 결과의 관절 수는 33개여야 합니다.")
    return [PoseLandmark(frame, time_ms, index, point.x, point.y, point.z,
                         point.visibility)
            for index, point in enumerate(points)]


def iter_video_landmarks(
    video_path: str | Path, model_path: str | Path,
) -> Iterator[list[PoseLandmark]]:
    """영상 장면마다 33행 또는 미검출 1행을 반환한다.

    파일 fps로 0부터 시각을 매긴다. D39의 녹화 파일은 고정 30fps다.
    끝까지 소비하지 않으면 호출자가 반환된 생성기의 close()를 호출한다.
    CSV 저장·화면 표시·반복 인식은 호출자가 담당한다.
    """
    with _open_video(Path(video_path), Path(model_path)) as (capture, fps):
        yield from _detect_video_landmarks(capture, fps, Path(model_path))


@contextmanager
def _open_video(video_path: Path, model_path: Path):
    if not video_path.is_file():
        raise FileNotFoundError(f"영상 파일을 찾을 수 없습니다: {video_path}")
    if not model_path.is_file():
        raise FileNotFoundError(f"모델 파일을 찾을 수 없습니다: {model_path}")
    capture = cv2.VideoCapture(str(video_path))
    try:
        if not capture.isOpened():
            raise RuntimeError(f"영상을 열 수 없습니다: {video_path}")
        fps = capture.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or not 0 < fps <= 1000:
            raise ValueError("영상 fps를 확인할 수 없거나 정수 ms 시간축으로 처리할 수 없습니다.")
        yield capture, fps
    finally:
        capture.release()


def _detect_video_landmarks(capture, fps: float, model_path: Path) -> Iterator[list[PoseLandmark]]:
    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_poses=1,
    )
    with mp.tasks.vision.PoseLandmarker.create_from_options(options) as landmarker:
        frame = 0
        while True:
            ok, bgr = capture.read()
            if not ok:
                break
            time_ms = round(frame * 1000 / fps)
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = landmarker.detect_for_video(image, time_ms)
            yield to_landmarks(result, frame, time_ms)
            frame += 1


class SavedVideoPoseReader:
    """분석하기에 저장 영상 크기와 모든 장면의 관절 행을 넘긴다."""

    def __init__(self, model_path: str | Path):
        self._model_path = Path(model_path)

    def read(self, video_path: str) -> SavedVideoPoses:
        try:
            with _open_video(Path(video_path), self._model_path) as (capture, fps):
                width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
                if width <= 0 or height <= 0:
                    raise OSError(f"영상 크기를 읽을 수 없습니다: {video_path}")
                landmarks = [point for rows in _detect_video_landmarks(capture, fps, self._model_path)
                             for point in rows]
        except (cv2.error, RuntimeError, ValueError, OverflowError) as error:
            raise OSError(f"저장 영상 자세 인식 실패: {video_path} ({error})") from error
        if not landmarks:
            raise OSError(f"영상에서 읽을 수 있는 장면이 없습니다: {video_path}")
        return SavedVideoPoses(width, height, landmarks)
