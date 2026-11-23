"""11주차 ②·③의 실제 반복이 반복 인식에서 빠진 조건을 기록한다."""

import csv
import subprocess
from collections import defaultdict
from itertools import groupby
from pathlib import Path

from src.adapters.pose.pose_landmarker import iter_video_landmarks
from src.domain.repetition.count_reps import count_reps


ROOT = Path(__file__).resolve().parents[3]
MODEL = Path(r"C:\Users\jiyeo\Downloads\pose_landmarker_full.task")
VIDEOS = {
    "11주차 ②": (ROOT / "experiments/11/노지연/outputs/02_heel_lift.mp4",
                 [(3233, 4700), (7567, 8533), (11067, 12000), (13867, 14633), (16267, 17167)]),
    # ③ 사람 관찰표의 약 2·5·13·17·27초 실제 반복을 넓은 구간으로 적는다.
    "11주차 ③": (ROOT / "experiments/11/노지연/outputs/03_manual_stop.mp4",
                 # 원 관찰표의 "약 13초"는 영상 장면으로 다시 확인해 14~16초로 고쳤다.
                 [(1500, 3000), (4500, 6000), (14000, 16000), (16500, 20000), (26000, 28500)]),
}


def counter(commit):
    source = subprocess.check_output(["git", "show", f"{commit}:src/domain/repetition/count_reps.py"], cwd=ROOT)
    namespace = {}
    exec(compile(source, f"{commit} count_reps.py", "exec"), namespace)
    return namespace


def overlaps(rep, start, end):
    return rep.end_ms is not None and max(start, rep.start_ms) < min(end, rep.end_ms)


def replay_live(counter, rows):
    """RecordSquat._count와 같이 완료 반복 뒤 행을 잘라 다시 센다."""
    reference, pending, completed = [], [], []
    for index, (_, group) in enumerate(groupby(rows, key=lambda point: point.frame)):
        frame = list(group)
        if index < 8:
            reference.extend(frame)
        pending.extend(frame)
        found = [rep for rep in counter(pending, source="live", standing_reference=reference)
                 if rep.complete]
        if found:
            completed.extend(found)
            pending = [point for point in pending if point.time_ms > found[-1].end_ms]
    return completed


def main():
    before = counter("686862c")
    no_filter = counter("7952b4c")
    report = []
    summaries = []
    initial_frames = []
    for label, (video, windows) in VIDEOS.items():
        rows = [point for frame in iter_video_landmarks(video, MODEL) for point in frame]
        frames = defaultdict(dict)
        for point in rows:
            frames[point.frame][point.landmark] = point
        ordered = sorted(frames)
        times = [next(iter(frames[frame].values())).time_ms for frame in ordered]
        if label == "11주차 ③":
            for frame in ordered[:8]:
                rows_for_frame = frames[frame]
                hip, knee, ankle = (rows_for_frame.get(index) for index in (23, 25, 27))
                if hip is None or knee is None or ankle is None:
                    reason = "가까운 쪽 관절 미검출"
                elif hip.y is None or knee.y is None or ankle.y is None:
                    reason = "y 값 없음"
                elif not hip.y < knee.y < ankle.y:
                    reason = "엉덩이<무릎<발목 순서 불성립"
                else:
                    reason = "유효"
                initial_frames.append([
                    frame,
                    next(iter(rows_for_frame.values())).time_ms,
                    hip.y if hip else "",
                    knee.y if knee else "",
                    ankle.y if ankle else "",
                    reason,
                ])
        enter, _, lean, limit = before["_thresholds"]([frames[frame] for frame in ordered[:8]], 23)
        candidates = [rep for rep in no_filter["count_reps"](rows) if rep.complete]
        retained = [rep for rep in before["count_reps"](rows) if rep.complete]
        live = replay_live(before["count_reps"], rows)
        after = [rep for rep in count_reps(rows) if rep.complete]
        after_live = replay_live(count_reps, rows)
        summaries.append([label, len(retained), len(live), len(after), len(after_live),
                          "; ".join(f"{rep.start_ms}~{rep.end_ms}" for rep in after)])
        for index, (start, end) in enumerate(windows, 1):
            hips = [frame[23] for frame in frames.values() if 23 in frame
                    and start <= frame[23].time_ms <= end and frame[23].y is not None]
            peak = max(hips, key=lambda point: point.y) if hips else None
            candidate = next((rep for rep in candidates if overlaps(rep, start, end)), None)
            ratio = None
            if candidate:
                ratio = before["_preparation_ratio"](
                    frames, ordered, times, candidate.start_ms, 23, lean, limit,
                )
            retained_here = candidate and any(rep.bottom_ms == candidate.bottom_ms for rep in retained)
            report.append([label, index, f"{start}~{end}",
                           peak.time_ms if peak else None, round(peak.y, 4) if peak else None,
                           round(enter, 4), bool(peak and peak.y >= enter),
                           f"{candidate.start_ms}~{candidate.end_ms}" if candidate else "",
                           round(ratio, 3) if ratio is not None else "", bool(retained_here),
                           "; ".join(f"{rep.start_ms}~{rep.end_ms}" for rep in live
                                     if overlaps(rep, start, end)),
                           "; ".join(f"{rep.start_ms}~{rep.end_ms}" for rep in after
                                     if overlaps(rep, start, end)),
                           "; ".join(f"{rep.start_ms}~{rep.end_ms}" for rep in after_live
                                     if overlaps(rep, start, end))])
    target = Path(__file__).with_name("week11_missed_count_diagnosis.csv")
    with target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["영상", "실제 반복", "사람 구간(ms)", "왼쪽 엉덩이 최고 시각(ms)",
                         "왼쪽 엉덩이 최고 y", "내려감 문턱 y", "문턱 통과", "필터 전 후보 구간(ms)",
                         "준비 동작 비율", "686862c 분석 유지", "686862c 촬영 중 구간(ms)",
                         "수정 후 분석 구간(ms)", "수정 후 촬영 중 구간(ms)"])
        writer.writerows(report)
    summary_target = Path(__file__).with_name("week11_missed_count_summary.csv")
    with summary_target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["영상", "686862c 분석", "686862c 촬영 중", "수정 후 분석", "수정 후 촬영 중", "수정 후 분석 구간(ms)"])
        writer.writerows(summaries)
    initial_target = Path(__file__).with_name("week11_manual_stop_initial_frames.csv")
    with initial_target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["장면", "시각(ms)", "왼쪽 엉덩이 y", "왼쪽 무릎 y", "왼쪽 발목 y", "기준 장면 판정"])
        writer.writerows(initial_frames)
    print(*report, sep="\n")


if __name__ == "__main__":
    main()
