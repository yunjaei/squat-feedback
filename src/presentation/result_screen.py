"""진행 상태와 자세 분석 결과를 표시하는 화면."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QColor
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


_STATE_NAMES = {
    "ready": "준비",
    "recording": "촬영 중",
    "analyzing": "분석 중",
    "done": "완료",
    "error": "오류",
}

_ITEM_NAMES = {
    "depth": "내려간 정도",
    "hip_shoulder_rise": "엉덩이와 어깨의 상승 관계",
    "trunk_lean": "상체의 앞뒤 기울기",
    "heel_lift": "뒤꿈치 들림",
}

_STATUS_NAMES = {
    "good": "잘함",
    "improve": "개선할 점",
    "withheld": "판단 보류",
}


def _format_time(time_ms: int) -> str:
    """밀리초를 분:초 표기로 바꾼다."""
    total_seconds = max(0, int(time_ms) // 1000)
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes:02d}:{seconds:02d}"


def _measurement_text(measurement: dict | None) -> str:
    """약속서의 측정값을 화면에 표시할 문자열로 만든다."""
    if measurement is None:
        return "측정값 없음"
    name = measurement.get("name", "")
    value = measurement.get("value")
    unit = measurement.get("unit", "")
    return f"{name}: {value} {unit}".strip()


class ResultWindow(QMainWindow):
    """예시 또는 응용에서 받은 진행 상태와 평가 결과를 표시한다."""

    def __init__(
        self,
        progress: dict,
        assessments: list[dict],
        video_path: str | Path | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("스쿼트 분석 결과")
        self.resize(1100, 820)
        self._dragging_slider = False
        self._pending_segment: tuple[int, int] | None = None
        self._segment_end_ms: int | None = None

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setSpacing(12)
        self.setCentralWidget(central)

        title = QLabel("스쿼트 분석 결과")
        title.setStyleSheet("font-size: 24px; font-weight: 700;")
        layout.addWidget(title)

        temporary_note = QLabel("자세 판정 수치는 임시값입니다.")
        temporary_note.setStyleSheet("color: #8a4b08; background: #fff4d6; padding: 8px;")
        layout.addWidget(temporary_note)

        self.progress_label = QLabel()
        self.progress_label.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout.addWidget(self.progress_label)
        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label)
        self._show_progress(progress)

        self.video_widget = QVideoWidget()
        self.video_widget.setMinimumHeight(300)
        self.video_widget.setStyleSheet("background: #111827;")
        layout.addWidget(self.video_widget, 1)

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_widget)
        self.player.positionChanged.connect(self._position_changed)
        self.player.durationChanged.connect(self._duration_changed)
        self.player.mediaStatusChanged.connect(self._media_status_changed)
        self.player.errorOccurred.connect(self._player_error)

        video_controls = QHBoxLayout()
        self.open_video_button = QPushButton("시험 영상 선택")
        self.open_video_button.clicked.connect(self._choose_video)
        video_controls.addWidget(self.open_video_button)
        self.play_button = QPushButton("재생")
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self._toggle_playback)
        video_controls.addWidget(self.play_button)
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 0)
        self.seek_slider.sliderPressed.connect(self._slider_pressed)
        self.seek_slider.sliderReleased.connect(self._slider_released)
        video_controls.addWidget(self.seek_slider, 1)
        self.time_label = QLabel("00:00 / 00:00")
        video_controls.addWidget(self.time_label)
        layout.addLayout(video_controls)

        self.video_label = QLabel("시험 영상을 선택하면 근거 구간을 재생할 수 있습니다.")
        self.video_label.setWordWrap(True)
        layout.addWidget(self.video_label)

        self.results_table = QTableWidget(0, 6, self)
        self.results_table.setHorizontalHeaderLabels(
            ["반복", "항목", "결과", "측정값", "설명·보류 이유", "근거 구간"]
        )
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.results_table.setWordWrap(True)
        header = self.results_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.results_table, 2)
        self._show_assessments(assessments)

        self._segment_timer = QTimer(self)
        self._segment_timer.setInterval(50)
        self._segment_timer.timeout.connect(self._stop_at_segment_end)

        if video_path is not None:
            self._set_video(Path(video_path))

        self.setStyleSheet(
            "QMainWindow, QWidget { background: #f7f8fa; color: #1f2937; "
            "font-family: 'Segoe UI'; font-size: 14px; } "
            "QPushButton { background: #2563eb; color: white; border: 0; "
            "border-radius: 5px; padding: 8px 12px; } "
            "QPushButton:disabled { background: #cbd5e1; color: #475569; } "
            "QTableWidget { background: white; gridline-color: #cbd5e1; }"
        )

    def _show_progress(self, progress: dict) -> None:
        state = _STATE_NAMES.get(progress.get("state"), progress.get("state", "알 수 없음"))
        rep_count = progress.get("rep_count", 0)
        elapsed = _format_time(progress.get("elapsed_ms", 0))
        self.progress_label.setText(f"상태: {state}  ·  반복: {rep_count}회  ·  경과: {elapsed}")
        message = progress.get("message")
        self.message_label.setText(message or "안내 메시지가 없습니다.")

    def _show_assessments(self, assessments: list[dict]) -> None:
        self.results_table.setRowCount(len(assessments))
        for row, assessment in enumerate(assessments):
            evidence = assessment.get("evidence") or {}
            start_ms = int(evidence.get("start_ms", 0))
            end_ms = int(evidence.get("end_ms", 0))
            values = (
                f"{assessment.get('rep_index', '')}회",
                _ITEM_NAMES.get(assessment.get("item"), assessment.get("item", "")),
                _STATUS_NAMES.get(assessment.get("status"), assessment.get("status", "")),
                _measurement_text(assessment.get("measurement")),
                assessment.get("reason") or "설명이 없습니다.",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                if column == 2:
                    color = {
                        "good": "#166534",
                        "improve": "#b45309",
                        "withheld": "#475569",
                    }.get(assessment.get("status"))
                    if color:
                        item.setForeground(QColor(color))
                self.results_table.setItem(row, column, item)

            play_button = QPushButton(
                f"{_format_time(start_ms)}–{_format_time(end_ms)} 재생"
            )
            play_button.setEnabled(False)
            play_button.clicked.connect(
                lambda _checked=False, start=start_ms, end=end_ms: self._play_evidence(start, end)
            )
            self.results_table.setCellWidget(row, 5, play_button)
        self.results_table.resizeRowsToContents()

    def _choose_video(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "시험 영상 선택",
            "",
            "영상 파일 (*.mp4 *.mov *.avi *.mkv)",
        )
        if file_name:
            self._set_video(Path(file_name))

    def _set_video(self, path: Path) -> None:
        if not path.is_file():
            QMessageBox.warning(self, "영상 파일 없음", f"영상 파일을 찾을 수 없습니다.\n{path}")
            return
        self.player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self.video_label.setText(f"선택한 시험 영상: {path.name}")
        self.play_button.setEnabled(True)
        for row in range(self.results_table.rowCount()):
            button = self.results_table.cellWidget(row, 5)
            if button is not None:
                button.setEnabled(True)

    def _play_evidence(self, start_ms: int, end_ms: int) -> None:
        if self.player.source().isEmpty():
            self.video_label.setText("먼저 시험 영상을 선택해 주세요.")
            return
        if end_ms <= start_ms:
            self.video_label.setText("근거 구간의 시작·끝 시간을 확인할 수 없습니다.")
            return
        self._pending_segment = (start_ms, end_ms)
        if self.player.mediaStatus() in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
        ):
            self._start_pending_segment()

    def _media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
        ) and self._pending_segment:
            self._start_pending_segment()

    def _start_pending_segment(self) -> None:
        if self._pending_segment is None:
            return
        start_ms, end_ms = self._pending_segment
        self._pending_segment = None
        duration = self.player.duration()
        if duration > 0:
            end_ms = min(end_ms, duration)
        if start_ms >= end_ms:
            self.video_label.setText("근거 구간이 영상 길이 안에 없습니다.")
            return
        self._segment_end_ms = end_ms
        self.player.setPosition(start_ms)
        self.player.play()
        self._segment_timer.start()
        self.video_label.setText(
            f"근거 구간 재생 중: {_format_time(start_ms)}–{_format_time(end_ms)}"
        )

    def _stop_at_segment_end(self) -> None:
        if self._segment_end_ms is not None and self.player.position() >= self._segment_end_ms:
            self.player.pause()
            self.player.setPosition(self._segment_end_ms)
            self._segment_timer.stop()
            self._segment_end_ms = None

    def _toggle_playback(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self.play_button.setText("재생")
        else:
            self.player.play()
            self.play_button.setText("일시정지")

    def _position_changed(self, position: int) -> None:
        if not self._dragging_slider:
            self.seek_slider.setValue(position)
        self.time_label.setText(f"{_format_time(position)} / {_format_time(self.player.duration())}")

    def _duration_changed(self, duration: int) -> None:
        self.seek_slider.setRange(0, max(0, duration))
        self._position_changed(self.player.position())

    def _slider_pressed(self) -> None:
        self._dragging_slider = True

    def _slider_released(self) -> None:
        self._dragging_slider = False
        self.player.setPosition(self.seek_slider.value())

    def _player_error(self, _error: QMediaPlayer.Error, message: str) -> None:
        if message:
            self.video_label.setText(f"영상 재생 오류: {message}")
