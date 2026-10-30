"""한 장면씩 동기 처리하는 MediaPipe Tasks 자세 인식."""

from pathlib import Path

import cv2
import mediapipe as mp

from src.application.ports.capture import VideoFrame
from src.adapters.pose.pose_landmarker import to_landmarks
from src.domain.models.pose import PoseLandmark


class PoseRecognizer:
    """영상 파일용 iter_video_landmarks와 별개의 인식 세션을 사용한다."""

    def __init__(self, model_path: str | Path) -> None:
        if not Path(model_path).is_file():
            raise FileNotFoundError(f"모델 파일을 찾을 수 없습니다: {model_path}")
        self._options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO, num_poses=1,
        )
        self._landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(self._options)
        self._last_ms = -1
        self._session_id = None

    def recognize(self, frame: VideoFrame) -> list[PoseLandmark] | None:
        if self._landmarker is None:
            raise RuntimeError("자세 인식기가 닫혔습니다.")
        if self._session_id not in (None, frame.session_id):
            # 새 촬영은 다시 0ms부터 시작하므로 Tasks의 추적 상태도 새로 만든다.
            self._landmarker.close()
            self._landmarker = None
            self._landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(self._options)
            self._last_ms = -1
        self._session_id = frame.session_id
        if frame.time_ms <= self._last_ms:
            raise ValueError("인식 장면의 time_ms는 이전보다 커야 합니다.")
        rgb = cv2.cvtColor(frame.image, cv2.COLOR_BGR2RGB)
        result = self._landmarker.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), frame.time_ms,
        )
        self._last_ms = frame.time_ms
        return to_landmarks(result, frame.frame, frame.time_ms)

    def close(self) -> None:
        if self._landmarker is not None:
            self._landmarker.close()
            self._landmarker = None
