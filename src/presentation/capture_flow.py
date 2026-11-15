"""촬영 완료 뒤 분석을 실행하고 결과 화면으로 전환한다."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from src.application.usecases.analyze_squat import AnalyzeSquat
from src.application.usecases.record_squat import RecordSquat
from src.presentation.capture_screen import AnalysisWorker, CaptureWindow
from src.presentation.result_screen import ResultWindow


class CaptureFlow(QObject):
    """촬영 화면과 분석·결과 화면의 전환을 맡는다."""

    progress_updated = Signal(object)
    analysis_completed = Signal(object)

    def __init__(
        self,
        record_squat: RecordSquat,
        analyze_squat: AnalyzeSquat,
        *,
        preview_interval_ms: int = 100,
    ) -> None:
        super().__init__()
        self.capture_window = CaptureWindow(
            record_squat, preview_interval_ms=preview_interval_ms
        )
        self.capture_window.progress_updated.connect(self.progress_updated)
        self.capture_window.recording_finished.connect(self._on_recording_finished)
        self._analyze_squat = analyze_squat
        self.result_window: ResultWindow | None = None
        self._analysis_worker: AnalysisWorker | None = None
        self._pending_report: dict | None = None

    def show(self) -> None:
        """촬영 화면을 표시한다."""
        self.capture_window.show()

    def _on_recording_finished(self, payload: tuple[dict, str | None]) -> None:
        progress, video_path = payload
        self.capture_window.hide()
        self.result_window = ResultWindow(
            {
                "state": "analyzing",
                "rep_count": progress["rep_count"],
                "elapsed_ms": progress["elapsed_ms"],
                "message": "영상을 분석하고 있습니다.",
            },
            [],
            view_only=True,
        )
        self.result_window.set_analysis_running(True)
        self.result_window.show()
        if video_path is None:
            self.result_window.set_analysis_error("녹화 영상 경로가 없습니다.")
            return

        self._analysis_worker = AnalysisWorker(self._analyze_squat, video_path)
        self._pending_report = None
        self._analysis_worker.completed.connect(self._on_analysis_completed)
        self._analysis_worker.finished.connect(self._on_analysis_finished)
        self._analysis_worker.start()

    def _on_analysis_completed(self, report: dict) -> None:
        # completed는 run() 안에서 나오므로 스레드가 끝났다는 뜻은 아니다.
        self._pending_report = report

    def _on_analysis_finished(self) -> None:
        """스레드 종료 뒤 결과와 저장 신호를 전달하고 창 닫기를 허용한다."""
        report = self._pending_report
        self._pending_report = None
        if report is None:
            self.result_window.set_analysis_error("분석 결과를 받지 못했습니다.")
            return
        progress = report["progress"]
        video_path = report.get("video_path")
        if progress["state"] == "done" and video_path:
            self.result_window.set_analysis_result(
                report["assessments"],
                progress["rep_count"],
                progress["elapsed_ms"],
                video_path,
                progress.get("message"),
            )
        else:
            self.result_window.set_analysis_error(
                progress.get("message") or "분석 결과를 만들지 못했습니다."
            )
        self.analysis_completed.emit(report)
