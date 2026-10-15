"""별도 가상환경에서 PySide6 노트북 카메라 미리보기를 확인하는 예제."""

import sys

from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class CameraPreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PySide6 카메라 미리보기 확인")
        self.resize(800, 600)

        self.video_widget = QVideoWidget()
        self.video_widget.setMinimumSize(640, 360)
        self.status_label = QLabel("카메라 장치를 확인하는 중입니다.")
        self.status_label.setWordWrap(True)

        self.start_button = QPushButton("카메라 화면 시작")
        self.stop_button = QPushButton("카메라 화면 종료")
        self.stop_button.setEnabled(False)
        self.start_button.clicked.connect(self.start_camera)
        self.stop_button.clicked.connect(self.stop_camera)

        buttons = QHBoxLayout()
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)

        layout = QVBoxLayout()
        layout.addWidget(QLabel("노트북 카메라 실시간 표시 확인"))
        layout.addWidget(self.video_widget, 1)
        layout.addLayout(buttons)
        layout.addWidget(self.status_label)
        layout.addWidget(
            QLabel(
                "이 확인은 PySide6의 카메라 화면 표시 기능만 봅니다. "
                "측면 촬영이나 스쿼트 분석 검증은 아닙니다."
            )
        )

        root = QWidget()
        root.setLayout(layout)
        self.setCentralWidget(root)

        self.camera = None
        self.capture_session = QMediaCaptureSession(self)
        devices = QMediaDevices.videoInputs()
        if devices:
            self.camera = QCamera(self)
            self.camera.setCameraDevice(devices[0])
            self.capture_session.setCamera(self.camera)
            self.capture_session.setVideoOutput(self.video_widget)
            self.status_label.setText(
                f"카메라 장치를 찾았습니다: {devices[0].description()} "
                "‘카메라 화면 시작’을 눌러 영상이 실시간으로 보이는지 확인하세요."
            )
        else:
            self.start_button.setEnabled(False)
            self.status_label.setText(
                "사용 가능한 카메라 장치를 찾지 못했습니다. "
                "카메라가 연결되어 있고 Windows 카메라 권한이 허용되어 있는지 확인하세요."
            )

        self.setStyleSheet(
            "QMainWindow, QWidget { background: #f7f8fa; color: #1f2937; "
            "font-family: 'Segoe UI'; font-size: 14px; }"
            "QPushButton { background: #2563eb; color: white; padding: 8px 14px; "
            "border: 0; border-radius: 5px; }"
            "QPushButton:disabled { background: #cbd5e1; color: #475569; }"
        )

    def start_camera(self):
        if self.camera is None:
            return
        self.camera.start()
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.status_label.setText(
            "카메라 시작을 요청했습니다. 위 화면에 실제 영상이 나타나는지 확인하세요."
        )

    def stop_camera(self):
        if self.camera is not None:
            self.camera.stop()
        self.start_button.setEnabled(self.camera is not None)
        self.stop_button.setEnabled(False)
        self.status_label.setText("카메라 화면을 종료했습니다.")

    def closeEvent(self, event):
        self.stop_camera()
        event.accept()


def main():
    app = QApplication(sys.argv)
    window = CameraPreviewWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
