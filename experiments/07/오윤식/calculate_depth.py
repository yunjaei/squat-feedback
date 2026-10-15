"""6주차 좌표로 엉덩이–무릎 높이 차이를 표시하는 독립 실험. 표준 라이브러리만 사용."""

import csv
import hashlib
import math
from pathlib import Path


BASE = Path(__file__).resolve().parent
INPUT = BASE.parents[1] / "06" / "노지연" / "outputs"
SIDES = {"왼쪽": (23, 25, "#1265ba"), "오른쪽": (24, 26, "#b45309")}
# 6주차 작성자의 원본 영상 요약 구간. 자동 인식 결과가 아니다.
REPETITIONS = {
    "01_normal": [("1-1", 0, 5000), ("1-2", 5000, 12000), ("1-3", 12000, 19000), ("1-4", 19000, 27000)],
    "02_shallow": [("2-1", 0, 3000), ("2-2", 3000, 8000), ("2-3", 8000, 12000), ("2-4", 12000, 16000), ("2-5", 16000, 21000)],
    "03_occluded": [("3-1", 0, 5000), ("3-2", 5000, 10000), ("3-3", 10000, 15000)],
}
INTERVAL_NOTE = '<p>배경 구간·반복 번호는 오윤식 6주차 원본 영상 시간 기록입니다. 초 단위 요약 구간이며 자동 횟수 인식이나 정확한 동작 시작·완료 시각이 아닙니다. 기록 구간 밖은 배경을 칠하지 않았습니다.</p>'
SOURCE_NOTE = '<p><a href="../../../06/오윤식/LearnOpenCV%20예제%20실행기록.md">6주차 구간 기록 출처</a> · 4K 원본 기록을 720p CSV 시간축에겹쳐 표시했습니다. fps·프레임 수 유지 보고를 참고했으며 두 영상의 동작 시각을 이번에 직접 대조하지 않았습니다.</p>'


def read_frames(path, include_x=False):
    """미감지 행은 보존하고, 중복 관절·시각 충돌은 오류로 알린다."""
    frames = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"frame", "time_ms", "landmark", "y", "visibility"}
        if include_x:
            required.add("x")
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"필수 열 누락: {path.name}")
        for row in reader:
            frame, time = int(row["frame"]), int(row["time_ms"])
            if frame < 0 or time < 0:
                raise ValueError("음수 프레임 또는 시각")
            entry = frames.setdefault(frame, {"time": time, "points": {}})
            if entry["time"] != time:
                raise ValueError("같은 프레임의 시각 불일치")
            if row["landmark"] == "":
                if entry["points"] or entry.get("missing"):
                    raise ValueError("미감지 행 중복 또는 관절 행과 혼재")
                entry["missing"] = True
                continue
            landmark = int(row["landmark"])
            if entry.get("missing") or landmark in entry["points"]:
                raise ValueError("중복 관절 또는 미감지 행과 혼재")
            if not 0 <= landmark <= 32:
                raise ValueError("관절 번호 범위 오류")
            keys = ("x", "y", "visibility") if include_x else ("y", "visibility")
            values = tuple(float(row[key]) if row[key] else None for key in keys)
            if any(v is not None and (not math.isfinite(v) or not 0 <= v <= 1) for v in values):
                raise ValueError("좌표 또는 visibility 범위 오류")
            entry["points"][landmark] = values
    ordered = sorted(frames.items())
    if not ordered:
        raise ValueError("빈 CSV")
    if any(a[1]["time"] >= b[1]["time"] for a, b in zip(ordered, ordered[1:])):
        raise ValueError("시각이 증가하지 않음")
    return ordered


def measure(points, hip, knee):
    """화면 높이 대비 비율. 양수: 엉덩이가 무릎보다 위, 음수: 아래."""
    hip_y, hip_v = points.get(hip, (None, None))
    knee_y, knee_v = points.get(knee, (None, None))
    gap = None if hip_y is None or knee_y is None else knee_y - hip_y
    visibility = None if hip_v is None or knee_v is None else min(hip_v, knee_v)
    return gap, visibility


def chart(frames, series, repetitions, bounds=(-0.2, 0.4), end_ms=None):
    """누락 프레임 사이에는 선을 연결하지 않는다. 모든 영상에 같은 세로축 사용."""
    lo, hi = bounds
    end = max(frames[-1][1]["time"], 1, end_ms or 0)
    def x(time):
        return 75 + time / end * 820
    def y(value):
        return 230 - (value - lo) / (hi - lo) * 200
    parts = ['<svg viewBox="0 0 940 285" role="img" aria-label="시간에 따른 값">']
    for index, (label, start, stop) in enumerate(repetitions):
        left, right = x(max(start, 0)), x(min(stop, end))
        if right <= left:
            continue
        fill = "#edf3fc" if index % 2 == 0 else "#f5f1e9"
        parts.append(f'<rect x="{left:.2f}" y="30" width="{right-left:.2f}" height="200" fill="{fill}"/><text x="{(left+right)/2:.2f}" y="21" text-anchor="middle">{label} ({start/1000:g}–{stop/1000:g}초)</text>')
        parts.append(f'<path d="M{left:.2f} 30V230" stroke="#9aa9bc" stroke-dasharray="3 4"/>')
    if repetitions and repetitions[-1][2] <= end:
        parts.append(f'<path d="M{x(repetitions[-1][2]):.2f} 30V230" stroke="#9aa9bc" stroke-dasharray="3 4"/>')
    for tick in range(5):
        value = lo + (hi - lo) * tick / 4
        yy = y(value)
        parts.append(f'<path d="M75 {yy}H895" stroke="#d9e1eb"/><text x="65" y="{yy+4}" text-anchor="end">{value:.2f}</text>')
        time = end * tick / 4
        xx = x(time)
        parts.append(f'<text x="{xx}" y="254" text-anchor="middle">{time/1000:.1f}</text>')
    parts.append('<text x="895" y="278" text-anchor="end">원본 영상 시각(초)</text>')
    parts.append(f'<path d="M75 {y(0)}H895" stroke="#6b7280" stroke-dasharray="5 5"/>')
    for side, (_, _, color) in SIDES.items():
        segments, current, previous = [], [], None
        for (frame, entry), pair in zip(frames, series[side]):
            value = pair[0]
            if value is None or (previous is not None and frame != previous + 1):
                if current:
                    segments.append(current)
                current = []
            if value is not None:
                if not lo <= value <= hi:
                    raise ValueError("그래프 범위 초과: 축 범위를 조정하세요")
                current.append(f'{x(entry["time"]):.2f},{y(value):.2f}')
            previous = frame
        if current:
            segments.append(current)
        for segment in segments:
            parts.append(f'<polyline points="{" ".join(segment)}" fill="none" stroke="{color}" stroke-width="1.8"/>')
    return "".join(parts) + "</svg>"


def main():
    output = BASE / "outputs"
    output.mkdir(exist_ok=True)
    sections, summaries = [], []
    for name in ("01_normal", "02_shallow", "03_occluded"):
        path = INPUT / f"{name}_pose.csv"
        frames = read_frames(path)
        series = {side: [measure(entry["points"], hip, knee) for _, entry in frames]
                  for side, (hip, knee, _) in SIDES.items()}
        rows = []
        for side, pairs in series.items():
            values = [gap for gap, _ in pairs if gap is not None]
            low = sum(v is not None and v < 0.5 for _, v in pairs)
            minimum = f"{min(values):.6f}" if values else "계산 불가"
            maximum = f"{max(values):.6f}" if values else "계산 불가"
            rows.append(f'<tr><td>{side}</td><td>{len(values)}/{len(frames)}</td><td>{minimum}</td><td>{maximum}</td></tr>')
            summaries.append(f"| {name} | {side} | {len(values)}/{len(frames)} | {minimum} | {maximum} | {low} |")
        missing = frames[-1][0] - frames[0][0] + 1 - len(frames)
        repetitions = REPETITIONS[name]
        sections.append(f'<section><h2>{name} · 6주차 관찰 횟수 {len(repetitions)}회</h2><p>좌표 프레임 {len(frames)}개 · 기록 범위 안 누락 프레임 {missing}개 · 마지막 시각 {frames[-1][1]["time"]} ms</p><p>배경 구간·반복 번호는 오윤식 6주차 원본 영상 시간 기록입니다. 초 단위 요약 구간이며 자동 횟수 인식이나 정확한 동작 시작·완료 시각이 아닙니다. 기록 구간 밖은 배경을 칠하지 않았습니다.</p><h3>엉덩이–무릎 높이 차이 (화면 높이 대비 비율)</h3>{chart(frames, series, repetitions)}<table><tr><th>몸 기준 방향</th><th>계산 가능/기록 프레임</th><th>최솟값</th><th>최댓값</th></tr>{"".join(rows)}</table><p><a href="../../../06/오윤식/LearnOpenCV%20예제%20실행기록.md">6주차 구간 기록 출처</a> · 4K 원본 기록을 720p CSV 시간축에겹쳐 표시했습니다. fps·프레임 수 유지 보고를 참고했으며 두 영상의 동작 시각을 이번에 직접 대조하지 않았습니다.</p><p class="small">입력 SHA-256: {hashlib.sha256(path.read_bytes()).hexdigest()}</p></section>')
    document = '''<!doctype html><html lang="ko"><meta charset="utf-8"><title>7주차 내려간 정도 측정</title><style>body{font:16px 'Malgun Gothic',sans-serif;background:#eef2f7;color:#172638;margin:32px auto;padding:0 24px;max-width:1040px}section,header{background:white;padding:28px;border-radius:12px;margin-bottom:24px}h1{font-size:28px}h3{font-size:17px}p{line-height:1.7}svg{width:100%;font-size:13px}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:10px;border-bottom:1px solid #dde4ec;text-align:left}.small{font-size:11px;overflow-wrap:anywhere}.left{color:#1265ba}.right{color:#b45309}</style><header><h1>내려간 정도 · 첫 계산 결과</h1><p>계산식: <b>무릎 y − 엉덩이 y</b>. 값이 작을수록 엉덩이가 무릎 높이에 가까워지거나 아래로 내려갑니다. 0은 화면에서 같은 높이이며 합격선이 아닙니다.</p><p><span class="left">● 몸 기준 왼쪽 (23·25)</span>　<span class="right">● 몸 기준 오른쪽 (24·26)</span></p><p>좌표로 계산한 관측값입니다. 자세 판정·횟수 인식은 하지 않습니다. 가려진 관절에서도 값이 계산될 수 있으므로 영상 대조가 필요합니다.</p><p>카메라 거리·기울기에 영향을 받는 화면 높이 비율이며 cm나 실제 하강 거리가 아닙니다. 그래프는 기존 관절 좌표 CSV로 계산했습니다. 이후 가려짐 영상의 일부 장면을 원본·관절 표시 영상과 대조했으며, 관절 인식은 다시 실행하지 않았습니다.</p></header>'''
    document = document.replace("</header>", "<p>왼쪽·오른쪽은 스쿼트를 수행하는 사람 본인의 신체 기준입니다. 파란 선은 본인의 왼쪽, 갈색 선은 본인의 오른쪽이며 화면 좌우와 구분합니다.</p><p>이번 영상에서는 본인의 왼쪽이 카메라에 가까운 쪽으로 보입니다(추측). 오른쪽 무릎의 낮은 가시성만으로 확정하지 않았습니다.</p></header>")
    # 모든 영상에 공통인 안내는 맨 위에 한 번만 표시한다.
    sections = [section.replace(INTERVAL_NOTE, "").replace(SOURCE_NOTE, "") for section in sections]
    document = document.replace("</header>", INTERVAL_NOTE + SOURCE_NOTE.replace("시간축에겹쳐", "시간축에 겹쳐") + "</header>")
    (output / "depth_report.html").write_text(document + "".join(sections) + "</html>", encoding="utf-8")
    (output / "depth_summary.md").write_text("# 내려간 정도 계산 요약\n\n공식 판정이 아닌 실험 계산값. 원본 영상 시각을 사용.\n\n| 영상 | 방향 | 계산 가능/기록 프레임 | 최솟값 | 최댓값 | visibility < 0.5 프레임 |\n|---|---|---:|---:|---:|---:|\n" + "\n".join(summaries) + "\n", encoding="utf-8")
    print(output / "depth_report.html")
    print("\n".join(summaries))


if __name__ == "__main__":
    main()
