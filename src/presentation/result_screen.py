"""진행 상태와 자세 분석 결과를 표시하는 화면."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QCheckBox,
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


def _format_evidence_time(time_ms: int) -> str:
    """짧은 근거 구간도 구별하도록 약속서의 밀리초까지 표시한다."""
    value = max(0, int(time_ms))
    return f"{_format_time(value)}.{value % 1000:03d}"


class ResultWindow(QMainWindow):
    """예시 또는 응용에서 받은 진행 상태와 평가 결과를 표시한다."""

    analysis_requested = Signal(str)

    def __init__(
        self,
        progress: dict,
        assessments: list[dict],
        video_path: str | Path | None = None,
        *,
        view_only: bool = False,
    ) -> None:
        super().__init__()
        self.setWindowTitle("스쿼트 분석 결과")
        self.resize(1100, 820)
        self._dragging_slider = False
        self._pending_segment: tuple[int, int] | None = None
        self._segment_end_ms: int | None = None
        self._video_path: Path | None = None
        self._video_description = "시험 영상을 선택하면 근거 구간을 재생할 수 있습니다."
        self._analysis_running = False
        self._view_only = view_only
        self._progress = dict(progress)
        self._assessments = list(assessments)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setSpacing(12)
        self.setCentralWidget(central)

        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-size: 24px; font-weight: 700;")
        layout.addWidget(self.title_label)

        self.temporary_note = QLabel("자세 판정 수치는 임시값입니다.")
        self.temporary_note.setStyleSheet("color: #8a4b08; background: #fff4d6; padding: 8px;")
        self.temporary_note.setMaximumHeight(48)
        layout.addWidget(self.temporary_note)

        self.progress_label = QLabel()
        self.progress_label.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.progress_label.setMaximumHeight(36)
        layout.addWidget(self.progress_label)
        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        self.message_label.setMaximumHeight(80)
        layout.addWidget(self.message_label)
        self.close_notice_label = QLabel()
        self.close_notice_label.setWordWrap(True)
        self.close_notice_label.hide()
        layout.addWidget(self.close_notice_label)
        self._show_progress(self._progress)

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
        self.player.playbackStateChanged.connect(self._playback_state_changed)
        self.player.errorOccurred.connect(self._player_error)

        self.video_controls_widget = QWidget()
        video_controls = QHBoxLayout(self.video_controls_widget)
        video_controls.setContentsMargins(0, 0, 0, 0)
        self.open_video_button = QPushButton("시험 영상 선택")
        self.open_video_button.clicked.connect(self._choose_video)
        video_controls.addWidget(self.open_video_button)
        self.analyze_button = QPushButton("분석 시작")
        self.analyze_button.setEnabled(False)
        self.analyze_button.clicked.connect(self._request_analysis)
        video_controls.addWidget(self.analyze_button)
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
        layout.addWidget(self.video_controls_widget)

        self.video_label = QLabel(self._video_description)
        self.video_label.setWordWrap(True)
        layout.addWidget(self.video_label)

        self.result_heading_widget = QWidget()
        result_heading = QHBoxLayout(self.result_heading_widget)
        result_heading.setContentsMargins(0, 0, 0, 0)
        self.summary_label = QLabel()
        self.summary_label.setWordWrap(True)
        result_heading.addWidget(self.summary_label, 1)
        self.measurement_checkbox = QCheckBox("측정값 표시")
        self.measurement_checkbox.toggled.connect(self._set_measurements_visible)
        result_heading.addWidget(self.measurement_checkbox)
        layout.addWidget(self.result_heading_widget)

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
        self.results_table.setColumnHidden(3, True)
        layout.addWidget(self.results_table, 2)
        self._show_assessments(self._assessments)

        self._segment_timer = QTimer(self)
        self._segment_timer.setInterval(50)
        self._segment_timer.timeout.connect(self._stop_at_segment_end)

        if video_path is not None:
            self._set_video(Path(video_path))

        self._apply_state_view()
        self.setStyleSheet(
            "QMainWindow, QWidget { background: #f7f8fa; color: #1f2937; "
            "font-family: 'Segoe UI'; font-size: 14px; } "
            "QPushButton { background: #2563eb; color: white; border: 0; "
            "border-radius: 5px; padding: 8px 12px; } "
            "QPushButton:disabled { background: #cbd5e1; color: #475569; } "
            "QTableWidget { background: white; gridline-color: #cbd5e1; }"
        )

    def _show_progress(self, progress: dict) -> None:
        raw_state = progress.get("state")
        state = _STATE_NAMES.get(raw_state, raw_state or "알 수 없음")
        rep_count = progress.get("rep_count", 0)
        if raw_state == "recording":
            self.title_label.setText("스쿼트 촬영")
            self.progress_label.setText(f"촬영 중 · 완료 횟수: {rep_count}회")
        elif raw_state == "analyzing":
            self.title_label.setText("스쿼트 분석 중")
            elapsed = _format_time(progress.get("elapsed_ms", 0))
            self.progress_label.setText(f"분석 중 · 경과: {elapsed}")
        elif raw_state == "done":
            self.title_label.setText("스쿼트 분석 결과")
            elapsed = _format_time(progress.get("elapsed_ms", 0))
            self.progress_label.setText(
                f"분석 완료 · 분석한 완료 횟수: {rep_count}회 · 경과: {elapsed}"
            )
        else:
            self.title_label.setText("스쿼트 분석 결과")
            elapsed = _format_time(progress.get("elapsed_ms", 0))
            self.progress_label.setText(
                f"상태: {state}  ·  반복: {rep_count}회  ·  경과: {elapsed}"
            )
        message = progress.get("message")
        self.message_label.setText(message or "")

    def update_view(self, progress: dict, assessments: list[dict]) -> None:
        """응용에서 새 진행·평가 값을 받으면 화면을 갱신한다."""
        self._progress = dict(progress)
        self._assessments = list(assessments)
        self._show_progress(self._progress)
        self._show_assessments(self._assessments)
        self._apply_state_view()

    def set_analysis_running(self, running: bool) -> None:
        """분석 중에는 영상 선택과 분석 재실행을 막는다."""
        self._analysis_running = running
        if not running:
            self.close_notice_label.hide()
        self._apply_state_view()

    def set_analysis_progress(self, rep_count: int, elapsed_ms: int, _percent: int) -> None:
        self.update_view(
            {
                "state": "analyzing",
                "rep_count": rep_count,
                "elapsed_ms": elapsed_ms,
                "message": "영상 분석 중입니다.",
            },
            [],
        )

    def set_analysis_result(
        self,
        assessments: list[dict],
        rep_count: int,
        elapsed_ms: int,
        video_path: str | Path,
        message: str | None = None,
    ) -> None:
        output_video = Path(video_path)
        self._set_video(output_video)
        self._video_description = f"분석 영상: {output_video.name}"
        self.video_label.setText(self._video_description)
        self.update_view(
            {
                "state": "done",
                "rep_count": rep_count,
                "elapsed_ms": elapsed_ms,
                "message": message,
            },
            assessments,
        )
        self.set_analysis_running(False)

    def set_analysis_error(self, message: str) -> None:
        self.update_view(
            {"state": "error", "rep_count": 0, "elapsed_ms": 0, "message": message},
            [],
        )
        self.set_analysis_running(False)

    def _request_analysis(self) -> None:
        if self._view_only or self._video_path is None or self._analysis_running:
            return
        self.player.pause()
        self.play_button.setText("재생")
        self._segment_timer.stop()
        self.set_analysis_running(True)
        self.update_view(
            {
                "state": "analyzing",
                "rep_count": 0,
                "elapsed_ms": 0,
                "message": "영상 분석을 시작합니다.",
            },
            [],
        )
        self.analysis_requested.emit(str(self._video_path))

    def _apply_state_view(self) -> None:
        """촬영 중과 촬영 후에 필요한 화면 요소만 표시한다."""
        state = self._progress.get("state")
        is_recording = state == "recording"
        is_done = state == "done"
        show_video = state in {"ready", "done"}
        self.temporary_note.setVisible(state in {"ready", "done"})
        self.message_label.setVisible(
            not is_recording and bool(self._progress.get("message"))
        )
        self.video_widget.setVisible(show_video)
        self.video_controls_widget.setVisible(show_video)
        self.video_label.setVisible(show_video)
        self.results_table.setVisible(is_done)
        self.result_heading_widget.setVisible(is_done)
        self.open_video_button.setVisible(not self._view_only)
        self.analyze_button.setVisible(not self._view_only)
        self.open_video_button.setEnabled(not self._analysis_running)
        self.analyze_button.setEnabled(
            not self._view_only and self._video_path is not None and not self._analysis_running
        )

    def _show_assessments(self, assessments: list[dict]) -> None:
        counts = {
            status: sum(assessment.get("status") == status for assessment in assessments)
            for status in _STATUS_NAMES
        }
        self.summary_label.setText(
            f"항목별 평가: 잘함 {counts['good']}개 · 개선할 점 {counts['improve']}개 · "
            f"판단 보류 {counts['withheld']}개"
        )
        self.results_table.setRowCount(len(assessments))
        # 화면의 행만 시간순으로 배치한다. 입력 목록과 판정·근거 시각은 바꾸지 않는다.
        ordered = sorted(
            assessments,
            key=lambda assessment: (
                int((assessment.get("evidence") or {}).get("start_ms", 0)),
                int((assessment.get("evidence") or {}).get("end_ms", 0)),
            ),
        )
        for row, assessment in enumerate(ordered):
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
                item.setToolTip(str(value))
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
                f"{_format_evidence_time(start_ms)}–{_format_evidence_time(end_ms)} 재생"
            )
            play_button.setEnabled(not self.player.source().isEmpty())
            play_button.clicked.connect(
                lambda _checked=False, start=start_ms, end=end_ms: self._play_evidence(start, end)
            )
            self.results_table.setCellWidget(row, 5, play_button)
        self.results_table.resizeRowsToContents()

    def _set_measurements_visible(self, visible: bool) -> None:
        """긴 측정값 열은 사용자가 펼쳐 보고 원래 값은 그대로 둔다."""
        self.results_table.setColumnHidden(3, not visible)
        self.results_table.resizeRowsToContents()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "results_table"):
            self.results_table.resizeRowsToContents()

    def _choose_video(self) -> None:
        if self._view_only:
            return
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "시험 영상 선택",
            "",
            "영상 파일 (*.mp4 *.mov *.avi *.mkv)",
        )
        if file_name:
            self._set_video(Path(file_name))
            self.update_view(
                {
                    "state": "ready",
                    "rep_count": 0,
                    "elapsed_ms": 0,
                    "message": "새 영상이 선택됐습니다. 분석을 시작해 주세요.",
                },
                [],
            )

    def _set_video(self, path: Path) -> None:
        if not path.is_file():
            QMessageBox.warning(self, "영상 파일 없음", f"영상 파일을 찾을 수 없습니다.\n{path}")
            return
        self._video_path = path
        self._segment_timer.stop()
        self._pending_segment = None
        self._segment_end_ms = None
        self.player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        label = "녹화 영상" if self._view_only else "선택한 시험 영상"
        self._video_description = f"{label}: {path.name}"
        self.video_label.setText(self._video_description)
        self.play_button.setEnabled(True)
        self.analyze_button.setEnabled(not self._view_only and not self._analysis_running)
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
            QMediaPlayer.MediaStatus.EndOfMedia,
        ):
            self._start_pending_segment()

    def _media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia and self._segment_end_ms is not None:
            self._segment_timer.stop()
            self._segment_end_ms = None
            self.video_label.setText(self._video_description)
        if status in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
            QMediaPlayer.MediaStatus.EndOfMedia,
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
            f"근거 구간 재생 중: {_format_evidence_time(start_ms)}–{_format_evidence_time(end_ms)}"
        )

    def _stop_at_segment_end(self) -> None:
        if self._segment_end_ms is not None and self.player.position() >= self._segment_end_ms:
            self.player.pause()
            self.player.setPosition(self._segment_end_ms)
            self._segment_timer.stop()
            self._segment_end_ms = None
            self.video_label.setText(self._video_description)

    def _toggle_playback(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self.play_button.setText("재생")
        else:
            self.player.play()
            self.play_button.setText("일시정지")

    def _playback_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        self.play_button.setText(
            "일시정지"
            if state == QMediaPlayer.PlaybackState.PlayingState
            else "재생"
        )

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

    def closeEvent(self, event) -> None:
        if self._analysis_running:
            # CaptureFlow가 AnalysisWorker.finished를 받은 뒤에만 닫기를 허용한다.
            self.close_notice_label.setText(
                "분석 중에는 창을 닫을 수 없습니다. 분석이 끝난 뒤 다시 닫아 주세요."
            )
            self.close_notice_label.show()
            event.ignore()
            return
        self._segment_timer.stop()
        self.player.stop()
        self.player.setSource(QUrl())
        super().closeEvent(event)
