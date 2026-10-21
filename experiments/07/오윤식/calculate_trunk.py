"""어깨·엉덩이 CSV 좌표로 상체 기울기를 계산하는 독립 실험."""

import math
from calculate_depth import BASE, INPUT, REPETITIONS, chart, read_frames


# 6주차 노지연 메모에 기록된 영상 크기. 축별 정규화 비율을 픽셀 축척으로 맞춘다.
WIDTH, HEIGHT = 1280, 720
SIDES = {"왼쪽": (11, 23), "오른쪽": (12, 24)}


def measure_trunk(points, shoulder, hip):
    """화면 위쪽 수직선에서 어깨–엉덩이 선이 기운 크기와 관측값 반환."""
    sx, sy, sv = points.get(shoulder, (None, None, None))
    hx, hy, hv = points.get(hip, (None, None, None))
    visibility = min(sv, hv) if sv is not None and hv is not None else None
    if any(value is None for value in (sx, sy, hx, hy)):
        return None, visibility
    dx, up = (sx - hx) * WIDTH, (hy - sy) * HEIGHT
    if math.hypot(dx, up) == 0:
        return None, visibility
    return math.degrees(math.atan2(abs(dx), up)), visibility


def main():
    output = BASE / "outputs"
    output.mkdir(exist_ok=True)
    sections, summary = [], []
    for name in REPETITIONS:
        frames = read_frames(INPUT / f"{name}_pose.csv", include_x=True)
        series = {side: [measure_trunk(entry["points"], shoulder, hip) for _, entry in frames]
                  for side, (shoulder, hip) in SIDES.items()}
        rows = []
        for side, pairs in series.items():
            angles = [angle for angle, _ in pairs if angle is not None]
            low = sum(v is not None and v < 0.5 for _, v in pairs)
            minimum = f"{min(angles):.2f}" if angles else "계산 불가"
            maximum = f"{max(angles):.2f}" if angles else "계산 불가"
            rows.append(f"<tr><td>{side}</td><td>{len(angles)}/{len(frames)}</td><td>{minimum}</td><td>{maximum}</td></tr>")
            summary.append(f"| {name} | {side} | {len(angles)}/{len(frames)} | {minimum} | {maximum} | {low} |")
        sections.append(f'<section><h2>{name}</h2><h3>상체 기울기 크기(도)</h3>{chart(frames, series, REPETITIONS[name], bounds=(0, 180))}<table><tr><th>몸 기준 방향</th><th>계산 가능/기록 프레임</th><th>최소 각도</th><th>최대 각도</th></tr>{"".join(rows)}</table></section>')
    header = '''<!doctype html><html lang="ko"><meta charset="utf-8"><title>상체 기울기 측정</title><style>body{font:16px 'Malgun Gothic',sans-serif;background:#eef2f7;color:#172638;max-width:1040px;margin:32px auto;padding:0 24px}header,section{background:white;border-radius:12px;padding:28px;margin-bottom:24px}p{line-height:1.7}svg{width:100%;font-size:13px}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:10px;border-bottom:1px solid #ddd}</style><header><h1>상체 앞뒤 기울기 · 계산 결과</h1><p>어깨–엉덩이 선과 화면 위쪽 수직선 사이의 각도입니다. 0°는 수직, 90°는 수평입니다. 값이 클수록 화면 수직선에서 더 기울어져 있습니다.</p><p>파란 선: 몸 기준 왼쪽(11·23), 갈색 선: 몸 기준 오른쪽(12·24).</p><p>입력은 노지연님의 720p CSV입니다. x·y 좌표에 각각 1280·720을 곱해 축척을 맞춘 뒤 각도를 계산했습니다. 원본 영상 크기는 노지연님의 메모를 근거로 합니다.</p><p>몸이 어느 방향을 향하는지 확인하지 않아 앞·뒤의 방향은 구분하지 않고 기울기 크기를 표시합니다. 카메라 기울기는 보정하지 않았으며 판정 임계값도 정하지 않았습니다.</p><p>배경의 반복 구간은 6주차 원본 영상 요약 기록입니다. 가려진 관절에서도 값이 계산될 수 있으므로 영상 대조가 필요합니다.</p><p><a href="depth_report.html">내려간 정도 그래프</a></p></header>'''
    header = header.replace("</header>", "<p>왼쪽·오른쪽은 스쿼트를 수행하는 사람 본인의 신체 기준입니다. 파란 선은 본인의 왼쪽, 갈색 선은 본인의 오른쪽이며 화면 좌우와 구분합니다.</p><p>이번 영상에서는 본인의 왼쪽이 카메라에 가까운 쪽으로 보입니다(추측). 오른쪽 무릎의 낮은 가시성만으로 확정하지 않았습니다.</p></header>")
    (output / "trunk_report.html").write_text(header + "".join(sections) + "</html>", encoding="utf-8")
    (output / "trunk_summary.md").write_text("# 상체 기울기 계산 요약\n\n화면 수직선 기준 각도(도), 자세 판정이 아닌 측정값.\n\n| 영상 | 방향 | 계산 가능/기록 프레임 | 최소 각도 | 최대 각도 | visibility < 0.5 프레임 |\n|---|---|---:|---:|---:|---:|\n" + "\n".join(summary) + "\n", encoding="utf-8")
    print("\n".join(summary))


if __name__ == "__main__":
    main()
