"""①·②만 다시 열어 저장값 표시와 근거 구간 재생을 자동으로 확인한다.

    python experiments/11/장필규/verify_saved_results.py --folder "①·② 파일 폴더"

화면을 띄우지 않는 검사다. 실제 장면·글자 가독성은 직접 실행으로 따로 확인한다.
⑤·⑥은 파일 목록에 넣지 않고 열지 않는다.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from open_saved_result import load_report


def main() -> int:
    parser = argparse.ArgumentParser(description="①·② 저장 결과와 재생 상태 자동 확인")
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtMultimedia import QMediaPlayer
    from PySide6.QtWidgets import QApplication
    from src.presentation.result_screen import ResultWindow

    app = QApplication(sys.argv[:1])
    rows = []

    def wait_until(condition) -> None:
        deadline = time.monotonic() + 8  # 임시값: 검사에서 영상 로딩·구간 재생을 기다리는 최대 시간
        while not condition():
            app.processEvents()
            if time.monotonic() >= deadline:
                raise AssertionError("영상 로딩 또는 근거 구간 재생이 제한 시간 안에 끝나지 않았습니다.")
            time.sleep(0.01)  # 임시값: 검사 상태 확인 간격

    for stem in ("01_start_marker_normal", "02_heel_lift"):
        video = (args.folder / f"{stem}.mp4").resolve()
        if not video.is_file():
            raise FileNotFoundError(video)
        report = load_report(args.folder / f"{stem}_analysis.json")
        window = ResultWindow(
            report["progress"], report["assessments"], video, view_only=True
        )
        try:
            window.show()
            app.processEvents()
            assert window._progress == report["progress"]
            assert window._assessments == report["assessments"]
            assert window.results_table.rowCount() == len(report["assessments"])
            assert window.analyze_button.isHidden() and window.open_video_button.isHidden()
            assert window.results_table.isColumnHidden(3)
            # 실제 표의 행을 입력 결과에 대응시켜 시간순·내용·버튼 연결을 확인한다.
            displayed = []
            for index in range(window.results_table.rowCount()):
                table = window.results_table
                matches = [
                    assessment for assessment in report["assessments"]
                    if table.item(index, 0).text() == f"{assessment['rep_index']}회"
                    and table.item(index, 4).text() == assessment["reason"]
                ]
                assert len(matches) == 1, "화면의 반복·설명이 원본 평가 한 항목과 대응해야 합니다."
                displayed.append(matches[0])
            times = [(item["evidence"]["start_ms"], item["evidence"]["end_ms"]) for item in displayed]
            assert all(first <= second for first, second in zip(times, times[1:]))
            window.measurement_checkbox.setChecked(True)
            assert not window.results_table.isColumnHidden(3)
            window.measurement_checkbox.setChecked(False)
            wait_until(lambda: window.player.duration() > 0)
            assert Path(window.player.source().toLocalFile()) == video

            # 처음·중간·마지막 3행과 영상 끝난 뒤의 구간 재생을 확인한다.
            targets = (0, len(report["assessments"]) // 2, len(report["assessments"]) - 1, 0)
            for number, index in enumerate(targets):
                if number == 3:
                    window.player.setPosition(max(0, window.player.duration() - 100))
                    window.player.play()
                    wait_until(lambda: window.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia)
                assessment = displayed[index]
                evidence = assessment["evidence"]
                positions = []
                window.player.positionChanged.connect(positions.append)
                try:
                    button = window.results_table.cellWidget(index, 5)
                    assert button.isEnabled()
                    button.click()
                    wait_until(lambda: (
                        window._pending_segment is None
                        and window._segment_end_ms is None
                        and window.player.playbackState() == QMediaPlayer.PlaybackState.PausedState
                    ))
                    assert evidence["start_ms"] in positions
                    assert window.player.position() == evidence["end_ms"]
                    assert window.play_button.text() == "재생"
                    assert window.video_label.text() == f"녹화 영상: {video.name}"
                    assert report["assessments"] == window._assessments
                    rows.append({
                        "영상": stem,
                        "확인": "영상 끝난 뒤 재생" if number == 3 else "근거 구간 재생",
                        "반복": assessment["rep_index"], "항목": assessment["item"],
                        "시작_ms": evidence["start_ms"], "끝_ms": evidence["end_ms"],
                        "정지위치_ms": window.player.position(), "저장값_유지": True,
                    })
                finally:
                    window.player.positionChanged.disconnect(positions.append)
        finally:
            window.close()
            app.processEvents()

    output = Path(__file__).with_name("근거구간_확인.csv")
    with output.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"①·② 저장값 표시 및 근거 구간 재생 {len(rows)}건 확인: {output.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
