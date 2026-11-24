"""영상 파일·압력 기록 재생으로 실제 실행 파일을 5번 켜고 관찰표를 남긴다.

    python experiments/12/장필규/run_five_flows.py --video "세로 사본.mp4"

각 창에서 촬영 시작→분석→결과→근거 구간 재생을 직접 확인한 뒤 창을 닫는다.
CMD 질문에 답하면 다음 실행을 시작한다. 입력 영상은 변환하지 않으며 생성된
MP4·JSON·로그·콘솔 출력은 저장소 밖에 보존한다. 새 촬영의 대체 검증이 아니다.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
RESULT = Path(__file__).with_name("전체흐름_5회_확인.csv")


def yes_no(question: str) -> bool:
    while True:
        answer = input(f"{question} (y/n): ").strip().lower()
        if answer in {"y", "n"}:
            return answer == "y"
        print("직접 확인한 내용에 맞춰 y 또는 n을 입력해 주세요.")


def main() -> int:
    parser = argparse.ArgumentParser(description="영상·압력 재생 전체 흐름 연속 5회 직접 확인")
    parser.add_argument("--video", type=Path, required=True, help="지시서의 720×1280 세로 시험 사본")
    parser.add_argument("--model", type=Path, default=ROOT / ".local/pose_landmarker_full.task")
    parser.add_argument("--pressure-json", type=Path,
                        default=ROOT / "experiments/09/서준영/pressure_l09_retake.json")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="MP4·JSON·로그 보관 폴더. 기본값은 홈의 squat-feedback-records 아래")
    args = parser.parse_args()
    for name in ("video", "model", "pressure_json"):
        path = getattr(args, name).expanduser().resolve()
        if not path.is_file():
            parser.error(f"파일을 찾을 수 없습니다: {path}")
        setattr(args, name, path)

    import cv2

    capture = cv2.VideoCapture(str(args.video))
    try:
        if not capture.isOpened():
            parser.error("입력 영상을 열 수 없습니다.")
        width = round(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = round(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = capture.get(cv2.CAP_PROP_FPS)
    finally:
        capture.release()
    if (width, height) != (720, 1280):
        parser.error(f"지시서의 720×1280 사본이 필요합니다. 현재 크기: {width}×{height}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output = (args.output_dir or (
        Path.home() / "squat-feedback-records" / f"week12-flow-{timestamp}"
    )).resolve()
    output.mkdir(parents=True, exist_ok=True)
    base_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    video_hash = hashlib.sha256(args.video.read_bytes()).hexdigest()
    environment = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    rows = []
    print(f"입력: {args.video.name} ({width}×{height}, {fps}fps), 회전 0, 압력 기록 재생")
    print(f"생성 파일 보관: {output}")
    print("창을 닫은 뒤 CMD로 돌아와 질문에 답하세요. 실패한 시도도 지우지 않습니다.")

    for trial in range(1, 6):
        trial_dir = output / f"round_{trial:02d}"
        if trial_dir.exists():
            parser.error(f"이전 실행 파일을 보존하려고 중단합니다. 다른 출력 폴더를 쓰세요: {trial_dir}")
        trial_dir.mkdir()
        command = [
            sys.executable, "-u", "-m", "src.bootstrap.run_app",
            "--camera", str(args.video), "--rotation", "0", "--pressure", "replay",
            "--pressure-json", str(args.pressure_json), "--model", str(args.model),
            "--output-dir", str(trial_dir),
        ]
        print(f"\n===== {trial}/5회차: 창에서 촬영 시작을 누르세요 =====", flush=True)
        with (trial_dir / "console.txt").open("w", encoding="utf-8") as console:
            process = subprocess.Popen(
                command, cwd=ROOT, env=environment, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            )
            for line in process.stdout:
                print(line, end="", flush=True)
                console.write(line)
                console.flush()
            return_code = process.wait()

        reports = sorted(trial_dir.glob("*_analysis.json"))
        report = None
        read_error = ""
        if len(reports) == 1:
            try:
                report = json.loads(reports[0].read_text(encoding="utf-8-sig"))
            except (OSError, ValueError) as error:
                read_error = str(error)
        analysis = report.get("progress", {}) if report else {}
        row = {
            "회차": trial, "기준커밋": base_commit, "입력영상": args.video.name,
            "입력영상_sha256": video_hash, "종료코드": return_code,
            "분석결과파일수": len(reports), "분석상태": analysis.get("state", "결과 없음"),
            "분석횟수": analysis.get("rep_count", ""),
            "평가수": len(report.get("assessments", [])) if report else 0,
            "결과파일읽기오류": read_error,
        }
        # 자동 기록을 먼저 남겨 질문 중 중단해도 실행 결과가 사라지지 않게 한다.
        row.update({"화면멈춤관찰": "확인하지 않음", "오류표시관찰": "확인하지 않음",
                    "근거재생후정지": "확인하지 않음", "관찰메모": "", "보관폴더": trial_dir.name})
        rows.append(row)

        def save_rows() -> None:
            with RESULT.open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)

        save_rows()
        row["화면멈춤관찰"] = yes_no("촬영·분석 중 창 이동이나 화면 갱신이 멈춘 적이 있나요?")
        row["오류표시관찰"] = yes_no("화면이나 CMD에 오류가 표시됐나요?")
        row["근거재생후정지"] = yes_no("결과 화면에서 근거 버튼을 눌러 해당 구간 재생과 끝 정지를 확인했나요?")
        row["관찰메모"] = input("문제가 있었다면 화면 문구·어느 단계였는지 적어 주세요. 없으면 Enter: ")
        save_rows()

    print(f"\n5회 시도 표: {RESULT}")
    print(f"원본 생성 MP4와 실패 기록 보관: {output}")
    print("이 결과는 영상 파일·압력 기록 재생 확인입니다. 새 날짜의 실제 장치 검증은 별도입니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
