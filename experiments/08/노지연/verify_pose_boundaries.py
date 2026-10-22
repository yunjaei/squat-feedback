"""py -3.12 -m experiments.08.노지연.verify_pose_boundaries 로 경계 동작을 검증한다."""

from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from src.adapters.pose.pose_landmarker import iter_video_landmarks, to_landmarks


MODULE = "src.adapters.pose.pose_landmarker"


class PoseBoundaryChecks(unittest.TestCase):
    def test_missing_person_keeps_time_and_none(self):
        row, = to_landmarks(SimpleNamespace(pose_landmarks=[]), 7, 234)
        self.assertEqual((row.frame, row.time_ms), (7, 234))
        self.assertTrue(all(getattr(row, key) is None
                            for key in ("landmark", "x", "y", "z", "visibility")))

    def test_low_visibility_is_preserved(self):
        point = SimpleNamespace(x=0.2, y=0.3, z=-0.1, visibility=0.01)
        rows = to_landmarks(SimpleNamespace(pose_landmarks=[[point] * 33]), 0, 0)
        self.assertEqual([row.landmark for row in rows], list(range(33)))
        self.assertEqual((rows[0].x, rows[0].visibility), (0.2, 0.01))

    def test_wrong_landmark_count_is_error(self):
        with self.assertRaises(ValueError):
            to_landmarks(SimpleNamespace(pose_landmarks=[[None]]), 0, 0)

    def test_rgb_time_and_early_close(self):
        capture = MagicMock()
        capture.get.return_value = 25.0
        capture.read.return_value = (True, np.array([[[10, 20, 30]]], dtype=np.uint8))
        detector = MagicMock()
        detector.detect_for_video.return_value = SimpleNamespace(pose_landmarks=[])
        manager = MagicMock()
        manager.__enter__.return_value = detector
        with patch.object(Path, "is_file", return_value=True), \
                patch(MODULE + ".cv2.VideoCapture", return_value=capture), \
                patch(MODULE + ".mp.tasks.vision.PoseLandmarker.create_from_options",
                      return_value=manager):
            stream = iter_video_landmarks("video.mp4", "model.task")
            self.assertEqual(next(stream)[0].time_ms, 0)
            self.assertEqual(next(stream)[0].time_ms, 40)
            image, time_ms = detector.detect_for_video.call_args.args
            self.assertEqual(image.numpy_view().tolist(), [[[30, 20, 10]]])
            self.assertEqual(time_ms, 40)
            stream.close()
        capture.release.assert_called_once()
        manager.__exit__.assert_called_once()

    def test_invalid_fps_releases_video(self):
        for fps in (0, float("nan"), 1001):
            with self.subTest(fps=fps):
                capture = MagicMock()
                capture.get.return_value = fps
                with patch.object(Path, "is_file", return_value=True), \
                        patch(MODULE + ".cv2.VideoCapture", return_value=capture):
                    with self.assertRaises(ValueError):
                        next(iter_video_landmarks("video.mp4", "model.task"))
                capture.release.assert_called_once()

    def test_missing_file_is_error(self):
        with patch.object(Path, "is_file", return_value=False):
            with self.assertRaises(FileNotFoundError):
                next(iter_video_landmarks("missing.mp4", "model.task"))


if __name__ == "__main__":
    unittest.main()
