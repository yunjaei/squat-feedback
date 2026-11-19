"""첫 연결 실행 파일: 실제 부품을 만들어 촬영 → 분석 → 결과 화면을 한 번에 돌린다.

저장소 맨 위 폴더에서 실행한다.
    python -m src.bootstrap.run_app --pressure replay       # 웹캠 + 가짜 압력 센서(L09 기록 재생)
    python -m src.bootstrap.run_app                         # 웹캠 + 실제 압력 센서(Snowforce3)
    python -m src.bootstrap.run_app --buzzer-port COM3      # 부저까지 연결
    python -m src.bootstrap.run_app --help                  # 고를 수 있는 값 전체

이 파일은 부품을 만들어 넘기기만 한다(아키텍처 2절). 촬영 끝 → 분석 → 결과 화면 전환은 화면의
CaptureFlow가, 종료 판단·분석·들림 알림은 응용 UseCase가 맡는다.
촬영 한 번이 끝나면 --output-dir 폴더에 세션 번호로 시작하는 파일이 생긴다: 녹화 영상·압력 기록·알림 결과·분석 결과
(_save_alert·_save_analysis 참고)와 명령 프롬프트 내용을 담은 <세션>_log.txt(SessionLog).
촬영 오류로 끝나거나 촬영 중 프로그램을 꺼도 로그와 압력·알림 기록은 남긴다(분석 결과는 없다).
결과 저장은 Repository를 두지 않고 이 파일이 JSON으로 남긴다(D43).
"""

import argparse
import json
import sys
from datetime import datetime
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
    쓰기에 실패하면 OSError가 난다. 부르는 쪽이 실패를 안내한다(D43).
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
    오류 결과도 남겨 무엇이 실패했는지 볼 수 있게 한다. 쓰기에 실패하면 OSError가 난다.
    """
    video = Path(video_path)
    analysis = video.with_name(f"{video.stem}_analysis.json")
    analysis.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return analysis


class SessionLog:
    """명령 프롬프트에 찍는 줄을 촬영마다 <세션>_log.txt에도 남긴다(12주차).

    11주차에 촬영 중 횟수가 0에 머문 시도와 분석이 안 된 시도의 기록이 없어 원인을 찾지 못했다
    (experiments/11/서준영/session_observations.md). 그래서 성공·실패와 상관없이 촬영마다 남긴다.
    - 프로그램을 켤 때 찍은 줄(실행 값, 센서·부저 연결)은 촬영마다 로그 맨 위에 넣는다.
    - 촬영 중 횟수가 바뀔 때마다 그 시각(녹화 기준 ms)을 남긴다. 촬영 중 횟수는 다른 파일에 남지 않는다.
    - 줄을 남길 때마다 파일을 다시 쓴다. 촬영 중에 창을 닫거나 프로그램이 끝나도 그때까지의 줄이 남는다.
    로그 파일 쓰기에 실패하면 명령 프롬프트에만 안내하고 촬영·분석은 계속한다.
    """

    def __init__(self, output_dir: Path, record_squat: RecordSquat) -> None:
        self._output_dir = output_dir
        self._record_squat = record_squat
        self._setup: list[str] = []
        self._lines: list[str] = []
        self._session_id: str | None = None
        self._last_state: str | None = None
        self._last_count: int | None = None
        self._write_failed = False

    def setup(self, message: str) -> None:
        """촬영 전에 찍는 줄. 이후 모든 촬영 로그의 맨 위에 들어간다."""
        print(message)
        self._setup.append(self._stamp(message))

    def log(self, message: str) -> None:
        """명령 프롬프트에 찍고, 지금 촬영 로그에도 남긴다."""
        print(message)
        if self._session_id is None:
            self._setup.append(self._stamp(message))
            return
        self._lines.append(self._stamp(message))
        self._write()

    def on_progress(self, progress: dict) -> None:
        """촬영 화면의 진행 상태(약속서 4절)를 받을 때마다 부른다."""
        state = progress["state"]
        session_id = self._record_squat.session_id
        if session_id is not None and session_id != self._session_id:
            self._session_id, self._lines = session_id, []  # 새 촬영
            self._last_state = self._last_count = None
        if state == "recording":
            if self._last_state != "recording":
                self.log(f"촬영 시작: 세션 {session_id}")
            if progress["rep_count"] != self._last_count:
                if self._last_count is not None:  # 시작할 때의 0회는 위 줄로 충분하다
                    self.log(f"촬영 중 횟수: {progress['rep_count']}회 (녹화 {progress['elapsed_ms']}ms)")
                self._last_count = progress["rep_count"]
        elif state == "error" and self._last_state != "error":
            # 촬영 실패라 분석하지 않는다. 반쯤 쓴 mp4가 남을 수 있다
            # (12주차 확인: 영상 파일이 5번째 반복 뒤 1초 안에 끝나 "카메라 입력이 끊겼습니다"로 끝났을 때 mp4가 남았다).
            # 원인을 찾을 수 있게 그때까지 받은 압력·알림 기록도 같은 이름 규칙으로 남긴다.
            self.log(f"촬영 오류: {progress.get('message')} (녹화 {progress['elapsed_ms']}ms)")
            heel_lift = self._record_squat.heel_lift  # 녹화 첫 장면 전에 실패하면 None
            if heel_lift is not None:
                self._save_alert_files(str(self._output_dir / f"{self._session_id}.mp4"), heel_lift)
        elif state == "analyzing" and self._last_state != "analyzing":
            # 촬영하기는 알림을 멈춰 heel_lift를 채우고 영상을 마감한 뒤에 analyzing으로 바뀐다
            record_squat = self._record_squat
            self.log(f"촬영 끝: {progress['rep_count']}회, 영상 {record_squat.video_path}, "
                     f"안내 {progress.get('message')}")
            heel_lift = record_squat.heel_lift
            if heel_lift is not None and record_squat.video_path:
                self.log(f"뒤꿈치 들림: 기준값 {heel_lift.baseline}, 감지 {list(heel_lift.lift_ms)}ms, "
                         f"부저 ACK {list(heel_lift.acked_ms)}ms, 안내 {heel_lift.message}")
                self._save_alert_files(record_squat.video_path, heel_lift)
        self._last_state = state

    def _save_alert_files(self, video_path: str, heel_lift: HeelLiftSummary) -> None:
        try:
            for path in _save_alert(video_path, heel_lift):
                self.log(f"저장: {path}")
        except OSError as error:
            self.log(f"저장 실패: 압력·알림 기록을 쓰지 못했습니다. ({type(error).__name__}: {error})")

    def on_analysis_completed(self, report: dict) -> None:
        """분석이 끝나면(성공·오류 모두) 부른다."""
        progress = report["progress"]
        self.log(f"분석 {progress['state']}: 반복 {progress['rep_count']}회, 안내 {progress.get('message')}")
        self._last_state = "analysis_" + progress["state"]
        video_path = self._record_squat.video_path
        if video_path:
            try:
                self.log(f"저장: {_save_analysis(video_path, report)}")
            except OSError as error:
                self.log(f"저장 실패: 분석 결과를 쓰지 못했습니다. ({type(error).__name__}: {error})")

    def close(self) -> None:
        """프로그램을 끌 때 부른다. 촬영·분석 도중에 끝났으면 그때 상태를 남긴다."""
        if self._session_id is None or self._last_state in ("analysis_done", "analysis_error", "error"):
            return
        progress = self._record_squat.progress()
        if progress.state == "analyzing" and self._last_state != "analyzing":
            # 촬영 창을 닫으면 녹화는 마감되지만, 화면이 그 진행 상태를 넘기기 전에 프로그램이 끝날 수 있다.
            # 그때도 촬영 끝 줄과 압력·알림 기록이 남게 같은 처리를 한다(12주차 확인: 녹화 시작 3초 뒤 종료).
            self.on_progress(progress.to_dict())
        self.log(f"프로그램 종료: 그때 상태 {progress.state}, 촬영 중 횟수 {progress.rep_count}회, "
                 f"녹화 {progress.elapsed_ms}ms (분석 결과를 받기 전에 끝남)")

    def _write(self) -> None:
        path = self._output_dir / f"{self._session_id}_log.txt"
        try:
            self._output_dir.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join([*self._setup, *self._lines]) + "\n", encoding="utf-8")
        except OSError as error:
            if not self._write_failed:  # 같은 안내를 줄마다 반복하지 않는다
                print(f"저장 실패: 로그 파일을 쓰지 못했습니다. {path} ({type(error).__name__}: {error})")
            self._write_failed = True
        else:
            self._write_failed = False

    @staticmethod
    def _stamp(message: str) -> str:
        """PC 시각을 붙인다. 휴대폰 영상이나 디스코드 대화와 시각을 맞춰 보기 위한 것이다."""
        return f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}"


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.model.is_file():
        print(f"MediaPipe 모델 파일이 없습니다: {args.model}\n--model로 위치를 알려 주세요.")
        return 1

    app = QApplication(sys.argv[:1])
    heel_alert = build_heel_alert(args)
    flow, record_squat, recognizer = build_flow(args, heel_alert)
    session_log = SessionLog(args.output_dir, record_squat)
    session_log.setup(f"실행 값: 카메라 {args.camera}, 회전 {args.rotation}, 압력 {args.pressure}, "
                      f"부저 {args.buzzer_port or '쓰지 않음'}, 모델 {args.model}")
    if heel_alert is not None:
        print("압력 센서·부저에 연결하는 중입니다. 부저는 몇 초 걸립니다.")
        sensor_ready = heel_alert.prepare()
        session_log.setup(f"압력 센서 연결: {'됨' if sensor_ready else '안 됨'}, "
                          f"부저: {args.buzzer_port or '쓰지 않음'}")
        if heel_alert.setup_message:  # 연결하지 못한 이유. 촬영마다 alert.json의 message에도 남는다
            session_log.setup(f"안내: {heel_alert.setup_message}")

    flow.progress_updated.connect(session_log.on_progress)
    flow.analysis_completed.connect(session_log.on_analysis_completed)
    flow.show()
    try:
        return app.exec()
    finally:
        session_log.close()
        if heel_alert is not None:
            heel_alert.close()
        recognizer.close()


if __name__ == "__main__":
    raise SystemExit(main())
