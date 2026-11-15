"""10주차의 3초 대기 분석 중 닫기 차단과 화면 타이머를 확인한다.

    python experiments/11/장필규/verify_analysis_close.py

촬영은 생략하고 CaptureFlow에 촬영 완료 상태를 넘긴다. 임시 MP4와 6주차
좌표를 쓰며, 실제 장치와 11주차 촬영 파일은 열지 않는다. 화면을 띄우지 않는
검사이므로 실제 창 이동·크기 변경은 직접 실행 확인과 구분한다.
타이머 횟수는 실행 환경과 스케줄링에 따라 달라지며 98로 고정하지 않는다.
"""

from __future__ import annotations

import csv
import os
import runpy
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    import cv2
    import numpy as np
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from src.application.usecases.analyze_squat import AnalyzeSquat
    from src.presentation.capture_flow import CaptureFlow

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    demo = runpy.run_path(str(ROOT / "experiments/10/장필규/run_capture_flow.py"))
    frames = demo["_load_frames"](demo["POSE_PATH"])
    results = []

    with tempfile.TemporaryDirectory(prefix="week11-close-check-") as folder:
        video = Path(folder) / "sample.mp4"
        # 임시값: 8초짜리 검은 시험 영상. 분석 입력은 6주차 좌표를 사용한다.
        writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 30, (160, 240))
        if not writer.isOpened():
            raise OSError("검사용 임시 MP4를 만들지 못했습니다.")
        try:
            for _ in range(240):
                writer.write(np.zeros((240, 160, 3), dtype=np.uint8))
        finally:
            writer.release()

        class FailingAnalysis:
            def run(self, _path: str) -> None:
                raise RuntimeError("확인용 분석 오류")

        for scenario in ("3초 대기 분석", "분석 오류"):
            analyzer = (
                AnalyzeSquat(demo["RecordedCsvReader"](frames), side="left")
                if scenario == "3초 대기 분석" else FailingAnalysis()
            )
            # 촬영 화면은 시작하지 않고 촬영 완료 뒤의 분석·결과 흐름만 검사한다.
            flow = CaptureFlow(object(), analyzer)
            state = {"ticks": 0, "close_attempted": False, "close_blocked": False,
                     "notice_visible": False, "completed": False}
            errors = []
            started = time.monotonic()
            heartbeat = QTimer()
            heartbeat.setInterval(30)  # 임시값: 화면 이벤트 흐름의 타이머 주기

            def tick() -> None:
                state["ticks"] += 1

            def try_close() -> None:
                state["close_attempted"] = True
                state["close_blocked"] = not flow.result_window.close()
                state["notice_visible"] = flow.result_window.close_notice_label.isVisible()

            def completed(report: dict) -> None:
                try:
                    state["completed"] = True
                    expected = "done" if scenario == "3초 대기 분석" else "error"
                    assert report["progress"]["state"] == expected
                    assert not flow._analysis_worker.isRunning()
                    if scenario == "3초 대기 분석":
                        assert state["close_attempted"] and state["close_blocked"]
                        assert state["notice_visible"] and state["ticks"] > 0
                    assert not flow.result_window.close_notice_label.isVisible()
                    assert flow.result_window.close()
                    results.append({
                        "확인": scenario,
                        "타이머주기_ms": 30,
                        "타이머횟수": state["ticks"],
                        "경과_ms": round((time.monotonic() - started) * 1000),
                        "닫기시도": state["close_attempted"],
                        "닫기차단": state["close_blocked"],
                        "차단안내표시": state["notice_visible"],
                        "분석상태": report["progress"]["state"],
                        "스레드종료": flow._analysis_worker.isFinished(),
                        "완료후정상닫기": True,
                    })
                except Exception as error:
                    errors.append(str(error) or type(error).__name__)
                finally:
                    app.quit()

            heartbeat.timeout.connect(tick)
            flow.analysis_completed.connect(completed)
            close_timer = QTimer()
            close_timer.setSingleShot(True)
            close_timer.timeout.connect(try_close)
            watchdog = QTimer()
            watchdog.setSingleShot(True)
            watchdog.timeout.connect(app.quit)
            watchdog.start(12000)  # 임시값: 검사만 종료하는 최대 대기 시간
            flow._on_recording_finished(({"rep_count": 2, "elapsed_ms": 8000}, str(video)))
            heartbeat.start()
            if scenario == "3초 대기 분석":
                close_timer.start(200)  # 임시값: 분석 시작 200ms 뒤 닫기를 시도
            app.exec()
            heartbeat.stop()
            close_timer.stop()
            watchdog.stop()
            if not state["completed"]:
                # 실패 경로에서 실행 중인 QThread를 버리지 않도록 정리한다.
                flow._analysis_worker.wait()
                flow.result_window.set_analysis_running(False)
                flow.result_window.close()
                raise AssertionError("제한 시간 안에 분석 결과를 받지 못했습니다.")
            if errors:
                raise AssertionError("; ".join(errors))
            app.processEvents()

    output = Path(__file__).with_name("분석중_닫기_확인.csv")
    with output.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    for row in results:
        print(f"{row['확인']}: 타이머 {row['타이머횟수']}회, {row['경과_ms']}ms, 정상 닫기 확인")
    print(f"결과: {output.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
