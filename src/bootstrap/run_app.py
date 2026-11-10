"""첫 연결 실행 파일: 실제 부품을 만들어 촬영 → 분석 → 결과 화면을 한 번에 돌린다.

저장소 맨 위 폴더에서 실행한다.
    python -m src.bootstrap.run_app --pressure replay       # 웹캠 + 가짜 압력 센서(L09 기록 재생)
    python -m src.bootstrap.run_app                         # 웹캠 + 실제 압력 센서(Snowforce3)
    python -m src.bootstrap.run_app --buzzer-port COM3      # 부저까지 연결
    python -m src.bootstrap.run_app --help                  # 고를 수 있는 값 전체

이 파일은 부품을 만들어 넘기기만 한다(아키텍처 2절). 촬영 끝 → 분석 → 결과 화면 전환은 화면의
CaptureFlow가, 종료 판단·분석·들림 알림은 응용 UseCase가 맡는다.
촬영 한 번이 끝나면 --output-dir 폴더에 세션 번호로 시작하는 파일 4개가 생긴다(_save_alert·_save_analysis 참고).
결과 저장(Repository)은 Q13 결정 전이라, 그때까지 이 파일이 JSON으로 남긴다.
"""

import argparse
import json
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from src.adapters.device.heel_buzzer import HeelBuzzer
from src.adapters.pose.live_pose import PoseRecognizer
from src.adapters.pose.pose_landmarker import SavedVideoPoseReader
from src.adapters.pressure.snowforce_tcp import SnowForcePressureSource
from src.adapters.video.camera import Camera
from src.adapters.video.recorder import Recorder
from src.application.usecases.analyze_squat import AnalyzeSquat
from src.application.usecases.heel_lift_alert import HeelLiftAlert, HeelLiftSummary
from src.application.usecases.record_squat import RecordSquat
from src.bootstrap.replay_pressure import ReplayPressureSource
from src.presentation.capture_flow import CaptureFlow

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = Path.home() / "Downloads" / "pose_landmarker_full.task"
DEFAULT_OUTPUT = Path.home() / "squat-feedback-records"
DEFAULT_REPLAY = ROOT / "experiments" / "09" / "서준영" / "pressure_l09_retake.json"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="스쿼트 촬영 → 분석 → 결과 화면(첫 연결)")
    parser.add_argument("--camera", default="0",
                        help="웹캠 번호(기본 0). 웹캠 대신 영상 파일 위치를 넣어 시험할 수도 있다")
    parser.add_argument("--rotation", type=int, default=90, choices=(0, 90, -90, 180),
                        help="웹캠 장면을 시계 방향으로 돌리는 각도(기본 90). 미리보기가 거꾸로 서면 -90")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL,
                        help=f"MediaPipe 모델 파일(기본 {DEFAULT_MODEL})")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT,
                        help=f"녹화 영상·결과 파일을 둘 폴더(기본 {DEFAULT_OUTPUT})")
    parser.add_argument("--pressure", choices=("snowforce", "replay", "none"), default="snowforce",
                        help="snowforce: 실제 센서(Snowforce3를 켜 둔다), replay: 압력 기록 재생, none: 센서 없음")
    parser.add_argument("--pressure-json", type=Path, default=DEFAULT_REPLAY,
                        help="--pressure replay일 때 재생할 압력 기록(기본 서준영 L09 재촬영 기록)")
    parser.add_argument("--buzzer-port", default=None,
                        help="부저 아두이노의 COM 포트(예: COM3). 넣지 않으면 부저 없이 들림만 기록한다")
    return parser.parse_args(argv)


def _camera_source(value: str) -> int | Path:
    return int(value) if value.isdigit() else Path(value)


def build_heel_alert(args: argparse.Namespace) -> HeelLiftAlert | None:
    if args.pressure == "none":
        return None
    source = (ReplayPressureSource(args.pressure_json) if args.pressure == "replay"
              else SnowForcePressureSource())
    buzzer = HeelBuzzer(args.buzzer_port) if args.buzzer_port else None
    return HeelLiftAlert(source, buzzer)


def build_flow(args: argparse.Namespace, heel_alert: HeelLiftAlert | None) -> tuple[CaptureFlow, RecordSquat, PoseRecognizer]:
    """부품을 만들어 촬영하기·분석하기·화면 흐름에 넘긴다. 모델 파일이 없으면 FileNotFoundError."""
    recognizer = PoseRecognizer(args.model)
    record_squat = RecordSquat(
        Camera(_camera_source(args.camera), rotation=args.rotation),
        Recorder(args.output_dir),
        recognizer,
        side="left",  # 카메라는 사용자 왼쪽(D38)
        heel_alert=heel_alert,
    )
    analyze_squat = AnalyzeSquat(SavedVideoPoseReader(args.model), side="left")
    return CaptureFlow(record_squat, analyze_squat), record_squat, recognizer


def _save_alert(video_path: str, heel_lift: HeelLiftSummary) -> list[Path]:
    """촬영이 끝나 영상을 마감한 순간에 압력 기록과 들림 알림 결과를 녹화 영상 옆에 남긴다.

    분석과 따로 남겨, 분석이 실패하거나 분석 중에 창을 닫아도 센서 기록은 남게 한다.
    <세션>.mp4            녹화 영상(녹화 부품이 만든다)
    <세션>_pressure.json  압력 기록(약속서 6절, 시각은 녹화 첫 장면 기준)
    <세션>_alert.json     본인 기준값, 들림 감지 시각, 부저 ACK 시각, 알림이 꺼진 이유
    """
    video = Path(video_path)
    pressure = video.with_name(f"{video.stem}_pressure.json")
    pressure.write_text(json.dumps([frame.to_dict() for frame in heel_lift.frames],
                                   separators=(",", ":")) + "\n", encoding="utf-8")
    alert = video.with_name(f"{video.stem}_alert.json")
    alert.write_text(json.dumps({
        "baseline": heel_lift.baseline,
        "lift_ms": list(heel_lift.lift_ms),
        "acked_ms": list(heel_lift.acked_ms),
        "message": heel_lift.message,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return [pressure, alert]


def _save_analysis(video_path: str, report: dict) -> Path:
    """분석이 끝나면 <세션>_analysis.json(약속서 2·3·4절, 결과 화면이 받은 것과 같다)을 남긴다.

    분석이 오류로 끝나면 report의 video_path는 null이므로(약속서 8절) 촬영하기가 마감한 영상 위치를 받는다.
    오류 결과도 남겨 무엇이 실패했는지 볼 수 있게 한다.
    """
    video = Path(video_path)
    analysis = video.with_name(f"{video.stem}_analysis.json")
    analysis.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return analysis


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.model.is_file():
        print(f"MediaPipe 모델 파일이 없습니다: {args.model}\n--model로 위치를 알려 주세요.")
        return 1

    heel_alert = build_heel_alert(args)
    if heel_alert is not None:
        print("압력 센서·부저에 연결하는 중입니다. 부저는 몇 초 걸립니다.")
        sensor_ready = heel_alert.prepare()
        print(f"압력 센서 연결: {'됨' if sensor_ready else '안 됨'}, 부저: {args.buzzer_port or '쓰지 않음'}")
        if heel_alert.setup_message:  # 연결하지 못한 이유. 촬영마다 alert.json의 message에도 남는다
            print(f"안내: {heel_alert.setup_message}")

    app = QApplication(sys.argv[:1])
    flow, record_squat, recognizer = build_flow(args, heel_alert)

    def on_progress(progress: dict) -> None:
        if progress["state"] == "error":
            print(f"촬영 오류: {progress.get('message')}")  # 영상을 마감하지 못한 촬영이라 파일을 남기지 않는다
        elif progress["state"] == "analyzing":
            # 촬영하기는 알림을 멈춰 heel_lift를 채우고 영상을 마감한 뒤에 analyzing으로 바뀐다
            print(f"촬영 끝: {progress['rep_count']}회, 영상 {record_squat.video_path}")
            heel_lift = record_squat.heel_lift
            if heel_lift is not None and record_squat.video_path:
                print(f"뒤꿈치 들림: 기준값 {heel_lift.baseline}, 감지 {list(heel_lift.lift_ms)}ms, "
                      f"부저 ACK {list(heel_lift.acked_ms)}ms, 안내 {heel_lift.message}")
                for path in _save_alert(record_squat.video_path, heel_lift):
                    print(f"저장: {path}")

    def on_analysis_completed(report: dict) -> None:
        progress = report["progress"]
        print(f"분석 {progress['state']}: 반복 {progress['rep_count']}회, 안내 {progress.get('message')}")
        if record_squat.video_path:
            print(f"저장: {_save_analysis(record_squat.video_path, report)}")

    flow.progress_updated.connect(on_progress)
    flow.analysis_completed.connect(on_analysis_completed)
    flow.show()
    try:
        return app.exec()
    finally:
        if heel_alert is not None:
            heel_alert.close()
        recognizer.close()


if __name__ == "__main__":
    raise SystemExit(main())
