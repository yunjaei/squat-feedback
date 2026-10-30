"""어댑터의 입력 실패·자원 해제·시간축·미검출 경계를 확인한다."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.adapters.video.camera import Camera
from src.adapters.video.recorder import Recorder
from src.adapters.pose.live_pose import PoseRecognizer
from src.application.ports.capture import VideoFrame


def frame(session='시험', number=0, time_ms=0):
    return VideoFrame(session, number, time_ms, np.zeros((48, 64, 3), dtype=np.uint8))


class Boundaries(unittest.TestCase):
    def test_file_timestamps_and_close(self):
        backend = Mock()
        backend.isOpened.return_value = True
        backend.get.return_value = 25
        backend.read.side_effect = [(True, frame().image), (True, frame().image), (False, None)]
        with patch('src.adapters.video.camera.cv2.VideoCapture', return_value=backend):
            camera = Camera('시험.mp4')
            camera.open('시험')
            self.assertEqual((camera.read().frame, camera.read().time_ms), (0, 40))
            self.assertIsNone(camera.read())
            camera.close()
            camera.close()
            self.assertIsNone(camera.read())
            backend.release.assert_called_once()

    def test_webcam_clock(self):
        backend = Mock()
        backend.isOpened.return_value = True
        backend.read.return_value = (True, frame().image)
        with patch('src.adapters.video.camera.cv2.VideoCapture', return_value=backend), patch(
                'src.adapters.video.camera.monotonic_ns', side_effect=[1000000000, 1040000000]):
            camera = Camera(0)
            camera.open('시험')
            self.assertEqual(camera.read().time_ms, 0)
            self.assertEqual(camera.read().time_ms, 40)
            camera.close()

    def test_camera_open_failure(self):
        backend = Mock()
        backend.isOpened.return_value = False
        with patch('src.adapters.video.camera.cv2.VideoCapture', return_value=backend):
            with self.assertRaises(OSError):
                Camera('없는 영상.mp4').open('시험')
            backend.release.assert_called_once()

    def test_recorder_state_and_empty_file(self):
        with TemporaryDirectory() as output:
            recorder = Recorder(output)
            with self.assertRaises(OSError):
                recorder.write(frame())
            with self.assertRaises(OSError):
                recorder.finish()
            recorder.start('시험')
            with self.assertRaises(OSError):
                recorder.start('다른시험')
            with self.assertRaises(OSError):
                recorder.finish()

    def test_recorder_invalid_input_and_release(self):
        for bad in [frame('다른촬영'), VideoFrame('시험', 0, 0, None), frame(time_ms=-1)]:
            with TemporaryDirectory() as output:
                recorder = Recorder(output)
                recorder.start('시험')
                with self.assertRaises(OSError):
                    recorder.write(bad)
                with self.assertRaises(OSError):
                    recorder.finish()
        with TemporaryDirectory() as output:
            writer = Mock()
            writer.isOpened.return_value = True
            with patch('src.adapters.video.recorder.cv2.VideoWriter', return_value=writer):
                recorder = Recorder(output)
                recorder.start('시험')
                recorder.write(frame())
                with self.assertRaises(OSError):
                    recorder.write(frame())
                with self.assertRaises(OSError):
                    recorder.finish()
                writer.release.assert_called_once()

    def test_recorder_fps_and_session_validation(self):
        for fps in (0, -1, float('nan'), float('inf'), 1001):
            with self.assertRaises(ValueError):
                Recorder('.', fps=fps)
        for session in ('', '../다른폴더', 'C:/다른폴더'):
            with self.assertRaises(OSError):
                Recorder('.').start(session)

    def test_pose_missing_and_new_session(self):
        with TemporaryDirectory() as output:
            model = Path(output) / '시험.task'
            model.touch()
            landmarker = Mock()
            landmarker.detect_for_video.return_value = SimpleNamespace(pose_landmarks=[])
            with patch('src.adapters.pose.live_pose.mp.tasks.vision.PoseLandmarker.create_from_options',
                       return_value=landmarker) as create:
                recognizer = PoseRecognizer(model)
                rows = recognizer.recognize(frame())
                self.assertEqual(len(rows), 1)
                self.assertIsNone(rows[0].landmark)
                with self.assertRaises(ValueError):
                    recognizer.recognize(frame())
                recognizer.recognize(frame('새 촬영'))
                self.assertEqual(create.call_count, 2)
                recognizer.close()
                recognizer.close()


if __name__ == '__main__':
    unittest.main()
