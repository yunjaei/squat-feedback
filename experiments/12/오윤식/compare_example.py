"""D44의 공개 예제와 팀 분석을 별도 환경에서 실행하고 반복 구간으로 대조한다.

예제 코드는 외부 경로에서 읽기만 한다. 판정·문턱값·PC 시계는 바꾸지 않는다.
결과는 비교 자료이며 어느 판정이 맞는지 채점하지 않는다.
"""

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE_REF = "9fdf82a339"
# D44 지정 커밋의 Git blob 해시. 2026-11-20 GitHub contents API로 확인했다.
EXAMPLE_BLOBS = {
    "process_frame.py": "e280fbdf116cb9b1cbe352a0ea70f5df76a46a83",
    "thresholds.py": "c02a6f706d5f9357b5527acf1fae4748b7e234ac",
    "utils.py": "d3e1436a023e6d436c81289f14a378c4e3eab064",
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def video_info(video):
    import cv2
    capture = cv2.VideoCapture(str(video))
    try:
        if not capture.isOpened():
            raise ValueError("입력 영상을 열 수 없습니다.")
        width, height, fps, frames = [capture.get(k) for k in (3, 4, 5, 7)]
        if (width, height) != (1280, 720) or not math.isfinite(fps) or abs(fps - 29.97) > .1:
            raise ValueError("6주차 1280×720·약 29.97fps 사본을 지정하세요.")
        return {"name": video.name, "sha256": sha256(video), "width": int(width),
                "height": int(height), "fps": fps, "reported_frames": int(frames)}
    finally:
        capture.release()


def provenance(video):
    return {"input": video_info(video), "python": platform.python_version(),
            "head_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "script_sha256": sha256(Path(__file__)),
            "time_basis": "round(frame * 1000 / fps), 첫 장면 0ms"}


def run_example(video, example_dir):
    import cv2
    import mediapipe as mp
    if mp.__version__ != "0.10.21" or platform.python_version() != "3.12.10":
        raise ValueError("예제 전용 Python 3.12.10·MediaPipe 0.10.21 환경에서 실행하세요.")
    source_hashes = {}
    for name, expected in EXAMPLE_BLOBS.items():
        content = (example_dir / name).read_bytes().replace(b"\r\n", b"\n")
        actual = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
        if actual != expected:
            raise ValueError(f"D44 지정 예제와 파일이 다릅니다: {name}")
        source_hashes[name] = {"git_blob_lf": actual, "sha256": sha256(example_dir / name)}
    sys.path.insert(0, str(example_dir))
    from process_frame import ProcessFrame
    from thresholds import get_thresholds_beginner
    from utils import get_mediapipe_pose

    class ObservedFrame(ProcessFrame):
        """그리기 호출의 경고만 기록하고 원본 메서드를 그대로 실행한다."""

        def _show_feedback(self, frame, c_frame, dict_maps, lower_hips_disp):
            self.displayed = [dict_maps[i][0] for i in range(len(c_frame)) if c_frame[i]]
            if lower_hips_disp:
                self.displayed.append("LOWER YOUR HIPS")
            return super()._show_feedback(frame, c_frame, dict_maps, lower_hips_disp)

    meta = provenance(video)
    processor = ObservedFrame(get_thresholds_beginner())
    events, resets, warnings, frame_log = [], [], set(), []
    previous = (0, 0)
    start_ms = None
    capture = cv2.VideoCapture(str(video))
    began = time.perf_counter()
    number = 0
    try:
        with get_mediapipe_pose() as pose:
            while True:
                ok, bgr = capture.read()
                if not ok:
                    break
                timestamp = round(number * 1000 / meta["input"]["fps"])
                processor.displayed = []
                _, sound = processor.process(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), pose)
                tracker = processor.state_tracker
                if start_ms is None and tracker["state_seq"]:
                    start_ms = timestamp
                warnings.update(processor.displayed)
                current = (int(tracker["SQUAT_COUNT"]), int(tracker["IMPROPER_SQUAT"]))
                delta = tuple(b - a for a, b in zip(previous, current))
                frame_log.append({"frame": number, "time_ms": timestamp,
                                  "correct": current[0], "incorrect": current[1],
                                  "warnings": sorted(processor.displayed), "sound": sound})
                if any(d < 0 for d in delta) or sound == "reset_counters":
                    resets.append({"frame": number, "time_ms": timestamp,
                                   "previous": previous, "current": current})
                for index, change in enumerate(delta):
                    if change > 0:
                        if change != 1:
                            raise ValueError("한 장면에서 집계가 두 번 이상 증가했습니다.")
                        events.append({"index": len(events) + 1, "frame": number,
                                       "start_ms": start_ms, "end_ms": timestamp,
                                       "status": ("Correct", "Incorrect")[index],
                                       "warnings": sorted(warnings)})
                        warnings.clear()
                        start_ms = None
                # 집계 없는 s1 복귀도 대기 구간을 끝낸다. 집계 사건은 위에서 기존 시작으로 먼저 기록한다.
                if not tracker["state_seq"]:
                    start_ms = None
                previous = current
                number += 1
    finally:
        capture.release()
    if number != meta["input"]["reported_frames"]:
        raise ValueError("디코딩 장면 수가 입력 메타데이터와 다릅니다.")
    meta.update({"kind": "example", "mediapipe": mp.__version__, "opencv": cv2.__version__,
                 "example_ref": EXAMPLE_REF, "example_source": source_hashes,
                 "thresholds": processor.thresholds, "events": events, "resets": resets,
                 "frames": frame_log, "decoded_frames": number,
                 "elapsed_seconds": time.perf_counter() - began})
    return meta


def run_team(video, model):
    import cv2
    import mediapipe as mp
    if mp.__version__ != "1.0.1" or platform.python_version() != "3.12.10":
        raise ValueError("팀 Python 3.12.10·MediaPipe 1.0.1 환경에서 실행하세요.")
    from src.adapters.pose.pose_landmarker import SavedVideoPoseReader
    from src.application.usecases.analyze_squat import AnalyzeSquat
    meta = provenance(video)
    # 제출 시 src/ 전체의 변경·출처를 검사할 수 있게 개별 해시를 남긴다.
    meta["source_sha256"] = {p.relative_to(ROOT).as_posix(): sha256(p)
                             for p in sorted((ROOT / "src").rglob("*.py"))}
    meta["model_sha256"] = sha256(model)
    previous_dir = Path.cwd()
    began = time.perf_counter()
    try:
        # Windows 모델 로더가 한글 절대 경로를 처리하지 못한 기존 실행 조건을 따른다.
        os.chdir(model.parent)
        class CountedReader(SavedVideoPoseReader):
            def read(self, path):
                poses = super().read(path)
                meta["decoded_frames"] = len({p.frame for p in poses.landmarks})
                return poses

        reader = CountedReader(model.name)
        analysis = AnalyzeSquat(reader, side="left")
        progress = analysis.run(str(video))
        if progress.state != "done":
            raise ValueError(progress.message)
        if meta["decoded_frames"] != meta["input"]["reported_frames"]:
            raise ValueError("팀 분석의 디코딩 장면 수가 입력 메타데이터와 다릅니다.")
        report = analysis.report().to_dict()
    finally:
        os.chdir(previous_dir)
    report["video_path"] = video.name
    meta.update({"kind": "team", "mediapipe": mp.__version__, "opencv": cv2.__version__,
                 "side": "left", "report": report,
                 "elapsed_seconds": time.perf_counter() - began})
    return meta


def comparison(example, team):
    if example["kind"] != "example" or team["kind"] != "team" or example["input"] != team["input"]:
        raise ValueError("같은 파일·해상도·fps·장면 수의 예제/팀 결과만 비교할 수 있습니다.")
    events = example["events"]
    reps = [r for r in team["report"]["repetitions"] if r["complete"]]
    # 임시 대응 규칙: 양수 길이로 겹친 구간이 양쪽에서 하나씩일 때만 후보로 짝짓는다.
    # 수동 정답·순번 일치를 가정하지 않는다. 중복 후보와 한쪽 누락은 별도로 보존한다.
    pairs = [(i, j) for i, e in enumerate(events) for j, r in enumerate(reps)
             if e["start_ms"] is not None
             and max(e["start_ms"], r["start_ms"]) < min(e["end_ms"], r["end_ms"])]
    unique = [(i, j) for i, j in pairs
              if sum(a == i for a, _ in pairs) == 1 and sum(b == j for _, b in pairs) == 1]
    rows = []

    def row(i, j, state):
        event = events[i] if i is not None else None
        rep = reps[j] if j is not None else None
        return {"video": example["input"]["name"], "match": state,
                "example_index": event["index"] if event else None,
                "example_start_ms": event["start_ms"] if event else None,
                "example_end_ms": event["end_ms"] if event else None,
                "example_status": event["status"] if event else None,
                "example_warnings": " | ".join(event["warnings"]) if event else None,
                "team_index": rep["rep_index"] if rep else None,
                "team_start_ms": rep["start_ms"] if rep else None,
                "team_end_ms": rep["end_ms"] if rep else None,
                **{item: next((a["status"] for a in team["report"]["assessments"]
                               if rep and a["rep_index"] == rep["rep_index"] and a["item"] == item), None)
                   for item in ("depth", "trunk_lean", "hip_shoulder_rise", "heel_lift")}}

    rows.extend(row(i, j, "구간 대응 후보") for i, j in unique)
    rows.extend(row(i, None, "우리 반복 대응 없음 또는 모호") for i in range(len(events))
                if not any(a == i for a, _ in unique))
    rows.extend(row(None, j, "예제 반복 대응 없음 또는 모호") for j in range(len(reps))
                if not any(b == j for _, b in unique))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("example", "team"):
        mode = modes.add_parser(name)
        mode.add_argument("--video", type=Path, required=True)
        mode.add_argument("--output", type=Path, required=True)
        mode.add_argument("--example-dir" if name == "example" else "--model", type=Path, required=True)
    join = modes.add_parser("join")
    join.add_argument("--example", type=Path, required=True)
    join.add_argument("--team", type=Path, required=True)
    join.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "join":
        example = json.loads(args.example.read_text(encoding="utf-8-sig"))
        team = json.loads(args.team.read_text(encoding="utf-8-sig"))
        rows = comparison(example, team)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else ["video", "match"])
            writer.writeheader()
            writer.writerows(rows)
        print(f"비교표 {len(rows)}행")
    else:
        video = args.video.resolve()
        result = (run_example(video, args.example_dir.resolve()) if args.mode == "example"
                  else run_team(video, args.model.resolve()))
        save(args.output, result)
        print(f"저장: {args.output}")


if __name__ == "__main__":
    main()
