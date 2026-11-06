"""화면용 형식(미리보기·분석 결과 묶음)을 웹캠·MediaPipe 없이 확인하는 실행 스크립트.

저장소 맨 위 폴더에서: python -X utf8 experiments/10/윤재이/run_screen_formats.py [그림 저장 폴더]
- 미리보기: 6주차 좌표 파일을 가짜 인식으로, 세로 720×1280 단색 장면을 가짜 카메라로 넣는다.
  인식은 두 장면에 한 번만 해서(건너뛰기 흉내) 관절 시각이 장면보다 이전일 수 있는지 본다.
- 분석 결과: 9주차 가짜 저장 영상 인식으로 report()를 만들고 오윤식 9주차 결과와 비교한다.
- 그림 저장 폴더를 주면 PySide6로 미리보기를 그려 PNG로 저장한다(저장소에는 올리지 않는다).
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments" / "09" / "윤재이"))

from run_analyze_squat import FakeReader, read_landmarks  # 9주차 가짜 저장 영상 인식

from src.application.policies.stop_policy import StopPolicy
from src.application.ports.capture import VideoFrame
from src.application.usecases.analyze_squat import AnalyzeSquat
from src.application.usecases.record_squat import RecordSquat

OUTPUTS = ROOT / "experiments" / "06" / "노지연" / "outputs"
WIDTH, HEIGHT = 720, 1280  # 세로 촬영(D38)
LEFT = {11, 13, 15, 23, 25, 27, 29, 31}


class FakeCamera:
    """좌표 파일의 장면 번호·시각으로 단색 세로 장면을 만든다. 장면마다 색이 조금씩 바뀐다."""

    def __init__(self, frames):
        self._frames = frames

    def open(self, session_id):
        self._session_id, self._index = session_id, 0

    def read(self):
        if self._index >= len(self._frames):
            return None
        number, time_ms = self._frames[self._index]
        self._index += 1
        image = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
        image[:, :] = (60, 40 + number % 100, 30)  # B·G·R
        return VideoFrame(self._session_id, number, time_ms, image)

    @property
    def last(self):
        return self._index >= len(self._frames)

    def close(self):
        pass


class FakeRecorder:
    def start(self, session_id):
        pass

    def write(self, frame):
        pass

    def finish(self):
        return "fake.mp4"


class SkippingRecognizer:
    """좌표 파일에서 그 장면의 관절을 돌려준다. 홀수 장면은 건너뛴다(None)."""

    def __init__(self, rows):
        self._by_frame = defaultdict(list)
        for row in rows:
            self._by_frame[row.frame].append(row)

    def recognize(self, frame):
        if frame.frame % 2:
            return None
        return self._by_frame.get(frame.frame)


def check_preview(name, save_dir):
    rows = read_landmarks(OUTPUTS / f"{name}_pose.csv")
    frames = sorted({(row.frame, row.time_ms) for row in rows})
    camera = FakeCamera(frames)
    # 임시값: 횟수로 멈추지 않게 목표를 크게 두고, 장면이 다 떨어지면 종료 버튼을 누른 것처럼 끝낸다
    usecase = RecordSquat(camera, FakeRecorder(), SkippingRecognizer(rows), StopPolicy(target_reps=99))
    assert usecase.latest_preview() is None, "시작 전에는 None"
    usecase.start()
    assert usecase.latest_preview() is None, "첫 장면 전에는 None"
    seen = older = 0
    sample = None
    while usecase.progress().state == "recording":
        if camera.last:
            usecase.request_stop()
        usecase.step()
        preview = usecase.latest_preview()
        if preview is None:
            continue
        seen += 1
        assert (preview.width, preview.height) == (WIDTH, HEIGHT)
        assert len(preview.image_bgr) == WIDTH * HEIGHT * 3
        assert {p.landmark for p in preview.points} <= LEFT, "가까운 쪽(왼쪽) 관절만"
        if preview.pose_time_ms is not None and preview.pose_time_ms < preview.time_ms:
            older += 1
        if sample is None and len(preview.points) == len(LEFT) and preview.frame > 60:
            sample = preview
    progress = usecase.progress()
    print(f"[미리보기 {name}] 상태 {progress.state}, 촬영 중 {progress.rep_count}회, 미리보기 {seen}장, "
          f"관절이 장면보다 이전인 미리보기 {older}장, 끝난 뒤 미리보기 {usecase.latest_preview()}")
    if sample is not None:
        print(f"    예: 장면 {sample.frame}({sample.time_ms}ms) 관절 {[p.landmark for p in sample.points]} "
              f"선 {len(sample.connections)}개")
        if save_dir is not None:
            draw(sample, save_dir / f"preview_{name}.png")


def draw(preview, path):
    """PySide6만으로 그릴 수 있는지 확인한다(화면은 cv2·numpy를 쓸 수 없다)."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen

    app = QGuiApplication.instance() or QGuiApplication([])
    image = QImage(preview.image_bgr, preview.width, preview.height, preview.width * 3,
                   QImage.Format.Format_BGR888).copy()
    painter = QPainter(image)
    painter.setPen(QPen(QColor("white"), 6))
    at = {p.landmark: QPointF(p.x * preview.width, p.y * preview.height) for p in preview.points}
    for a, b in preview.connections:
        if a in at and b in at:
            painter.drawLine(at[a], at[b])
    painter.setPen(QPen(QColor("orange"), 18))
    for point in at.values():
        painter.drawPoint(point)
    painter.end()
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"    그림 저장: {path} ({image.save(str(path))})")
    del app


def check_report():
    for name in ("01_normal", "02_shallow", "03_occluded"):
        usecase = AnalyzeSquat(FakeReader())
        usecase.run(name)
        data = usecase.report().to_dict()
        json.dumps(data, ensure_ascii=False)  # JSON으로 바꿀 수 있는지
        expected = json.loads((ROOT / "experiments/09/오윤식/outputs" / f"{name}_assessment.json")
                              .read_text(encoding="utf-8"))
        print(f"[분석 결과 {name}] {data['progress']}, 영상 {data['video_path']}, "
              f"반복 {len(data['repetitions'])}개, 평가 {len(data['assessments'])}개, "
              f"오윤식 9주차 결과와 같음: {data['assessments'] == expected}")
    usecase = AnalyzeSquat(FakeReader())
    usecase.run("없는_영상")
    data = usecase.report().to_dict()
    print(f"[분석 결과 오류] {data['progress']}, 영상 {data['video_path']}, "
          f"반복 {len(data['repetitions'])}개, 평가 {len(data['assessments'])}개")
    try:
        AnalyzeSquat(FakeReader()).report()
    except ValueError as error:
        print(f"[run 전 report()] ValueError: {error}")


def main():
    save_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    for name in ("01_normal", "02_shallow", "03_occluded"):
        check_preview(name, save_dir)
    check_report()


if __name__ == "__main__":
    main()
