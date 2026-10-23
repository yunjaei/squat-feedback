"""계산 분리 확인: 6주차 CSV 전체를 7주차 계산과 대조한다. 자세 평가는 하지 않는다."""

import csv
import hashlib
import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from src.domain.assessment.measurements import depth_difference, trunk_angle


def load_previous(name):
    path = ROOT / "experiments" / "07" / "오윤식" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def read_frames(path):
    """실험용 CSV 읽기. 화면 밖 좌표를 보존해 계산 쪽이 None으로 처리하게 한다."""
    frames = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            frame, time_ms = int(row["frame"]), int(row["time_ms"])
            if frame < 0 or time_ms < 0:
                raise ValueError("음수 프레임 또는 시각")
            entry = frames.setdefault(frame, {"time_ms": time_ms, "points": {}, "missing": False})
            if entry["time_ms"] != time_ms:
                raise ValueError("같은 프레임의 시각 불일치")
            if row["landmark"] == "":
                if entry["missing"] or entry["points"] or any(row[key] for key in ("x", "y", "z", "visibility")):
                    raise ValueError("미검출 행 불일치")
                entry["missing"] = True
                continue
            landmark = int(row["landmark"])
            if entry["missing"] or landmark in entry["points"] or not 0 <= landmark <= 32:
                raise ValueError("관절 행 중복 또는 번호 오류")
            values = tuple(float(row[key]) if row[key] else None for key in ("x", "y", "visibility"))
            entry["points"][landmark] = values
    return frames


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def check_edges():
    check(depth_difference(0.4, 0.6) == 0.6 - 0.4, "높이 차이 방향")
    check(depth_difference(0.6, 0.4) < 0, "음수 높이 차이")
    for bad in (None, float("nan"), float("inf"), -0.01, 1.01):
        check(depth_difference(bad, 0.5) is None, "잘못된 관측 제외")
        check(trunk_angle(bad, 0.2, 0.5, 0.8, width=1280, height=720) is None, "각도 관측 제외")
    check(trunk_angle(0.5, 0.2, 0.5, 0.8, width=1280, height=720) == 0, "수직 각도")
    check(trunk_angle(0.8, 0.5, 0.5, 0.5, width=1280, height=720) == 90, "수평 각도")
    check(trunk_angle(0.5, 0.5, 0.5, 0.5, width=1280, height=720) is None, "겹친 관절")
    for width in (0, -1, float("nan"), float("inf")):
        try:
            trunk_angle(0.5, 0.2, 0.5, 0.8, width=width, height=720)
        except ValueError:
            pass
        else:
            raise AssertionError("잘못된 영상 크기를 허용함")


def main():
    previous_depth = load_previous("calculate_depth")
    previous_trunk = load_previous("calculate_trunk")
    check_edges()
    rows, sources = [], []
    for name in previous_depth.REPETITIONS:
        path = ROOT / "experiments" / "06" / "노지연" / "outputs" / f"{name}_pose.csv"
        frames = read_frames(path)
        old_frames = previous_depth.read_frames(path, include_x=True)
        check(len(frames) == len(old_frames), "프레임 수 불일치")
        comparisons = 0
        for frame, old_entry in old_frames:
            points = frames[frame]["points"]
            for side, shoulder, hip, knee in (("왼쪽", 11, 23, 25), ("오른쪽", 12, 24, 26)):
                sx, sy, _ = points.get(shoulder, (None, None, None))
                hx, hy, _ = points.get(hip, (None, None, None))
                _, ky, _ = points.get(knee, (None, None, None))
                depth_points = {key: (value[1], value[2]) for key, value in old_entry["points"].items()}
                old_depth = previous_depth.measure(depth_points, hip, knee)[0]
                old_trunk = previous_trunk.measure_trunk(old_entry["points"], shoulder, hip)[0]
                new_depth = depth_difference(hy, ky)
                new_trunk = trunk_angle(sx, sy, hx, hy, width=1280, height=720)
                for before, after in ((old_depth, new_depth), (old_trunk, new_trunk)):
                    check(before == after, f"계산 불일치: {name}, {frame}, {side}")
                    comparisons += 1
        rows.append(f"| {name} | {len(frames)} | {comparisons} | 전부 일치 |")
        sources.append(f"- `{path.name}` SHA-256: `{hashlib.sha256(path.read_bytes()).hexdigest()}`")
    output = Path(__file__).resolve().parent / "계산분리-검증결과.md"
    output.write_text(
        "# 계산 분리 검증 결과\n\n실행일: 2026-10-22. Python " + sys.version.split()[0]
        + ". 1280×720 축척, 좌우 각각, 가시성 필터 없음.\n\n"
        + "7주차 계산 함수를 기준으로 모든 기록 프레임의 두 항목을 비교했다.\n\n"
        + "| 입력 | 프레임 | 비교 횟수(좌우×두 항목) | 결과 |\n|---|---:|---:|---|\n"
        + "\n".join(rows) + "\n\n누락·화면 밖·비유한 좌표, 겹친 관절, 잘못된 영상 크기의 경계 확인 통과.\n\n"
        + "## 입력 식별\n\n" + "\n".join(sources)
        + "\n\n계산 이전의 일치 확인이며, 반복별 평가·가려짐 검출·실제 자세 정확도 검증은 아니다. "
        + "관절 인식과 영상 재생은 수행하지 않았다.\n", encoding="utf-8")
    print(output)
    print("\n".join(rows))


if __name__ == "__main__":
    main()
