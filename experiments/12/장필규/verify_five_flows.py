"""실제 run_app을 매번 새 프로세스로 켜 영상·압력 재생 흐름을 5회 검사한다.

    python experiments/12/장필규/verify_five_flows.py --video "720×1280 세로 사본.mp4"

부품·종료 정책·분석 기준은 바꾸지 않는다. 실험에서 촬영 시작 버튼을 누르고
근거 버튼 1개를 재생한 뒤 창을 닫는다. 화면은 띄우지 않으며 타이머 최대 간격과
재생 상태·위치를 기록한다. 실제 가독성·장면 일치의 직접 관찰을 대신하지 않는다.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
RESULT = Path(__file__).with_name("전체흐름_5회_자동확인.csv")


def run_trial(args) -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QTimer
    from PySide6.QtMultimedia import QMediaPlayer
    from PySide6.QtWidgets import QApplication
    from src.bootstrap import run_app

    row = {"회차": args.trial, "촬영상태": "시작 전", "촬영횟수": 0,
           "분석상태": "실행 전", "분석횟수": "", "근거시작_ms": "", "근거끝_ms": "",
           "근거정지위치_ms": "", "재생프레임수": 0, "근거재생후정지": False,
           "화면타이머횟수": 0, "타이머최대간격_ms": 0, "결과": "미완료", "안내": ""}
    original_build = run_app.build_flow
    started = time.monotonic()
    state = {"phase": "capture", "flow": None, "positions": [], "last_tick": None}
    timers = []

    def build_flow(options, alert):
        flow, record, recognizer = original_build(options, alert)
        state["flow"] = flow

        def finish(result: str, message: str = "") -> None:
            row["결과"] = result
            row["안내"] = message
            if flow.result_window is not None:
                flow.result_window.close()
            flow.capture_window.close()
            QApplication.instance().quit()

        def progress(values: dict) -> None:
            row["촬영상태"] = values["state"]
            row["촬영횟수"] = values["rep_count"]
            if values["state"] == "error":
                state["error"] = values.get("message") or "촬영 오류"

        def frame_received(frame) -> None:
            if frame.isValid():
                row["재생프레임수"] += 1

        def analysis(report: dict) -> None:
            values = report["progress"]
            row["분석상태"] = values["state"]
            row["분석횟수"] = values["rep_count"]
            if values["state"] != "done":
                state["error"] = values.get("message") or "분석 오류"
                return
            assessments = sorted(report["assessments"], key=lambda item: (
                item["evidence"]["start_ms"], item["evidence"]["end_ms"]
            ))
            if not assessments:
                state["error"] = "평가 결과가 없어 근거 구간을 재생하지 못함. 원인 확인하지 않음."
                return
            evidence = assessments[0]["evidence"]
            row["근거시작_ms"] = evidence["start_ms"]
            row["근거끝_ms"] = evidence["end_ms"]
            flow.result_window.player.positionChanged.connect(state["positions"].append)
            flow.result_window.player.videoSink().videoFrameChanged.connect(frame_received)
            state["phase"] = "loading"

        def tick() -> None:
            now = time.monotonic()
            last = state["last_tick"]
            state["last_tick"] = now
            row["화면타이머횟수"] += 1
            if last is not None:
                row["타이머최대간격_ms"] = max(row["타이머최대간격_ms"], round((now-last)*1000))
            if state.get("error"):
                capture_thread = flow.capture_window._capture_thread
                analysis_thread = flow._analysis_worker
                if ((capture_thread is None or capture_thread.isFinished())
                        and (analysis_thread is None or analysis_thread.isFinished())):
                    finish("실패", state["error"])
                return
            if state["phase"] == "loading":
                player = flow.result_window.player
                if player.error() != QMediaPlayer.Error.NoError:
                    finish("실패", player.errorString())
                elif player.duration() > 0:
                    state["phase"] = "playing"
                    flow.result_window.results_table.cellWidget(0, 5).click()
            elif state["phase"] == "playing":
                window = flow.result_window
                if (window._pending_segment is None and window._segment_end_ms is None
                        and window.player.playbackState() == QMediaPlayer.PlaybackState.PausedState):
                    row["근거정지위치_ms"] = window.player.position()
                    row["근거재생후정지"] = (
                        row["근거시작_ms"] in state["positions"]
                        and window.player.position() == row["근거끝_ms"]
                        and row["재생프레임수"] > 0
                    )
                    finish("완료" if row["근거재생후정지"] else "실패")

        flow.progress_updated.connect(progress)
        flow.analysis_completed.connect(analysis)
        timer = QTimer()
        timer.setInterval(30)  # 임시값: 실험의 화면 이벤트 응답 관찰 주기
        timer.timeout.connect(tick)
        timer.start()
        timers.append(timer)
        QTimer.singleShot(0, flow.capture_window.start_button.click)
        return flow, record, recognizer

    # 실제 부품 구성은 그대로 호출하고, 실험의 버튼 조작·관찰 신호만 붙인다.
    run_app.build_flow = build_flow
    try:
        exit_code = run_app.main([
            "--camera", str(args.video), "--rotation", "0", "--pressure", "replay",
            "--pressure-json", str(args.pressure_json), "--model", str(args.model),
            "--output-dir", str(args.output_dir),
        ])
    except Exception as error:
        row["결과"], row["안내"] = "실패", f"{type(error).__name__}: {error}"
        exit_code = 1
    finally:
        run_app.build_flow = original_build
        for timer in timers:
            timer.stop()
    row["종료코드"] = exit_code
    row["전체경과_ms"] = round((time.monotonic() - started) * 1000)
    (args.output_dir / "check.json").write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
    return exit_code


def main() -> int:
    parser = argparse.ArgumentParser(description="실제 영상·압력 재생 흐름 5회 자동 확인")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=ROOT / ".local/pose_landmarker_full.task")
    parser.add_argument("--pressure-json", type=Path,
                        default=ROOT / "experiments/09/서준영/pressure_l09_retake.json")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--result", type=Path, default=RESULT,
                        help="결과 표 저장 위치. 이전 검사 표를 보존할 때 지정한다.")
    parser.add_argument("--trial", type=int, default=0, help=argparse.SUPPRESS)
    args = parser.parse_args()
    for name in ("video", "model", "pressure_json"):
        path = getattr(args, name).expanduser().resolve()
        if not path.is_file():
            parser.error(f"파일을 찾을 수 없습니다: {path}")
        setattr(args, name, path)
    if args.trial:
        return run_trial(args)

    import cv2
    capture = cv2.VideoCapture(str(args.video))
    dimensions = (round(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), round(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    capture.release()
    if dimensions != (720, 1280):
        parser.error(f"720×1280 세로 사본이 필요합니다: {dimensions}")
    output = args.output_dir or Path.home() / "squat-feedback-records" / (
        "week12-auto-" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )
    output.mkdir(parents=True, exist_ok=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    source_hash = hashlib.sha256((ROOT / "src/presentation/capture_screen.py").read_bytes()).hexdigest()
    video_hash = hashlib.sha256(args.video.read_bytes()).hexdigest()
    rows = []
    for trial in range(1, 6):
        trial_dir = output / f"round_{trial:02d}"
        trial_dir.mkdir(exist_ok=False)
        command = [sys.executable, "-u", str(Path(__file__).resolve()),
                   "--video", str(args.video), "--model", str(args.model),
                   "--pressure-json", str(args.pressure_json), "--output-dir", str(trial_dir),
                   "--trial", str(trial)]
        print(f"{trial}/5회차 시작: {trial_dir}", flush=True)
        with (trial_dir / "console.txt").open("w", encoding="utf-8") as console:
            try:
                process = subprocess.run(command, cwd=ROOT, stdout=console, stderr=subprocess.STDOUT,
                                         env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"),
                                         timeout=180)  # 임시값: 실험 1회 최대 대기 시간
                return_code = process.returncode
            except subprocess.TimeoutExpired:
                return_code = "시간 초과"
        result_file = trial_dir / "check.json"
        row = json.loads(result_file.read_text(encoding="utf-8")) if result_file.is_file() else {
            "회차": trial, "결과": "실패", "안내": "결과를 받지 못함. console.txt 확인 필요."
        }
        row.update({"프로세스종료코드": return_code, "기준커밋": commit,
                    "화면코드_sha256": source_hash, "입력영상": args.video.name,
                    "입력영상_sha256": video_hash})
        rows.append(row)
        fields = list(dict.fromkeys(key for item in rows for key in item))
        with args.result.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(f"{trial}/5회차 {row['결과']}: {row.get('안내', '')}", flush=True)
    print(f"표: {args.result}\n원본 MP4·JSON·로그·콘솔 보관: {output}", flush=True)
    return 0 if all(row["결과"] == "완료" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
