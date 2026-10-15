"""일반·가려짐 영상의 측정값을 같은 축으로 비교한다. 관절 인식은 재실행하지 않는다."""

from calculate_depth import BASE, INPUT, REPETITIONS, SIDES, read_frames, measure, chart
from calculate_trunk import measure_trunk, SIDES as TRUNK_SIDES


def main():
    records = {}
    for name in ("01_normal", "03_occluded"):
        frames = read_frames(INPUT / f"{name}_pose.csv", include_x=True)
        depth = {side: [] for side in SIDES}
        trunk = {side: [] for side in SIDES}
        for _, entry in frames:
            points = entry["points"]
            depth_points = {key: (value[1], value[2]) for key, value in points.items()}
            for side, (hip, knee, _) in SIDES.items():
                depth[side].append(measure(depth_points, hip, knee))
                trunk[side].append(measure_trunk(points, *TRUNK_SIDES[side]))
        records[name] = (frames, depth, trunk)

    sections = []
    for title, index, bounds, unit in (
        ("내려간 정도", 1, (-0.2, 0.4), "화면 높이 대비 비율"),
        ("상체 기울기", 2, (0, 60), "도 · 비교 화면 세로축 0 ~ 60°"),
    ):
        panels, rows = [], []
        for name, label in (("01_normal", "일반 영상 · 4회"), ("03_occluded", "가려짐 영상 · 3회")):
            frames, depth, trunk = records[name]
            series = (None, depth, trunk)[index]
            panels.append(f'<article><h3>{label} <small>{name}</small></h3>{chart(frames, series, REPETITIONS[name], bounds=bounds, end_ms=30000)}</article>')
            for side, pairs in series.items():
                values = [value for value, _ in pairs if value is not None]
                precision = 6 if index == 1 else 2
                rows.append(f'<tr><td>{label}</td><td>{side}</td><td>{min(values):.{precision}f}</td><td>{max(values):.{precision}f}</td></tr>')
        sections.append(f'<section><h2>{title} <small>({unit})</small></h2>{"".join(panels)}<table><tr><th>영상</th><th>몸 기준 방향</th><th>최솟값</th><th>최댓값</th></tr>{"".join(rows)}</table></section>')

    header = '''<!doctype html><html lang="ko"><meta charset="utf-8"><title>일반·가려짐 비교</title>
<style>body{font:16px 'Malgun Gothic',sans-serif;background:#eef2f7;color:#172638;max-width:1100px;margin:30px auto;padding:0 20px}header,section{background:white;border-radius:12px;padding:26px;margin-bottom:24px}p{line-height:1.7}svg{width:100%;font-size:13px}small{font-size:14px;font-weight:normal;color:#526172}table{width:100%;border-collapse:collapse}th,td{padding:10px;text-align:left;border-bottom:1px solid #dde4ec}article+article{border-top:1px solid #dde4ec;margin-top:16px}</style>
<header><h1>일반 영상과 가려짐 영상 비교</h1>
<p>노지연님의 720p 관절 좌표 CSV에서 같은 공식으로 계산했습니다. 각 항목의 위쪽은 일반 영상, 아래쪽은 가려짐 영상입니다.</p>
<p><span style="color:#1265ba">● 몸 기준 왼쪽</span>　<span style="color:#b45309">● 몸 기준 오른쪽</span></p>
<p>가로축은 모두 영상 시작 기준 0 ~ 30초입니다. 영상이 끝난 뒤의 빈 구간은 데이터가 없는 구간입니다. 같은 시각이 같은 동작 단계라는 뜻은 아니며, 반복 수·속도가 달라 프레임별 차이를 직접 계산하지 않았습니다.</p>
<p>내려간 정도는 무릎 y − 엉덩이 y, 기울기는 어깨–엉덩이 선과 화면 위쪽 수직선 사이 각도입니다. 각 항목의 두 그래프는 같은 세로축을 사용합니다. 기울기는 변화를 보기 쉽게 기존 화면의 0 ~ 180°에서 0 ~ 60°로 축만 확대했으며 계산값은 같습니다.</p>
<p>배경은 6주차 원본 영상의 초 단위 반복 요약 구간입니다. 4K 기록을 720p 시간축에 겹쳐 표시했으며 두 영상의 시각은 직접 대조하지 않았습니다.</p>
<p>일반 영상은 정상 범위나 정답을 뜻하지 않습니다. 동작·촬영 조건 차이도 있으므로 두 영상의 값 차이를 가려짐의 영향으로 단정할 수 없습니다. 가려진 관절에서도 값이 계산될 수 있으므로 영상 대조가 필요합니다.</p>
<p><a href="depth_report.html">내려간 정도 원래 결과</a> · <a href="trunk_report.html">상체 기울기 원래 결과</a></p></header>'''
    header = header.replace("</header>", "<p>왼쪽·오른쪽은 스쿼트를 수행하는 사람 본인의 신체 기준입니다. 파란 선은 본인의 왼쪽, 갈색 선은 본인의 오른쪽이며 화면 좌우와 구분합니다.</p><p>이번 영상에서는 본인의 왼쪽이 카메라에 가까운 쪽으로 보입니다(추측). 오른쪽 무릎의 낮은 가시성만으로 확정하지 않았습니다.</p></header>")
    output = BASE / "outputs" / "normal_occluded_comparison.html"
    output.parent.mkdir(exist_ok=True)
    output.write_text(header + "".join(sections) + "</html>", encoding="utf-8")
    print("일반·가려짐 비교 그래프 생성 완료")


if __name__ == "__main__":
    main()
