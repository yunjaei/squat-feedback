"""PySide6 별도 환경에서 빈 창 실행을 확인하는 최소 예제."""

import sys

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow


app = QApplication(sys.argv)
window = QMainWindow()
window.setWindowTitle("PySide6 빈 창 확인")
window.resize(640, 400)
window.setStyleSheet(
    """
    QMainWindow { background-color: #f7f8fa; }
    QLabel {
        color: #1f2937;
        background-color: transparent;
        font-family: "Segoe UI";
        font-size: 18px;
        padding: 24px;
    }
    """
)
window.setCentralWidget(QLabel("별도 가상환경에서 PySide6 창이 실행되었습니다."))
window.show()
sys.exit(app.exec())
