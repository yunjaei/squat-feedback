"""PR #174의 저장 결과를 읽어 비교표를 만든다. 영상 재분석·판정 변경은 하지 않는다."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
from collections import Counter

ROOT = Path(__file__).resolve().parents[3]
SOURCE = "experiments/13/서준영"
SOURCE_SHA = "66c2b454f87d5ba081193279e73da3f8efe2749f"
ITEMS = ("depth", "trunk_lean", "hip_shoulder_rise", "heel_lift")
# PR #174 최신 관찰표의 촬영 순서. 2번·가는 자리로 들어오는 동작이 자동 1회에 포함됐다.
SESSIONS = (
    ("c2a0a6e011c1434abe1e201fedb66671", "1번·가", 5, "본 비교"),
    ("124a1468e7094ea982cff2a343b1e85f", "3번·나", 5, "본 비교"),
    ("82958c66fdde44a78fb4eeab66c75931", "2번·가", 5, "본 비교"),
    ("df07177cee614dcf9794477898eced01", "6번·마(얕은 스쿼트, 판정 제외)", 5, "얕은 스쿼트, 판정 제외"),
    ("38e2913434cf44ba913c0b05d61631fd", "다 시도 1", 5, "실패 기록"),
    ("8544d3cb89ee43b188cf89694b8cbe94", "다 시도 2", 5, "실패 기록"),
    ("5d643e5435e843d9b52a0f54fe6a6ee6", "4번·다", 2, "보충 확인"),
    ("e14bf80efae74c85bd499e76e4175e1a", "5번·라", 1, "보충 확인"),
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def read_sources(ref):
    sha = git("rev-parse", "--verify", ref + "^{commit}").decode().strip()
    paths = git("-c", "core.quotepath=false", "ls-tree", "-r", "--name-only", sha,
                "--", SOURCE).decode("utf-8").splitlines()
    if not paths:
        raise ValueError("원본 자료가 없습니다. git fetch origin pull/174/head 후 다시 실행하세요.")
    sources = {p: git("show", f"{sha}:{p}") for p in paths}
    return sha, sources


def build(sha, sources):
    rows, assessments, sessions, events = [], [], [], []
    observation = sources[f"{SOURCE}/session_observations.md"].decode("utf-8")
    for order, (sid, label, actual, scope) in enumerate(SESSIONS, 1):
        if sid not in observation:
            raise ValueError("관찰표에 세션이 없습니다: " + sid)
        prefix = f"{SOURCE}/{sid}"
        alert = json.loads(sources[prefix + "_alert.json"])
        pressure = json.loads(sources[prefix + "_pressure.json"])
        log = sources[prefix + "_log.txt"].decode("utf-8")
        end = re.search(r"촬영 끝: (\d+)회", log)
        if not end:
            raise ValueError("촬영 종료 로그 누락: " + sid)
        live_count = int(end[1])
        raw = sources.get(prefix + "_analysis.json")
        report = json.loads(raw) if raw else None
        reps = [r for r in report["repetitions"] if r["complete"]] if report else []
        # [] 감지와 수신 기록 없음은 다르다. 기준값도 없으면 비교 분모에서 제외한다.
        available = alert["baseline"] is not None and bool(pressure)
        sensor_reason = "" if available else "센서 기준값 없음 또는 압력 수신 기록 없음"
        sessions.append(dict(order=order, session=sid, label=label, scope=scope,
            actual_count=actual, live_count=live_count,
            analysis_count=report["progress"]["rep_count"] if report else None,
            complete_count=len(reps) if report is not None else None,
            incomplete_count=sum(not r["complete"] for r in report["repetitions"]) if report else None,
            assessment_count=len(report["assessments"]) if report else None,
            pressure_frames=len(pressure), pressure_first_ms=pressure[0]["time_ms"] if pressure else None,
            pressure_last_ms=pressure[-1]["time_ms"] if pressure else None,
            baseline=alert["baseline"], sensor_available=available,
            lift_ms=alert["lift_ms"], acked_ms=alert["acked_ms"], sensor_reason=sensor_reason,
            alert_message=alert["message"], analysis_message=report["progress"]["message"] if report else None))
        if not report:
            continue
        if report["progress"]["rep_count"] != len(reps):
            raise ValueError("완료 반복 수와 progress가 다릅니다: " + sid)
        expected = {(r["rep_index"], item) for r in reps for item in ITEMS}
        pairs = [(a["rep_index"], a["item"]) for a in report["assessments"]]
        if len(pairs) != len(set(pairs)) or set(pairs) != expected:
            raise ValueError("평가 항목의 중복 또는 누락: " + sid)
        lookup = {(a["rep_index"], a["item"]): a for a in report["assessments"]}
        for rep in reps:
            idx, start, stop = rep["rep_index"], rep["start_ms"], rep["end_ms"]
            selected = [t for t in alert["lift_ms"] if start <= t < stop]
            heel = lookup[idx, "heel_lift"]
            status = heel["status"]
            if status not in ("good", "improve", "withheld"):
                raise ValueError("알 수 없는 판정: " + status)
            comparison = ("센서 확인 불가" if not available else "보류" if status == "withheld"
                else "일치" if (status == "improve") == bool(selected) else "불일치")
            preceding = [t for t in alert["lift_ms"] if t < start and not any(
                r["start_ms"] <= t < r["end_ms"] for r in reps)]
            nearest = max(preceding) if preceding else None
            rows.append(dict(session=sid, label=label, scope=scope, rep_index=idx,
                start_ms=start, bottom_ms=rep["bottom_ms"], end_ms=stop,
                status=status, measurement=heel["measurement"]["value"] if heel["measurement"] else None,
                reason=heel["reason"], evidence_start_ms=heel["evidence"]["start_ms"],
                evidence_end_ms=heel["evidence"]["end_ms"], sensor_available=available,
                sensor_reason=sensor_reason, sensor_events=selected if available else None,
                comparison_basis="자동 구간 [start_ms, end_ms)", comparison=comparison,
                unassigned_before_ms=nearest, offset_before_ms=start-nearest if nearest is not None else None,
                all_four_withheld=all(lookup[idx, item]["status"] == "withheld" for item in ITEMS)))
            for item in ITEMS:
                a = lookup[idx, item]
                assessments.append(dict(session=sid, label=label, scope=scope, rep_index=idx,
                    item=item, status=a["status"], measurement=a["measurement"],
                    reason=a["reason"], evidence=a["evidence"]))
        for t in alert["lift_ms"]:
            matched = [r["rep_index"] for r in reps if r["start_ms"] <= t < r["end_ms"]]
            following = [r for r in reps if r["start_ms"] > t]
            next_rep = min(following, key=lambda r: r["start_ms"]) if following else None
            events.append(dict(session=sid, label=label, scope=scope, lift_ms=t,
                matched_auto_reps=matched, next_rep=next_rep["rep_index"] if next_rep else None,
                before_next_ms=next_rep["start_ms"]-t if next_rep else None))
    summaries = {}
    for scope in ("본 비교", "보충 확인", "얕은 스쿼트, 판정 제외"):
        selected = [r for r in rows if r["scope"] == scope]
        selected_a = [a for a in assessments if a["scope"] == scope]
        summaries[scope] = dict(complete_repetitions=len(selected), assessments=len(selected_a),
            comparisons=dict(Counter(r["comparison"] for r in selected)),
            all_four_withheld=sum(r["all_four_withheld"] for r in selected),
            withheld={item: sum(a["item"] == item and a["status"] == "withheld" for a in selected_a)
                      for item in ITEMS})
    manifest = {path: hashlib.sha256(raw).hexdigest() for path, raw in sorted(sources.items())}
    return dict(source_pr="https://github.com/yunjaei/squat-feedback/pull/174", source_sha=sha,
        script_sha256=hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        comparison_basis="자동 구간 [start_ms, end_ms), 시각 보정·감지 재배정 없음",
        threshold=0.23, reanalyzed_video=False, source_sha256=manifest,
        sessions=sessions, rows=rows, assessments=assessments, sensor_events=events, summary=summaries)


def csv_text(rows, columns):
    import io
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                      for k, v in row.items()} for row in rows)
    return out.getvalue()


def outputs(result):
    files = {"comparison.json": json.dumps(result, ensure_ascii=False, indent=2) + "\n"}
    for key, filename in (("rows", "heel_comparison.csv"), ("sessions", "session_summary.csv"),
                          ("sensor_events", "sensor_events.csv")):
        files[filename] = csv_text(result[key], list(result[key][0]))
    withheld = []
    for scope in result["summary"]:
        for item in ITEMS:
            subset = [a for a in result["assessments"] if a["scope"] == scope and a["item"] == item]
            reasons = Counter(a["reason"] for a in subset if a["status"] == "withheld")
            for reason, count in (reasons.items() or [("보류 없음", 0)]):
                withheld.append(dict(scope=scope, item=item, total=len(subset), withheld=count, reason=reason))
    files["withheld_summary.csv"] = csv_text(withheld, list(withheld[0]))
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-ref", default=SOURCE_SHA)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).parent / "outputs")
    parser.add_argument("--check", action="store_true", help="저장 결과와 완전 일치를 검사")
    args = parser.parse_args()
    result = build(*read_sources(args.source_ref))
    files = outputs(result)
    if args.check:
        for name, expected in files.items():
            if (args.output_dir / name).read_bytes().replace(b"\r\n", b"\n") != expected.encode("utf-8"):
                raise ValueError("생성 결과가 다릅니다: " + name)
    else:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name, body in files.items():
            (args.output_dir / name).write_bytes(body.encode("utf-8"))
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
