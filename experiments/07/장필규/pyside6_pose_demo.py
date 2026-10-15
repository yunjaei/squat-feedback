"""독립 실행형 PySide6 스쿼트 영상 분석 시안.

실제 프로그램의 평가 기준이 확정되기 전까지 자세 임계값은 임시 시안 값이다.
팀 모듈이나 docs/05-data-contract.md에는 의존하지 않는다.
"""

from __future__ import annotations

import math
import os
import sys
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from PySide6.QtCore import QObject, QThread, QUrl, Qt, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


MAX_REPS = 5
MAX_VIDEO_SECONDS = 60
VISIBILITY_MIN = 0.45
SESSION_VISIBILITY_MIN_RATIO = 0.60  # 임시값: 전체 처리 프레임 중 핵심 관절이 보이는 비율
SESSION_WITHHELD_CORE_MIN_RATIO = 0.50  # 임시값: 핵심 분석 항목의 판단 보류 비율
DEPTH_GOOD_MAX_DEG = 95  # 임시값: Q06에서 확정 필요
TRUNK_LEAN_MAX_DEG = 45  # 임시값: Q06에서 확정 필요

MODEL_PATH = (
    Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    / "squat-feedback"
    / "models"
    / "pose_landmarker_lite.task"
)
RESULT_DIR = (
    Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    / "squat-feedback"
    / "pyside-demo"
    / "results"
)

POSE_CONNECTIONS = (
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),
    (11, 23), (12, 24), (23, 24),
    (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
    (24, 26), (26, 28), (28, 30), (30, 32), (28, 32),
)

SIDES = {
    "left": {"shoulder": 11, "hip": 23, "knee": 25, "ankle": 27, "toe": 31},
    "right": {"shoulder": 12, "hip": 24, "knee": 26, "ankle": 28, "toe": 32},
}


@dataclass
class Assessment:
    item: str
    status: str
    explanation: str
    start_ms: int
    end_ms: int


@dataclass
class RepResult:
    rep_index: int
    start_ms: int
    end_ms: int
    assessments: list[Assessment]
    warnings: set[str]


def angle_degrees(a, b, c) -> float:
    """Return the angle at b, in degrees."""
    first = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    second = np.asarray(c, dtype=float) - np.asarray(b, dtype=float)
    denominator = np.linalg.norm(first) * np.linalg.norm(second)
    if denominator == 0:
        return float("nan")
    cosine = float(np.clip(np.dot(first, second) / denominator, -1.0, 1.0))
    return math.degrees(math.acos(cosine))


def choose_visible_side(landmarks):
    """Choose the side with the clearest shoulder-to-foot landmarks."""
    best_side = None
    best_score = -1.0
    for name, ids in SIDES.items():
        score = sum(
            float(getattr(landmarks[index], "visibility", 0.0) or 0.0)
            for index in ids.values()
        )
        if score > best_score:
            best_side, best_score = name, score
    return SIDES[best_side] if best_side else None


def point_xy(landmarks, index, width, height):
    point = landmarks[index]
    return (point.x * width, point.y * height)


def visible(landmarks, index) -> bool:
    return float(getattr(landmarks[index], "visibility", 0.0) or 0.0) >= VISIBILITY_MIN


def knee_over_toe(landmarks, side) -> bool | None:
    """Estimate knee projection past the toes in a side-view image (temporary)."""
    indices = [side["knee"], side["ankle"], side["toe"]]
    if not all(visible(landmarks, index) for index in indices):
        return None
    ankle = landmarks[side["ankle"]]
    toe = landmarks[side["toe"]]
    knee = landmarks[side["knee"]]
    foot_dx = toe.x - ankle.x
    if abs(foot_dx) < 0.025:
        return None  # 정면에 가까워 발끝 방향을 화면에서 구분하기 어려움
    knee_projection = (knee.x - ankle.x) / foot_dx
    return knee_projection > 1.05  # 임시값: 카메라 각도에 따라 오차 가능


def trunk_lean_degrees(landmarks, side) -> float | None:
    if not all(visible(landmarks, side[key]) for key in ("shoulder", "hip")):
        return None
    shoulder = landmarks[side["shoulder"]]
    hip = landmarks[side["hip"]]
    dx = shoulder.x - hip.x
    dy = hip.y - shoulder.y
    if abs(dy) < 0.02:
        return None
    return math.degrees(math.atan2(abs(dx), abs(dy)))


def draw_pose(frame, landmarks):
    height, width = frame.shape[:2]
    for first, second in POSE_CONNECTIONS:
        if visible(landmarks, first) and visible(landmarks, second):
            a = tuple(int(value) for value in point_xy(landmarks, first, width, height))
            b = tuple(int(value) for value in point_xy(landmarks, second, width, height))
            cv2.line(frame, a, b, (40, 220, 80), 3, cv2.LINE_AA)
    for index, landmark in enumerate(landmarks):
        if visible(landmarks, index):
            point = tuple(int(value) for value in point_xy(landmarks, index, width, height))
            cv2.circle(frame, point, 4, (0, 220, 255), -1, cv2.LINE_AA)


def draw_banner(frame, message: str, y: int):
    cv2.rectangle(frame, (12, y - 25), (min(frame.shape[1] - 12, 720), y + 10), (0, 180, 255), -1)
    cv2.putText(
        frame, message, (22, y), cv2.FONT_HERSHEY_SIMPLEX, 0.65,
        (20, 20, 20), 2, cv2.LINE_AA,
    )


def assess_rep(rep: dict, rep_index: int) -> RepResult:
    start_ms = int(rep["start_ms"])
    end_ms = int(rep["end_ms"])
    assessments = []

    if rep["withheld_reason"]:
        depth_status = "판단 보류"
        depth_text = rep["withheld_reason"]
    elif rep["bottom_angle"] is None:
        depth_status = "판단 보류"
        depth_text = "가장 낮은 지점의 관절을 충분히 확인하지 못함"
    elif rep["bottom_angle"] <= DEPTH_GOOD_MAX_DEG:
        depth_status = "좋음"
        depth_text = f"최저 무릎 각도 {rep['bottom_angle']:.0f}° (임시 기준)"
    else:
        depth_status = "개선 필요"
        depth_text = f"최저 무릎 각도 {rep['bottom_angle']:.0f}°; 더 낮은 자세가 필요한 것으로 표시 (임시 기준)"
    assessments.append(Assessment("depth", depth_status, depth_text, start_ms, end_ms))

    lean = rep["trunk_lean"]
    if rep["withheld_reason"] or lean is None:
        lean_status = "판단 보류"
        lean_text = rep["withheld_reason"] or "어깨 또는 엉덩이 관절이 충분히 보이지 않음"
    elif lean <= TRUNK_LEAN_MAX_DEG:
        lean_status = "좋음"
        lean_text = f"상체 기울기 {lean:.0f}° (임시 기준)"
    else:
        lean_status = "개선 필요"
        lean_text = f"상체 기울기 {lean:.0f}°; 기울기가 큰 것으로 표시 (임시 기준)"
    assessments.append(Assessment("trunk_lean", lean_status, lean_text, start_ms, end_ms))

    assessments.append(
        Assessment(
            "hip_shoulder_rise",
            "판단 보류",
            "이 시안에는 엉덩이와 어깨의 상승 관계 측정이 구현되지 않아 확인하지 않음",
            start_ms,
            end_ms,
        )
    )
    assessments.append(
        Assessment(
            "heel_lift",
            "판단 보류",
            "이 시안에는 뒤꿈치 들림 측정이 구현되지 않아 확인하지 않음",
            start_ms,
            end_ms,
        )
    )

    return RepResult(rep_index, start_ms, end_ms, assessments, set(rep["warnings"]))


def analyze_video(input_path: Path, output_path: Path, stop_event, progress_callback):
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(f"Pose Landmarker 모델 파일을 찾을 수 없습니다: {MODEL_PATH}")

    capture = cv2.VideoCapture(str(input_path))
    if not capture.isOpened():
        capture.release()
        raise ValueError("선택한 영상을 열 수 없습니다.")

    fps = capture.get(cv2.CAP_PROP_FPS)
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    if fps <= 0 or width <= 0 or height <= 0:
        capture.release()
        raise ValueError("영상의 크기 또는 프레임 속도를 확인할 수 없습니다.")

    writer = cv2.VideoWriter(
        str(output_path), cv2.CAP_MSMF, cv2.VideoWriter_fourcc(*"avc1"), fps, (width, height)
    )
    if not writer.isOpened():
        capture.release()
        raise RuntimeError("H.264 결과 영상을 만들 수 없습니다. Windows H.264 인코더를 확인해 주세요.")

    results: list[RepResult] = []
    current_rep = None
    frame_index = 0
    usable_pose_frames = 0
    last_timestamp_ms = -1
    frame_limit = min(total_frames, int(MAX_VIDEO_SECONDS * fps)) if total_frames else 0
    try:
        options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL_PATH)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_poses=1,
        )
        with mp.tasks.vision.PoseLandmarker.create_from_options(options) as landmarker:
            while not stop_event.is_set():
                if frame_limit and frame_index >= frame_limit:
                    break
                ok, frame = capture.read()
                if not ok:
                    break

                timestamp_ms = round(frame_index * 1000 / fps)
                timestamp_ms = max(timestamp_ms, last_timestamp_ms + 1)
                last_timestamp_ms = timestamp_ms
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
                detection = landmarker.detect_for_video(image, timestamp_ms)
                frame_warnings = set()
                knee_angle = None
                lean = None

                if detection.pose_landmarks:
                    landmarks = detection.pose_landmarks[0]
                    draw_pose(frame, landmarks)
                    side = choose_visible_side(landmarks)
                    quality_points = [
                        side[key] for key in ("shoulder", "hip", "knee", "ankle", "toe")
                    ]
                    if all(visible(landmarks, point) for point in quality_points):
                        usable_pose_frames += 1
                    required = [side["hip"], side["knee"], side["ankle"]]
                    if all(visible(landmarks, point) for point in required):
                        hip = point_xy(landmarks, side["hip"], width, height)
                        knee = point_xy(landmarks, side["knee"], width, height)
                        ankle = point_xy(landmarks, side["ankle"], width, height)
                        knee_angle = angle_degrees(hip, knee, ankle)
                        lean = trunk_lean_degrees(landmarks, side)
                        knee_flag = knee_over_toe(landmarks, side)
                    else:
                        knee_flag = None
                        if current_rep is not None and current_rep["withheld_reason"] is None:
                            current_rep["withheld_reason"] = (
                                "엉덩이·무릎·발목 관절이 충분히 보이지 않아 측정할 수 없음"
                            )

                    if knee_angle is not None and math.isfinite(knee_angle):
                        if (
                            current_rep is None
                            and knee_angle < 130
                            and len(results) < MAX_REPS
                        ):
                            current_rep = {
                                "start_ms": timestamp_ms,
                                "bottom_angle": None,
                                "bottom_ms": None,
                                "trunk_lean": None,
                                "warnings": set(),
                                "withheld_reason": None,
                            }

                        if current_rep is not None:
                            if knee_angle < 130 and (
                                current_rep["bottom_angle"] is None
                                or knee_angle < current_rep["bottom_angle"]
                            ):
                                current_rep["bottom_angle"] = knee_angle
                                current_rep["bottom_ms"] = timestamp_ms
                                current_rep["trunk_lean"] = lean

                            if knee_angle < 130 and knee_angle > DEPTH_GOOD_MAX_DEG:
                                frame_warnings.add("엉덩이를 더 낮추시오")
                                current_rep["warnings"].add("엉덩이를 더 낮추시오")
                            if knee_angle < 130 and knee_flag is True:
                                frame_warnings.add("무릎이 발보다 앞으로 나갔습니다")
                                current_rep["warnings"].add("무릎이 발보다 앞으로 나갔습니다")

                            if knee_angle >= 155 and current_rep["bottom_angle"] is not None:
                                current_rep["end_ms"] = timestamp_ms
                                results.append(assess_rep(current_rep, len(results) + 1))
                                current_rep = None
                elif current_rep is not None and current_rep["withheld_reason"] is None:
                    current_rep["withheld_reason"] = "동작 중 관절이 감지되지 않아 일부 항목을 확인할 수 없음"

                for number, warning in enumerate(sorted(frame_warnings)):
                    draw_banner(frame, warning, 38 + number * 42)

                writer.write(frame)
                frame_index += 1
                if frame_index % 5 == 0:
                    progress_callback(
                        len(results),
                        int(frame_index * 1000 / fps),
                        int(frame_index * 100 / frame_limit) if frame_limit else 0,
                    )
    finally:
        capture.release()
        writer.release()

    if frame_index == 0 or not output_path.is_file() or output_path.stat().st_size == 0:
        raise ValueError("분석 결과 영상 프레임을 만들지 못했습니다.")
    usable_pose_ratio = usable_pose_frames / frame_index if frame_index else 0.0
    return results, frame_index, fps, usable_pose_ratio


class AnalysisWorker(QObject):
    progress = Signal(int, int, int)
    completed = Signal(str, object, int, float)
    failed = Signal(str)

    def __init__(self, input_path: Path, output_path: Path):
        super().__init__()
        self.input_path = input_path
        self.output_path = output_path
        self.stop_event = threading.Event()

    def stop(self):
        self.stop_event.set()

    def run(self):
        try:
            results, frame_count, fps, usable_pose_ratio = analyze_video(
                self.input_path, self.output_path, self.stop_event, self.progress.emit
            )
            self.completed.emit(
                str(self.output_path), results, round(frame_count / fps * 1000), usable_pose_ratio
            )
        except Exception as error:
            self.failed.emit(str(error))


def format_time(milliseconds: int) -> str:
    seconds = max(0, milliseconds // 1000)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


class PoseDemoWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("스쿼트 자세 분석 — PySide6 시안")
        self.resize(1100, 800)
        self.input_path: Path | None = None
        self.thread: QThread | None = None
        self.worker: AnalysisWorker | None = None
        self.dragging_seek = False

        root = QWidget()
        layout = QVBoxLayout(root)
        self.setCentralWidget(root)

        title = QLabel("스쿼트 영상 자세 분석")
        title.setStyleSheet("font-size: 24px; font-weight: 700;")
        layout.addWidget(title)
        note = QLabel(
            "발표 시연용 업로드 영상 화면 · 실제 프로그램은 웹캠으로 직접 촬영합니다 (D01).\n"
            "판정 임계값은 임시값이며 D06/Q06의 확정 규칙을 대신하지 않습니다."
        )
        note.setStyleSheet("color: #8a5a00;")
        layout.addWidget(note)

        actions = QHBoxLayout()
        self.open_button = QPushButton("영상 선택")
        self.start_button = QPushButton("분석 시작")
        self.stop_button = QPushButton("분석 종료")
        self.stop_button.setEnabled(False)
        self.open_button.clicked.connect(self.choose_video)
        self.start_button.clicked.connect(self.start_analysis)
        self.stop_button.clicked.connect(self.stop_analysis)
        actions.addWidget(self.open_button)
        actions.addWidget(self.start_button)
        actions.addWidget(self.stop_button)
        layout.addLayout(actions)

        self.file_label = QLabel("선택한 영상이 없습니다.")
        layout.addWidget(self.file_label)
        layout.addWidget(QLabel("촬영 중 표시: 완료 횟수와 진행 상태만 표시합니다 (D04)."))
        self.progress_label = QLabel("대기 중")
        layout.addWidget(self.progress_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        layout.addWidget(self.progress_bar)

        self.video_widget = QVideoWidget()
        self.video_widget.setMinimumHeight(380)
        layout.addWidget(self.video_widget, 1)
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_widget)
        self.player.positionChanged.connect(self.update_position)
        self.player.durationChanged.connect(self.update_duration)
        self.player.errorOccurred.connect(self.player_error)

        playback = QHBoxLayout()
        self.play_button = QPushButton("재생")
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self.toggle_play)
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 0)
        self.seek_slider.sliderPressed.connect(self.begin_seek)
        self.seek_slider.sliderReleased.connect(self.finish_seek)
        self.seek_slider.sliderMoved.connect(self.seek_to)
        self.time_label = QLabel("00:00 / 00:00")
        playback.addWidget(self.play_button)
        playback.addWidget(self.seek_slider, 1)
        playback.addWidget(self.time_label)
        layout.addLayout(playback)

        layout.addWidget(QLabel("분석 결과 및 근거 구간 (D01, D11)"))
        self.results_table = QTableWidget(0, 5)
        self.results_table.setHorizontalHeaderLabels(
            ["반복", "항목", "결과", "근거 구간", "설명 / 판단 보류 이유"]
        )
        self.results_table.horizontalHeader().setStretchLastSection(True)
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.results_table, 1)
        self.session_notice = QLabel()
        self.session_notice.setWordWrap(True)
        self.session_notice.setStyleSheet(
            "background-color: #fff4d6; color: #7a3e00; "
            "border: 1px solid #f0c36d; border-radius: 5px; padding: 10px;"
        )
        self.session_notice.hide()
        layout.addWidget(self.session_notice)

        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background-color: #f7f8fa;
                color: #1f2937;
                font-family: "Segoe UI";
                font-size: 14px;
            }
            QLabel { color: #1f2937; background-color: transparent; }
            QPushButton {
                background-color: #2563eb;
                color: #ffffff;
                border: none;
                border-radius: 5px;
                padding: 8px 14px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #1d4ed8; }
            QPushButton:disabled {
                background-color: #cbd5e1;
                color: #475569;
            }
            QProgressBar {
                color: #1f2937;
                background-color: #e2e8f0;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                text-align: center;
            }
            QProgressBar::chunk { background-color: #2563eb; border-radius: 3px; }
            QTableWidget {
                background-color: #ffffff;
                alternate-background-color: #f1f5f9;
                color: #1f2937;
                gridline-color: #cbd5e1;
                selection-background-color: #bfdbfe;
                selection-color: #1f2937;
            }
            QHeaderView::section {
                background-color: #e2e8f0;
                color: #1f2937;
                padding: 6px;
                border: 1px solid #cbd5e1;
                font-weight: 600;
            }
            """
        )

    def choose_video(self):
        file_name, _ = QFileDialog.getOpenFileName(
            self, "분석할 영상 선택", "", "Video files (*.mp4 *.mov *.avi *.mkv)"
        )
        if not file_name:
            return
        self.input_path = Path(file_name)
        self.file_label.setText(str(self.input_path))
        self.start_button.setEnabled(True)
        self.results_table.setRowCount(0)
        self.session_notice.hide()
        self.play_button.setEnabled(False)
        self.player.stop()

    def start_analysis(self):
        if self.input_path is None:
            QMessageBox.information(self, "영상 선택", "먼저 분석할 영상을 선택해 주세요.")
            return
        RESULT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = RESULT_DIR / f"{self.input_path.stem}_analyzed_{stamp}.mp4"

        self.results_table.setRowCount(0)
        self.session_notice.hide()
        self.progress_bar.setValue(0)
        self.progress_label.setText("분석 중 · 완료 0회 · 최대 5회 또는 영상 기준 60초")
        self.open_button.setEnabled(False)
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)

        self.thread = QThread(self)
        self.worker = AnalysisWorker(self.input_path, output_path)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.update_progress)
        self.worker.completed.connect(self.analysis_complete)
        self.worker.failed.connect(self.analysis_failed)
        self.worker.completed.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.thread.finished.connect(self.cleanup_worker)
        self.thread.start()

    def stop_analysis(self):
        if self.worker is not None:
            self.worker.stop()
            self.stop_button.setEnabled(False)
            self.progress_label.setText("분석 종료 요청 중…")

    def update_progress(self, reps: int, elapsed_ms: int, percent: int):
        self.progress_label.setText(
            f"분석 중 · 완료 {reps}회 · 영상 시간 {format_time(elapsed_ms)} / 최대 01:00"
        )
        self.progress_bar.setValue(max(0, min(percent, 100)))

    def analysis_complete(
        self, output_path: str, results: list[RepResult], elapsed_ms: int, usable_pose_ratio: float
    ):
        self.player.setSource(QUrl.fromLocalFile(output_path))
        self.play_button.setEnabled(True)
        self.open_button.setEnabled(True)
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.progress_bar.setValue(100)
        self.progress_label.setText(
            f"분석 완료 · 반복 {len(results)}회 · 처리 구간 {format_time(elapsed_ms)}"
        )
        self.populate_results(results)
        self.show_session_guidance(results, usable_pose_ratio)

    def show_session_guidance(self, results: list[RepResult], usable_pose_ratio: float):
        core_items = {"depth", "trunk_lean"}
        core_assessments = [
            assessment
            for rep in results
            for assessment in rep.assessments
            if assessment.item in core_items
        ]
        withheld_core_count = sum(
            assessment.status == "판단 보류" for assessment in core_assessments
        )
        withheld_core_ratio = (
            withheld_core_count / len(core_assessments) if core_assessments else 0.0
        )
        if usable_pose_ratio < SESSION_VISIBILITY_MIN_RATIO:
            message = (
                "영상에서 핵심 관절(어깨·엉덩이·무릎·발목·발끝)이 충분히 보이지 않은 장면이 많아 "
                f"반복 횟수와 자세 결과를 신뢰하기 어렵습니다. 관절이 보인 프레임 비율은 "
                f"약 {usable_pose_ratio:.0%}입니다(시안 임시 기준: {SESSION_VISIBILITY_MIN_RATIO:.0%}). "
                "장애물을 치우고 전신이 보이도록 촬영한 영상으로 다시 확인해 주세요."
            )
        elif not results:
            message = (
                "스쿼트 반복을 확인하지 못했습니다. 전신과 관절이 잘 보이도록 "
                "장애물과 카메라 위치를 확인한 뒤 다시 촬영해 주세요. "
                "이 화면은 발표용 업로드 영상 시안이므로 새 영상을 선택해 다시 분석할 수 있습니다."
            )
        elif (
            not core_assessments
            or withheld_core_ratio >= SESSION_WITHHELD_CORE_MIN_RATIO
        ):
            message = (
                f"핵심 자세 항목 {withheld_core_count}/{len(core_assessments)}개를 판단 보류해 "
                f"정보가 부족합니다(시안 임시 기준: {SESSION_WITHHELD_CORE_MIN_RATIO:.0%} 이상). "
                "전신과 엉덩이·무릎·발목이 잘 보이도록 카메라 위치와 조명을 확인한 뒤 "
                "다시 촬영해 주세요."
            )
        else:
            self.session_notice.hide()
            return
        self.session_notice.setText("재촬영 안내 (D11): " + message)
        self.session_notice.show()

    def analysis_failed(self, message: str):
        self.open_button.setEnabled(True)
        self.start_button.setEnabled(self.input_path is not None)
        self.stop_button.setEnabled(False)
        self.session_notice.hide()
        self.progress_label.setText("분석 오류")
        QMessageBox.critical(self, "분석 실패", message)

    def populate_results(self, results: list[RepResult]):
        rows = []
        for rep in results:
            for assessment in rep.assessments:
                rows.append((rep.rep_index, assessment))
        self.results_table.setRowCount(len(rows))
        for row, (rep_index, item) in enumerate(rows):
            evidence = f"{format_time(item.start_ms)}–{format_time(item.end_ms)}"
            values = [str(rep_index), item.item, item.status, evidence, item.explanation]
            for column, value in enumerate(values):
                self.results_table.setItem(row, column, QTableWidgetItem(value))
        self.results_table.resizeColumnsToContents()

    def cleanup_worker(self):
        if self.worker is not None:
            self.worker.deleteLater()
        if self.thread is not None:
            self.thread.deleteLater()
        self.worker = None
        self.thread = None

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self.play_button.setText("재생")
        else:
            self.player.play()
            self.play_button.setText("일시정지")

    def update_position(self, position: int):
        if not self.dragging_seek:
            self.seek_slider.setValue(position)
        self.time_label.setText(f"{format_time(position)} / {format_time(self.player.duration())}")

    def update_duration(self, duration: int):
        self.seek_slider.setRange(0, max(0, duration))
        self.time_label.setText(f"{format_time(self.player.position())} / {format_time(duration)}")

    def begin_seek(self):
        self.dragging_seek = True

    def finish_seek(self):
        self.dragging_seek = False
        self.player.setPosition(self.seek_slider.value())

    def seek_to(self, position: int):
        self.player.setPosition(position)

    def player_error(self, _error, message: str):
        if message:
            self.progress_label.setText(f"영상 재생 오류: {message}")


def main():
    app = QApplication(sys.argv)
    window = PoseDemoWindow()
    window.show()
    if not MODEL_PATH.is_file():
        QMessageBox.information(
            window,
            "모델 파일 안내",
            "영상 분석을 위해 다음 파일이 필요합니다.\n" + str(MODEL_PATH),
        )
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
