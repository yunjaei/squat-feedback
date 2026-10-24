"""샘플 화면을 띄우거나 시험 영상을 7주차 분석기로 확인하는 실행 스크립트."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QThread
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WEEK07_DIR = ROOT / "experiments" / "07" / "장필규"
if str(WEEK07_DIR) not in sys.path:
    sys.path.insert(0, str(WEEK07_DIR))

from pyside6_pose_demo import AnalysisWorker, RESULT_DIR
from src.presentation.result_screen import ResultWindow


# 임시값: 7주차 화면 제안의 정보 부족 안내 기준이며 최종 판정 기준이 아니다.
USABLE_POSE_MIN_RATIO = 0.60
# 임시값: 핵심 항목(depth, trunk_lean) 보류 비율 안내 기준이다.
CORE_WITHHELD_MIN_RATIO = 0.50
RETAKE_MESSAGE = (
    "자세를 충분히 확인하지 못했습니다. 전신과 관절이 잘 보이도록 "
    "카메라 위치와 장애물을 확인한 뒤 다시 촬영해 주세요."
)


def _read_json(path: Path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _to_contract_assessments(results) -> list[dict]:
    """7주차 분석 결과를 데이터 약속서 평가 형식으로 바꾼다."""
    status_names = {
        "좋음": "good",
        "개선 필요": "improve",
        "판단 보류": "withheld",
    }
    assessments = []
    for repetition in results:
        for assessment in repetition.assessments:
            assessments.append(
                {
                    "rep_index": repetition.rep_index,
                    "item": assessment.item,
                    "status": status_names[assessment.status],
                    "measurement": None,
                    "reason": assessment.explanation,
                    "evidence": {
                        "start_ms": assessment.start_ms,
                        "end_ms": assessment.end_ms,
                    },
                }
            )
    return assessments


def _needs_retake(results, assessments: list[dict], usable_pose_ratio: float) -> bool:
    """7주차 제안의 정보 부족 기준으로 재촬영 안내 필요 여부를 계산한다."""
    if not results or usable_pose_ratio < USABLE_POSE_MIN_RATIO:
        return True
    core_assessments = [
        item for item in assessments if item["item"] in {"depth", "trunk_lean"}
    ]
    if not core_assessments:
        return True
    withheld_count = sum(item["status"] == "withheld" for item in core_assessments)
    return withheld_count / len(core_assessments) >= CORE_WITHHELD_MIN_RATIO


class AnalysisController(QObject):
    """실험 실행 스크립트에서 7주차 분석기를 화면 입력에 연결한다."""

    def __init__(self, window: ResultWindow) -> None:
        super().__init__(window)
        self.window = window
        self.thread: QThread | None = None
        self.worker: AnalysisWorker | None = None
        self.window.analysis_requested.connect(self.start_analysis)

    def start_analysis(self, video_path: str) -> None:
        if self.thread is not None:
            return
        RESULT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = RESULT_DIR / f"{Path(video_path).stem}_analyzed_{stamp}.mp4"

        self.thread = QThread(self)
        self.worker = AnalysisWorker(Path(video_path), output_path)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.window.set_analysis_progress)
        self.worker.completed.connect(self._analysis_complete)
        self.worker.failed.connect(self.window.set_analysis_error)
        self.worker.completed.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.thread.finished.connect(self._cleanup)
        self.thread.start()

    def _analysis_complete(
        self, output_path: str, results, elapsed_ms: int, usable_pose_ratio: float
    ) -> None:
        assessments = _to_contract_assessments(results)
        message = (
            RETAKE_MESSAGE
            if _needs_retake(results, assessments, usable_pose_ratio)
            else None
        )
        self.window.set_analysis_result(
            assessments,
            len(results),
            elapsed_ms,
            output_path,
            message,
        )

    def _cleanup(self) -> None:
        if self.worker is not None:
            self.worker.deleteLater()
        if self.thread is not None:
            self.thread.deleteLater()
        self.worker = None
        self.thread = None


def main() -> int:
    parser = argparse.ArgumentParser(description="스쿼트 결과 화면 확인")
    parser.add_argument(
        "--recording",
        action="store_true",
        help="samples/progress.json의 촬영 중 상태만 표시한다.",
    )
    parser.add_argument("video", nargs="?", type=Path, help="분석할 시험 영상 경로")
    args = parser.parse_args()
    if args.recording and args.video is not None:
        parser.error("--recording과 영상 경로는 함께 사용할 수 없습니다.")

    sample_progress = dict(_read_json(ROOT / "samples" / "progress.json"))
    sample_assessments = _read_json(ROOT / "samples" / "assessment.json")
    video_path = args.video

    if args.recording:
        progress = sample_progress
        assessments = []
    elif video_path is None:
        # 샘플 결과 화면은 기본 실행 동작으로 유지한다.
        sample_progress["state"] = "done"
        progress = sample_progress
        assessments = sample_assessments
    else:
        progress = {
            "state": "ready",
            "rep_count": 0,
            "elapsed_ms": 0,
            "message": "선택한 영상의 분석을 시작해 주세요.",
        }
        assessments = []

    app = QApplication([sys.argv[0]])
    window = ResultWindow(progress, assessments, video_path)
    controller = AnalysisController(window)
    window.analysis_controller = controller
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
