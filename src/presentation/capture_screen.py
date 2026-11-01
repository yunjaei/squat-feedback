"""촬영 상태와 시작·종료 동작을 보여 주는 화면."""

from __future__ import annotations

from src.application.usecases.record_squat import RecordSquat
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget


_LIMIT_MS = 60_000


def _format_elapsed(elapsed_ms: int) -> str:
    seconds = min(max(0, int(elapsed_ms)), _LIMIT_MS) // 1000
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


class CaptureWindow(QMainWindow):
    """촬영하기 UseCase를 호출하고 진행 횟수와 경과 시간만 표시한다."""

    recording_finished = Signal(object)
    progress_updated = Signal(object)

    def __init__(self, record_squat: RecordSquat) -> None:
        super().__init__()
        self.setWindowTitle("스쿼트 촬영")
        self.resize(720, 300)
        self._record_squat = record_squat
        self._finished_emitted = False

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setSpacing(16)
        self.setCentralWidget(central)

        self.title_label = QLabel("스쿼트 촬영")
        self.title_label.setStyleSheet("font-size: 24px; font-weight: 700;")
        layout.addWidget(self.title_label)

        self.progress_label = QLabel("촬영을 시작해 주세요.")
        self.progress_label.setStyleSheet("font-size: 18px; font-weight: 600;")
        layout.addWidget(self.progress_label)

        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label)

        self.start_button = QPushButton("촬영 시작")
        self.start_button.clicked.connect(self._start_recording)
        layout.addWidget(self.start_button)

        self.stop_button = QPushButton("촬영 종료")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self._request_stop)
        layout.addWidget(self.stop_button)

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # 임시값: 화면 없는 가짜 카메라의 진행 간격
        self._timer.timeout.connect(self._step)

        self.setStyleSheet(
            "QMainWindow, QWidget { background: #f7f8fa; color: #1f2937; "
            "font-family: 'Segoe UI'; font-size: 14px; } "
            "QPushButton { background: #2563eb; color: white; border: 0; "
            "border-radius: 5px; padding: 10px 14px; } "
            "QPushButton:disabled { background: #cbd5e1; color: #475569; }"
        )

    def _start_recording(self) -> None:
        self._finished_emitted = False
        self.message_label.clear()
        progress = self._record_squat.start()
        self._show_progress(progress)
        if progress.state == "recording":
            self._timer.start()

    def _request_stop(self) -> None:
        if self._timer.isActive():
            self.stop_button.setEnabled(False)
            self._record_squat.request_stop()

    def _step(self) -> None:
        self._show_progress(self._record_squat.step())

    def _show_progress(self, progress) -> None:
        values = progress.to_dict()
        self.progress_updated.emit(values)
        state = values["state"]
        count = values["rep_count"]
        elapsed = _format_elapsed(values["elapsed_ms"])
        self.message_label.setText(values.get("message") or "")

        if state == "recording":
            self.progress_label.setText(
                f"촬영 중 · 완료 횟수: {count}회 · 경과: {elapsed} / 01:00"
            )
            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            return

        self._timer.stop()
        self.stop_button.setEnabled(False)

        if state == "analyzing":
            self.progress_label.setText("촬영이 끝났습니다. 결과 화면으로 이동합니다.")
            self.start_button.setEnabled(False)
            if not self._finished_emitted:
                self._finished_emitted = True
                self.recording_finished.emit((values, self._record_squat.video_path))
        elif state == "error":
            self.progress_label.setText("촬영 중 오류가 발생했습니다.")
            self.start_button.setEnabled(True)
        else:
            self.progress_label.setText("촬영을 시작해 주세요.")
            self.start_button.setEnabled(True)
