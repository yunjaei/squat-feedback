"""실제 자료의 입력 확인·재분석 연결을 준비한다. 최종 L15 채점용 명령이 아니다.

입력은 저장소 밖에 둔다. 사람 표가 갱신되면 --annotations와 --annotations-ref를 바꿔 다시 실행한다.
--analyze를 붙여야 현재 코드로 mp4를 재분석한다. 촬영 당시 analysis.json은 읽지 않는다.
"""

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import re
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

from .compare_heel import ROOT, save
from .prepare_l15 import build_comparison, _integer

SESSIONS = {"05": ("⑤", "05_normal_scoring"), "06": ("⑥", "06_heel_lift_scoring")}


def verify_analysis_ref(reference):
    """실행할 분석 코드가 지정한 40자 커밋과 같은지 확인한다."""
    if not re.fullmatch(r"[0-9a-f]{40}", reference):
        raise ValueError("분석 기준 커밋은 생략하지 않은 40자 소문자 SHA로 지정하세요.")
    resolved = subprocess.check_output(["git", "rev-parse", "--verify", reference + "^{commit}"],
                                       cwd=ROOT, text=True).strip()
    changed = subprocess.run(["git", "diff", "--quiet", resolved, "--", "src/"], cwd=ROOT).returncode
    untracked = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src/"],
                                        cwd=ROOT, text=True).strip()
    if changed or untracked:
        raise ValueError("현재 src가 지정한 채점 기준 커밋과 다릅니다. 기준을 바꾸지 말고 실행 환경을 확인하세요.")
    return resolved


def read_annotations(path, marker):
    """PR #150의 현재 Markdown 표를 읽는다. 팀 공통 형식을 새로 정의하는 것이 아니다."""
    labels, warnings = [], []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells or cells[0] != marker:
            continue
        if len(cells) != 6:
            raise ValueError("사람 표의 열이 달라졌습니다. PR #150의 확정 형식에 맞춰 읽기 코드를 확인하세요.")

        def time(value, optional=False):
            if optional and value in ("없음", "", "미확인"):
                return None
            if not value.isascii() or not value.isdecimal():
                raise ValueError(f"사람 표 시각을 정수 ms로 읽을 수 없습니다: {value}")
            return int(value)

        index, start, end = (time(v) for v in cells[1:4])
        gap, contact = time(cells[4], True), time(cells[5], True)
        if index < 1 or start >= end:
            raise ValueError("사람 반복 번호 또는 시작·끝이 올바르지 않습니다.")
        kind = "정상" if cells[4] == "없음" else "들림" if gap is not None else "미표시"
        label = {"index": index, "start": start, "end": end, "gap": gap, "contact": contact,
                 "kind": kind, "sensor_note": "사람 표시 원문 유지"}
        if contact is not None and contact > end:
            warnings.append(f"{marker} {index}회차 재접촉이 반복 끝보다 {contact-end}ms 뒤입니다. 원문을 유지합니다.")
        if gap is not None and not start <= gap < end:
            warnings.append(f"{marker} {index}회차 첫 틈이 반복 구간 밖입니다. 원문을 유지합니다.")
        if gap is not None and contact is not None and contact < gap:
            raise ValueError("재접촉이 첫 틈보다 앞서 있습니다. 사람 표를 확인하세요.")
        labels.append(label)
    if not labels:
        raise ValueError(f"사람 표시 표에서 {marker} 촬영을 찾지 못했습니다.")
    # 기존 비교 로직의 번호 중복·구간 중첩 검사도 재사용한다. 이 결과는 실제 채점으로 저장하지 않는다.
    build_comparison(labels, [], [], [])
    return labels, warnings


def read_alert(path):
    alert = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(alert, dict) or "lift_ms" not in alert or "baseline" not in alert or "message" not in alert:
        raise ValueError("alert.json의 baseline·lift_ms·message 필드가 필요합니다.")
    events = alert["lift_ms"]
    if not isinstance(events, list) or not all(_integer(t) for t in events):
        raise ValueError("lift_ms는 0 이상의 정수 ms 목록이어야 합니다.")
    if any(a >= b for a, b in zip(events, events[1:])):
        raise ValueError("lift_ms가 중복되거나 증가하지 않습니다.")
    baseline = alert["baseline"]
    if baseline is not None and (isinstance(baseline, bool) or not isinstance(baseline, (int, float))
                                 or not math.isfinite(baseline) or baseline <= 0):
        raise ValueError("센서 기준값은 유한한 양수 또는 null이어야 합니다.")
    if alert["message"] is not None and not isinstance(alert["message"], str):
        raise ValueError("센서 오류 안내는 문자열 또는 null이어야 합니다.")
    if alert.get("acked_ms"):
        raise ValueError("부저 ACK가 있습니다. 부저를 끈 채점용 촬영이 맞는지 먼저 확인하세요.")
    available = baseline is not None and not alert["message"]
    return alert, available


def inspect_video(path):
    import cv2
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError("준비할 mp4를 열 수 없습니다.")
    try:
        width, height, fps, reported = [capture.get(key) for key in
            (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FPS, cv2.CAP_PROP_FRAME_COUNT)]
        if (width, height) != (720, 1280) or not math.isfinite(fps) or abs(fps - 30) > .1:
            raise ValueError("입력이 세로 720×1280·약 30fps인지 확인해야 합니다.")
        times = []
        while capture.grab():
            times.append(capture.get(cv2.CAP_PROP_POS_MSEC))
    finally:
        capture.release()
    if not times or round(times[0]) != 0 or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("영상 장면 시각이 0부터 증가하는지 확인해야 합니다.")
    return {"width": int(width), "height": int(height), "reported_fps": fps,
            "reported_frames": int(reported), "decoded_frames": len(times),
            "last_frame_ms": round(times[-1]), "duration_ms": round(times[-1] + 1000/fps),
            "inference_clock": "팀 저장 영상 어댑터의 평균 fps 시각", "opencv": cv2.__version__}


def analyze_video(video, model, pose_output=None):
    import mediapipe
    if mediapipe.__version__ != "1.0.1":
        raise ValueError("팀 MediaPipe 1.0.1 환경에서 준비 재분석을 실행하세요.")
    from src.adapters.pose.pose_landmarker import SavedVideoPoseReader
    from src.application.usecases.analyze_squat import AnalyzeSquat
    previous = Path.cwd()
    try:
        # Windows MediaPipe 모델 로더의 한글 절대 경로 문제를 피한다.
        os.chdir(model.parent)
        reader = SavedVideoPoseReader(model.name)
        if pose_output is not None:
            class RecordingReader:
                """같은 분석에 전달한 좌표를 재현 자료로 보존한다."""

                def read(self, video_path):
                    poses = reader.read(video_path)
                    with pose_output.open("w", encoding="utf-8", newline="") as stream:
                        writer = csv.DictWriter(stream, fieldnames=list(asdict(poses.landmarks[0])))
                        writer.writeheader()
                        writer.writerows(asdict(point) for point in poses.landmarks)
                    return poses

            reader_for_analysis = RecordingReader()
        else:
            reader_for_analysis = reader
        analysis = AnalyzeSquat(reader_for_analysis, side="left")
        progress = analysis.run(str(video))
        if progress.state != "done":
            raise ValueError(progress.message)
        report = analysis.report().to_dict()
    finally:
        os.chdir(previous)
    # 개인 절대 경로 대신 입력 해시와 파일명으로 연결한다.
    report["video_path"] = video.name
    report["mediapipe_version"] = mediapipe.__version__
    return report


def main(*, submission=False):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--annotations", required=True, type=Path)
    parser.add_argument("--annotations-ref", required=True, help="예: 커밋SHA:사람표경로")
    parser.add_argument("--analysis-ref", help="src를 고정할 40자 커밋 SHA. --analyze 실행 시 필수")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--analyze", action="store_true", default=submission)
    args = parser.parse_args()
    input_dir, output = args.input_dir.resolve(), args.output_dir.resolve()
    annotations = args.annotations.resolve()
    model = args.model.resolve() if args.model else None
    if args.analyze and (model is None or not model.is_file()):
        parser.error("--analyze에는 실제 모델 파일 --model이 필요합니다.")
    if args.analyze and not args.analysis_ref:
        parser.error("--analyze에는 고정 코드 확인을 위한 --analysis-ref가 필요합니다.")
    analysis_ref = verify_analysis_ref(args.analysis_ref) if args.analysis_ref else None
    annotations_verified = None
    if analysis_ref and annotations.is_relative_to(ROOT):
        relative = annotations.relative_to(ROOT).as_posix()
        original = subprocess.check_output(["git", "show", analysis_ref + ":" + relative], cwd=ROOT)
        annotations_verified = original.replace(b"\r\n", b"\n") == annotations.read_bytes().replace(b"\r\n", b"\n")
        if not annotations_verified:
            raise ValueError("사람 표시 표가 지정한 기준 커밋과 다릅니다. 확정된 표 버전을 확인하세요.")
    # 원본 파일을 출력 경로로 덮어쓰지 않는다.
    if output == input_dir:
        parser.error("출력 폴더를 원본 입력 폴더와 다르게 지정하세요.")
    output.mkdir(parents=True, exist_ok=True)
    source_paths = [Path(__file__), ROOT / "experiments/11/오윤식/prepare_l15.py",
                    ROOT / "src/domain/assessment/evaluate.py", ROOT / "src/domain/repetition/count_reps.py",
                    ROOT / "src/application/usecases/analyze_squat.py", ROOT / "src/adapters/pose/pose_landmarker.py"]
    code = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in source_paths}
    purpose = ("L15 채점 제출 결과. 분석 코드는 지정 커밋으로 고정하고 자동 대응 누락을 별도 집계함."
               if submission else "고정 코드와 확정 자료의 재분석 준비 실행. 최종 제출 전 확인용.")
    summary = {"purpose": purpose, "complete": False,
               "head_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "analysis_commit": analysis_ref, "annotations_match_analysis_commit": annotations_verified,
               "annotations_ref": args.annotations_ref, "annotations_sha256": hashlib.sha256(annotations.read_bytes()).hexdigest(),
               "source_sha256": code, "python": platform.python_version(), "sensor_extra_offset_ms": 0,
               "sessions": {}}
    suffix = "l15" if submission else "rehearsal" if args.analyze else "preflight"
    summary_path = output / f"{suffix}_summary.json"
    # 중간에 실패하면 과거 성공 보고서를 이번 실행의 성공으로 오해하지 않게 한다.
    save(summary_path, summary)
    for session, (marker, stem) in SESSIONS.items():
        video, alert_path = input_dir / f"{stem}.mp4", input_dir / f"{stem}_alert.json"
        if submission:
            # 분석과 검증이 바이트가 같은 센서 원본을 사용하도록 저장 후 읽는다.
            saved_alert = output / "inputs" / alert_path.name
            saved_alert.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(alert_path, saved_alert)
            alert_path = saved_alert
        labels, warnings = read_annotations(annotations, marker)
        alert, available = read_alert(alert_path)
        info = inspect_video(video)
        if not available:
            warnings.append("센서 기준값이나 오류 안내를 확인해야 합니다. 감지 없음으로 처리하지 않습니다.")
        if any(r["end"] > info["duration_ms"] for r in labels):
            raise ValueError("사람 반복 끝이 영상 길이를 벗어납니다. 입력 버전·시간축을 확인하세요.")
        if any(t >= info["duration_ms"] for t in alert["lift_ms"]):
            warnings.append("영상 길이 밖의 센서 감지 시각이 있습니다. 원문을 유지합니다.")
        packet = {"purpose": summary["purpose"], "annotations_ref": args.annotations_ref,
                  "analysis_commit": analysis_ref,
                  "session": session, "video": info, "human_count": len(labels), "labels": labels,
                  "L02 동일 장면 구간": "미확인. 팀원 L02 표가 확정되면 해당 반복에 반영할 것.",
                  "sensor_available": available, "sensor_baseline": alert["baseline"],
                  "sensor_message": alert["message"], "warnings": warnings,
                  "input_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (video, alert_path)},
                  "input_normalized_sha256": {alert_path.name: hashlib.sha256(
                      alert_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()}}
        if args.analyze:
            pose_output = output / f"{stem}_pose.csv" if submission else None
            camera = analyze_video(video, model, pose_output)
            comparison = build_comparison(labels, camera["repetitions"], camera["assessments"],
                                          alert["lift_ms"], sensor_available=available)
            packet.update(comparison)
            packet["camera_reanalysis"] = camera
            packet["model"] = {"name": model.name, "sha256": hashlib.sha256(model.read_bytes()).hexdigest()}
            if pose_output is not None:
                packet["pose_csv"] = {"name": pose_output.name,
                                      "sha256": hashlib.sha256(pose_output.read_bytes()).hexdigest(),
                                      "normalized_sha256": hashlib.sha256(
                                          pose_output.read_bytes().replace(b"\r\n", b"\n")).hexdigest()}
            with (output / f"{stem}_{suffix}.csv").open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(comparison["rows"][0]))
                writer.writeheader()
                writer.writerows(comparison["rows"])
        save(output / f"{stem}_{suffix}.json", packet)
        summary["sessions"][session] = packet
        print(f"{marker}: 사람 표시 {len(labels)}회, 디코딩 {info['decoded_frames']}장면, 주의 {len(warnings)}건")
    summary["complete"] = True
    save(summary_path, summary)


if __name__ == "__main__":
    main()
