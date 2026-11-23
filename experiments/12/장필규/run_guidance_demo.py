"""웹캠 없이 촬영 안내와 글자 크기를 확인한다. 실제 반복 인식 검사가 아니다.

    python experiments/12/장필규/run_guidance_demo.py
    python experiments/12/장필규/run_guidance_demo.py --verify

화면 아래 버튼으로 예시 상태를 바꾼다. --verify는 화면을 띄우지 않고 경계값과
인식 상태별 안내를 검사하여 촬영안내_확인.csv에 남긴다. 거리 가독성은 직접 확인한다.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="촬영 안내·큰 횟수 표시 확인용 예시 화면")
    parser.add_argument("--verify", action="store_true", help="안내 조건 자동 검사")
    args = parser.parse_args()
    if args.verify:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton
    from src.application.usecases.preview import PreviewFrame, PreviewPoint
    from src.presentation.capture_screen import CaptureWindow

    app = QApplication(sys.argv[:1])
    window = CaptureWindow(object())
    window.setWindowTitle("12주차 촬영 안내 확인용 — 예시 데이터")
    window.start_button.hide()
    window.stop_button.hide()
    width, height = 160, 240
    image = bytes((38, 45, 55)) * (width * height)

    def show_example(state: str, elapsed_ms: int, found: bool, count: int = 3) -> None:
        window._show_progress({
            "state": state, "elapsed_ms": elapsed_ms, "rep_count": count, "message": None,
        })
        window._show_preview(PreviewFrame(
            frame=0, time_ms=elapsed_ms, width=width, height=height,
            image_bgr=image, pose_time_ms=elapsed_ms,
            points=(PreviewPoint(11, 0.5, 0.3, 1.0),) if found else (), connections=(),
        ))

    if args.verify:
        cases = (
            ("초기 0ms 인식됨", "recording", 0, True, "가만히 서 주세요"),
            ("초기 1999ms 인식됨", "recording", 1999, True, "가만히 서 주세요"),
            ("경계 2000ms 인식됨", "recording", 2000, True, ""),
            ("촬영 중 미인식", "recording", 3000, False, "몸이 인식되지 않습니다"),
            ("초기 미인식 함께 안내", "recording", 1000, False, "몸이 인식되지 않습니다\n가만히 서 주세요"),
            ("인식 회복", "recording", 4000, True, ""),
            ("분석 중 안내 숨김", "analyzing", 1000, False, ""),
            ("오류 상태 안내 숨김", "error", 1000, False, ""),
        )
        rows = []
        for label, state, elapsed_ms, found, expected in cases:
            show_example(state, elapsed_ms, found)
            app.processEvents()
            actual = window.guidance_label.text()
            assert actual == expected, (label, actual, expected)
            assert window.guidance_label.isHidden() == (not bool(expected))
            assert window.count_label.isHidden() == (state != "recording")
            assert window.count_label.text() == "완료 횟수: 3회"
            rows.append({
                "확인": label, "상태": state, "경과_ms": elapsed_ms,
                "관절있음": found, "안내": actual.replace("\n", " / "), "통과": True,
            })
        output = Path(__file__).with_name("촬영안내_확인.csv")
        with output.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        window.close()
        print(f"촬영 안내 {len(rows)}건 통과. 거리 가독성은 확인하지 않음. 결과: {output.name}")
        return 0

    window.title_label.setText("촬영 안내 확인용 · 예시 횟수")
    examples = QHBoxLayout()
    window.centralWidget().layout().addLayout(examples)
    for label, values in (
        ("초기 2초", ("recording", 1000, True)),
        ("몸 인식 안 됨", ("recording", 3000, False)),
        ("두 안내 함께", ("recording", 1000, False)),
        ("인식됨", ("recording", 3000, True)),
    ):
        button = QPushButton(label)
        button.clicked.connect(lambda _checked=False, values=values: show_example(*values))
        examples.addWidget(button)
    show_example("recording", 1000, True)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
