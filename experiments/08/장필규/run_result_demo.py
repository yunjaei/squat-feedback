"""samples의 진행·평가 JSON을 화면에 띄우는 실행 스크립트."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.presentation.result_screen import ResultWindow


def _read_json(path: Path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def main() -> int:
    progress = _read_json(ROOT / "samples" / "progress.json")
    assessments = _read_json(ROOT / "samples" / "assessment.json")
    video_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None

    app = QApplication([sys.argv[0]])
    window = ResultWindow(progress, assessments, video_path)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
