"""외부 원본 ProcessFrame의 상태 전이로 비교 스크립트의 시작 시각을 검사한다.

예제 전용 환경에서 --example-dir로 D44 예제 위치를 지정한다.
인공 영상·인식 결과·각도만 주입하고 원본 판정·문턱값·PC 시계는 그대로 쓴다.
실제 영상의 정확도 검사가 아니다.
"""

import argparse
import importlib
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

compare = importlib.import_module("experiments.12.오윤식.compare_example")
EXAMPLE_DIR = None


class ExampleSequenceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(EXAMPLE_DIR))
        cls.original = importlib.import_module("process_frame")
        cls.utils = importlib.import_module("utils")

    def run_sequence(self, angles, reset_frame=None):
        import numpy as np

        trace = []
        original_class = self.original.ProcessFrame

        class TracedFrame(original_class):
            def process(self, frame, pose):
                if len(trace) == reset_frame:
                    # 대기 없이 원본의 비활동 집계 초기화 분기를 지난다. 시계는 바꾸지 않는다.
                    self.state_tracker["INACTIVE_TIME"] = 16.0
                result = super().process(frame, pose)
                trace.append({"seq": list(self.state_tracker["state_seq"]),
                              "counts": (self.state_tracker["SQUAT_COUNT"],
                                         self.state_tracker["IMPROPER_SQUAT"])})
                return result

        class SyntheticCapture:
            def __init__(self, path):
                self.number = 0

            def read(self):
                self.number += 1
                if self.number > len(angles):
                    return False, None
                return True, np.zeros((720, 1280, 3), dtype=np.uint8)

            def release(self):
                pass

        class SyntheticPose:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def process(self, frame):
                return SimpleNamespace(pose_landmarks=SimpleNamespace(landmark=[
                    SimpleNamespace(x=.5, y=.5) for _ in range(33)]))

        # 원본의 호출 순서는 정렬·상체·무릎·정강이 각도다. 무릎 외 조건은 정상으로 고정한다.
        angle_values = [value for knee in angles for value in (0, 20, knee, 20)]
        info = {"name": "synthetic.mp4", "sha256": "인공 입력", "width": 1280,
                "height": 720, "fps": 30.0, "reported_frames": len(angles)}
        before = {name: compare.sha256(EXAMPLE_DIR / name) for name in compare.EXAMPLE_BLOBS}
        with (patch.object(compare, "video_info", return_value=info),
              patch("cv2.VideoCapture", SyntheticCapture),
              patch.object(self.utils, "get_mediapipe_pose", SyntheticPose),
              patch.object(self.original, "find_angle", side_effect=angle_values),
              patch.object(self.original, "ProcessFrame", TracedFrame)):
            result = compare.run_example(Path("synthetic.mp4"), EXAMPLE_DIR)
        self.assertEqual(before, {name: compare.sha256(EXAMPLE_DIR / name)
                                  for name in compare.EXAMPLE_BLOBS})
        return result, trace

    def test_uncounted_sequence_does_not_lend_start_to_next_correct(self):
        result, trace = self.run_sequence([0, 40, 80, 0, 40, 80, 40, 0])
        self.assertEqual([t["seq"] for t in trace],
                         [[], ["s2"], ["s2", "s3"], [], ["s2"], ["s2", "s3"],
                          ["s2", "s3", "s2"], []])
        self.assertEqual(trace[3]["counts"], (0, 0))
        event, = result["events"]
        print(f"집계 없는 초기화 뒤 Correct: 시작 {event['start_ms']}ms, 기대 133ms")
        self.assertEqual((event["status"], event["start_ms"], event["end_ms"]),
                         ("Correct", 133, 233))

    def test_uncounted_sequence_does_not_lend_start_to_next_incorrect(self):
        result, _ = self.run_sequence([0, 40, 80, 0, 40, 0])
        event, = result["events"]
        self.assertEqual((event["status"], event["start_ms"], event["end_ms"]),
                         ("Incorrect", 133, 167))

    def test_continuous_reps_keep_start_on_counted_frame(self):
        result, _ = self.run_sequence([0, 40, 80, 40, 0, 40, 80, 40, 0])
        self.assertEqual([(e["start_ms"], e["end_ms"]) for e in result["events"]],
                         [(33, 133), (167, 267)])
        self.assertEqual([e["status"] for e in result["events"]], ["Correct", "Correct"])

    def test_counter_reset_preserves_events_and_next_start(self):
        result, _ = self.run_sequence([0, 40, 80, 40, 0, 0, 40, 80, 40, 0], reset_frame=5)
        self.assertEqual([(e["start_ms"], e["end_ms"]) for e in result["events"]],
                         [(33, 133), (200, 300)])
        reset, = result["resets"]
        self.assertEqual((reset["frame"], reset["previous"], reset["current"]),
                         (5, (1, 0), (0, 0)))
        self.assertEqual(result["frames"][-1]["correct"], 1)
        self.assertEqual(len(result["events"]), 2)

    def test_warnings_still_span_since_previous_counted_event(self):
        result, _ = self.run_sequence([0, 60, 80, 0, 40, 80, 40, 0])
        self.assertEqual(result["frames"][1]["warnings"], ["LOWER YOUR HIPS"])
        self.assertFalse(any(f["warnings"] for f in result["frames"][4:]))
        self.assertEqual(result["events"][0]["warnings"], ["LOWER YOUR HIPS"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example-dir", type=Path, required=True)
    args, remaining = parser.parse_known_args()
    EXAMPLE_DIR = args.example_dir.resolve()
    unittest.main(argv=[sys.argv[0], *remaining])
