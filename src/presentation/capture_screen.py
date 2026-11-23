"""촬영 화면과 UseCase의 화면 밖 실행을 제공한다."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.application.usecases.analyze_squat import AnalyzeSquat
from src.application.usecases.record_squat import RecordSquat


_CAPTURE_INTERVAL_MS = 100  # 임시값: 미리보기·상태 표시 갱신 간격
_SKELETON_COLOR = QColor("#22c55e")
_JOINT_COLOR = QColor("#f97316")
# 사용자 직접 확인: 15.6인치 FHD 노트북 내장 화면·창 최대화·약 1m 거리.
_COUNT_FONT_PX = 64  # 임시값: 위 조건에서 횟수 숫자가 잘 읽힘을 확인함.
_GUIDANCE_FONT_PX = 32  # 임시값: 위 조건에서 안내 문구가 잘 읽힘을 확인함.


class CaptureWorker(QThread):
    """촬영 UseCase를 화면 이벤트 흐름과 분리해 반복 실행한다."""

    progress_changed = Signal(object)
    preview_changed = Signal(object)
    recording_finished = Signal(object)

    def __init__(self, use_case: RecordSquat, interval_ms: int) -> None:
        super().__init__()
        self._use_case = use_case
        self._interval_ms = interval_ms
        self._stop_requested = threading.Event()

    def request_stop(self) -> None:
        self._stop_requested.set()

    def run(self) -> None:
        progress = self._use_case.start()
        self.progress_changed.emit(progress.to_dict())
        if progress.state != "recording":
            return

        next_preview_ns = time.monotonic_ns()
        while True:
            if self._stop_requested.is_set():
                self._use_case.request_stop()

            progress = self._use_case.step()
            values = progress.to_dict()
            self.progress_changed.emit(values)

            now_ns = time.monotonic_ns()
            if now_ns >= next_preview_ns:
                preview = self._use_case.latest_preview()
                if preview is not None:
                    self.preview_changed.emit(preview)
                next_preview_ns = now_ns + self._interval_ms * 1_000_000

            if progress.state != "recording":
                if progress.state == "analyzing":
                    self.recording_finished.emit(
                        (values, self._use_case.video_path)
                    )
                return
            self.msleep(1)  # 가짜 입력에서도 화면 이벤트가 처리될 틈을 둔다


class AnalysisWorker(QThread):
    """저장 영상 분석 UseCase를 별도 흐름에서 한 번 실행한다."""

    completed = Signal(object)

    def __init__(self, use_case: AnalyzeSquat, video_path: str | Path) -> None:
        super().__init__()
        self._use_case = use_case
        self._video_path = str(video_path)

    def run(self) -> None:
        try:
            self._use_case.run(self._video_path)
            self.completed.emit(self._use_case.report().to_dict())
        except Exception as error:
            self.completed.emit(
                {
                    "progress": {
                        "state": "error",
                        "rep_count": 0,
                        "elapsed_ms": 0,
                        "message": f"저장 영상을 분석하지 못했습니다. ({error})",
                    },
                    "video_path": None,
                    "repetitions": [],
                    "assessments": [],
                }
            )


class CaptureWindow(QMainWindow):
    """최근 장면 미리보기와 촬영 진행 상태를 표시한다."""

    recording_finished = Signal(object)
    progress_updated = Signal(object)

    def __init__(
        self,
        record_squat: RecordSquat,
        *,
        preview_interval_ms: int = _CAPTURE_INTERVAL_MS,
    ) -> None:
        super().__init__()
        self.setWindowTitle("스쿼트 촬영")
        self.resize(780, 980)
        self.setMinimumSize(520, 720)
        self._record_squat = record_squat
        self._preview_interval_ms = preview_interval_ms
        self._finished_emitted = False
        self._preview_image: QImage | None = None
        self._capture_thread: CaptureWorker | None = None
        self._capture_state = "ready"
        self._elapsed_ms = 0
        self._has_pose: bool | None = None

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setSpacing(12)
        self.setCentralWidget(central)

        self.title_label = QLabel("스쿼트 촬영")
        self.title_label.setStyleSheet("font-size: 24px; font-weight: 700;")
        layout.addWidget(self.title_label)

        self.count_label = QLabel("완료 횟수: 0회")
        self.count_label.setStyleSheet(f"font-size: {_COUNT_FONT_PX}px; font-weight: 700;")
        self.count_label.hide()
        layout.addWidget(self.count_label)

        self.progress_label = QLabel("촬영을 시작해 주세요.")
        self.progress_label.setStyleSheet("font-size: 24px; font-weight: 600;")
        self.progress_label.setWordWrap(True)
        layout.addWidget(self.progress_label)

        self.guidance_label = QLabel()
        self.guidance_label.setWordWrap(True)
        self.guidance_label.setStyleSheet(
            f"font-size: {_GUIDANCE_FONT_PX}px; font-weight: 700; "
            "color: #9a3412; background: #fff4d6; padding: 10px;"
        )
        self.guidance_label.hide()
        layout.addWidget(self.guidance_label)

        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        self.message_label.setStyleSheet(f"font-size: {_GUIDANCE_FONT_PX}px; font-weight: 600;")
        layout.addWidget(self.message_label)

        button_layout = QHBoxLayout()
        self.start_button = QPushButton("촬영 시작")
        self.start_button.clicked.connect(self._start_recording)
        button_layout.addWidget(self.start_button)

        self.stop_button = QPushButton("촬영 종료")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self._request_stop)
        button_layout.addWidget(self.stop_button)
        layout.addLayout(button_layout)

        self.preview_label = QLabel("카메라 미리보기")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumSize(180, 320)
        self.preview_label.setMaximumSize(540, 680)
        self.preview_label.setStyleSheet("background: #1f2937; color: white;")
        layout.addWidget(self.preview_label, 1, Qt.AlignmentFlag.AlignHCenter)

        self.setStyleSheet(
            "QMainWindow, QWidget { background: #f7f8fa; color: #1f2937; "
            "font-family: 'Segoe UI'; font-size: 14px; } "
            "QPushButton { background: #2563eb; color: white; border: 0; "
            "border-radius: 5px; padding: 10px 14px; } "
            "QPushButton:disabled { background: #cbd5e1; color: #475569; }"
        )

    def _start_recording(self) -> None:
        self._finished_emitted = False
        self._preview_image = None
        self._has_pose = None
        self.start_button.setEnabled(False)
        self.preview_label.clear()
        self.message_label.clear()
        self._capture_thread = CaptureWorker(
            self._record_squat, self._preview_interval_ms
        )
        self._capture_thread.progress_changed.connect(self._show_progress)
        self._capture_thread.preview_changed.connect(self._show_preview)
        self._capture_thread.recording_finished.connect(self._on_recording_finished)
        self._capture_thread.start()

    def _request_stop(self) -> None:
        if self._capture_thread is not None and self._capture_thread.isRunning():
            self.stop_button.setEnabled(False)
            self._capture_thread.request_stop()

    def _show_progress(self, progress) -> None:
        self.progress_updated.emit(progress)
        state = progress["state"]
        self._capture_state = state
        self._elapsed_ms = progress["elapsed_ms"]
        count = progress["rep_count"]
        elapsed = _format_elapsed(progress["elapsed_ms"])
        self.message_label.setText(progress.get("message") or "")
        self.count_label.setVisible(state == "recording")
        self.count_label.setText(f"완료 횟수: {count}회")
        self._update_guidance()

        if state == "recording":
            self.progress_label.setText(
                f"촬영 중 · 경과: {elapsed} / 01:00"
            )
            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            return

        self.stop_button.setEnabled(False)
        if state == "analyzing":
            self.progress_label.setText("촬영이 끝났습니다. 분석 화면으로 이동합니다.")
            self.start_button.setEnabled(False)
        elif state == "error":
            self.progress_label.setText("촬영 중 오류가 발생했습니다.")
            self.start_button.setEnabled(True)
        else:
            self.progress_label.setText("촬영을 시작해 주세요.")
            self.start_button.setEnabled(True)

    def _show_preview(self, preview) -> None:
        self._has_pose = bool(preview.points)
        self._update_guidance()
        image = QImage(
            preview.image_bgr,
            preview.width,
            preview.height,
            preview.width * 3,
            QImage.Format.Format_BGR888,
        ).copy()
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(_SKELETON_COLOR, max(2, preview.width // 240)))
        points = {
            point.landmark: QPointF(point.x * preview.width, point.y * preview.height)
            for point in preview.points
        }
        for start, end in preview.connections:
            if start in points and end in points:
                painter.drawLine(points[start], points[end])
        painter.setPen(QPen(_JOINT_COLOR, max(5, preview.width // 60)))
        for point in points.values():
            painter.drawPoint(point)
        painter.end()
        self._preview_image = image
        self._render_preview()

    def _update_guidance(self) -> None:
        """약속서 8절의 points와 4절의 elapsed_ms로만 촬영 안내를 표시한다."""
        messages = []
        if self._capture_state == "recording":
            if self._has_pose is False:
                messages.append("몸이 인식되지 않습니다")
            if self._elapsed_ms < 2000:  # 지시서: 압력 기준값을 재는 녹화 시작 후 2초(D16)
                messages.append("가만히 서 주세요")
        self.guidance_label.setText("\n".join(messages))
        self.guidance_label.setVisible(bool(messages))

    def _render_preview(self) -> None:
        if self._preview_image is None:
            return
        self.preview_label.setPixmap(
            QPixmap.fromImage(self._preview_image).scaled(
                self.preview_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._render_preview()

    def _on_recording_finished(self, payload: tuple[dict, str | None]) -> None:
        if self._finished_emitted:
            return
        self._finished_emitted = True
        self.recording_finished.emit(payload)

    def closeEvent(self, event) -> None:
        if self._capture_thread is not None and self._capture_thread.isRunning():
            self._capture_thread.request_stop()
            self._capture_thread.wait()
        super().closeEvent(event)


def _format_elapsed(elapsed_ms: int) -> str:
    seconds = min(max(0, int(elapsed_ms)), 60_000) // 1000
    return f"{seconds // 60:02d}:{seconds % 60:02d}"
