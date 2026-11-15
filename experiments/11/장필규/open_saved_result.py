"""촬영·재분석 없이 녹화 MP4와 약속서 8절의 분석 JSON을 다시 표시한다.

저장소 맨 위에서 실행:
    python experiments/11/장필규/open_saved_result.py --video "영상.mp4" --analysis "영상_analysis.json"

확인용 JSON은 samples/analysis_report.json도 사용할 수 있다.
⑤·⑥ 채점용 촬영 파일은 이번 화면 확인에 사용하지 않는다.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load_report(path: Path) -> dict:
    """JSON 읽기는 화면 밖에서 하고 약속서의 이름을 그대로 넘긴다."""
    with path.open(encoding="utf-8-sig") as file:
        report = json.load(file)
    if not isinstance(report, dict):
        raise ValueError("분석 결과는 약속서 8절 형식의 객체여야 합니다.")
    progress = report.get("progress")
    if not isinstance(progress, dict) or progress.get("state") not in {"done", "error"}:
        raise ValueError("progress.state가 done 또는 error인 분석 결과가 필요합니다.")
    if not isinstance(report.get("repetitions"), list):
        raise ValueError("분석 결과의 repetitions 목록이 없습니다.")
    assessments = report.get("assessments")
    if not isinstance(assessments, list) or any(
        not isinstance(item, dict) for item in assessments
    ):
        raise ValueError("분석 결과의 assessments 목록을 확인해 주세요.")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="저장된 스쿼트 결과와 녹화 영상 다시 열기")
    parser.add_argument("--video", type=Path, required=True, help="다시 재생할 녹화 MP4 위치")
    parser.add_argument("--analysis", type=Path, required=True, help="같은 촬영의 _analysis.json 위치")
    args = parser.parse_args(argv)
    video = args.video.expanduser().resolve()
    analysis = args.analysis.expanduser().resolve()
    if not video.is_file():
        parser.error(f"녹화 영상을 찾을 수 없습니다: {video}")
    try:
        report = load_report(analysis)
    except (OSError, ValueError) as error:
        parser.error(f"분석 결과를 읽지 못했습니다: {error}")

    from PySide6.QtWidgets import QApplication
    from src.presentation.result_screen import ResultWindow

    app = QApplication(sys.argv[:1])
    # JSON의 원래 PC 경로 대신 사용자가 지정한 로컬 MP4를 연결한다.
    window = ResultWindow(
        report["progress"], report["assessments"], video, view_only=True
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
