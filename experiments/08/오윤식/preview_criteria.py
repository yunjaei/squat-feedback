"""임시 기준의 동작과 결과 자료형을 확인한다. 실제 정확도 채점이 아니다."""

import csv
import json
import math
from dataclasses import asdict
from pathlib import Path

from .verify_measurements import ROOT, check, load_previous, read_frames
from src.domain.assessment.measurements import depth_difference, trunk_angle
from src.domain.assessment.evaluate import TemporaryCriteria, assess_repetitions
from src.domain.models.assessment import AssessmentResult, Evidence, Measurement
from src.domain.models.pose import PoseLandmark
from src.domain.models.repetition import Repetition


# 임시값: 개인 시험용 기준이다. Q06 최종 판정 기준이나 임상·자세 권장 수치가 아니다.
# 7주차의 참고값을 유지한다. 0.5가 좌표 정확도 50%를 뜻하지는 않는다.
MIN_VISIBILITY = 0.5
# 대부분의 기록 프레임을 요구하면서 일부 누락을 허용하는 시험 시작값. 검증으로 산출하지 않았다.
MIN_VALID_RATIO = 0.8
# 약 29.97fps에서 약 여섯 프레임 간격의 공백을 표시하는 시험값. 허용 손실의 검증값은 아니다.
MAX_GAP_MS = 200
# 관찰된 왼쪽 정상 반복과 얕음 영상의 최소 높이 차이 사이에서 고른 값. 같은 데이터로 채점하지 않는다.
DEPTH_MAX = 0.08
# 관측된 각도 범위 안에서 두 출력 분기를 시험하려고 고른 둥근 수치. 자세 기준의 근거는 없다.
TRUNK_MAX_DEG = 40.0

CRITERIA = TemporaryCriteria(DEPTH_MAX, TRUNK_MAX_DEG, MIN_VISIBILITY, MIN_VALID_RATIO, MAX_GAP_MS)


def read_landmarks(path: Path) -> list[PoseLandmark]:
    """CSV의 중복·미검출 행을 확인하고 #110 자료형으로 변환한다."""
    read_frames(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [PoseLandmark(
            frame=int(row["frame"]), time_ms=int(row["time_ms"]),
            landmark=int(row["landmark"]) if row["landmark"] else None,
            **{key: float(row[key]) if row[key] else None for key in ("x", "y", "z", "visibility")},
        ) for row in csv.DictReader(stream)]


def observation(points, item, side, *, width, height):
    shoulder, hip, knee = (11, 23, 25) if side == "왼쪽" else (12, 24, 26)
    required = (hip, knee) if item == "depth" else (shoulder, hip)
    for landmark in required:
        point = points.get(landmark)
        if point is None or any(value is None or not math.isfinite(value)
                                or not 0 <= value <= 1 for value in point):
            return None
        if point[2] < MIN_VISIBILITY:
            return None
    if item == "depth":
        return depth_difference(points[hip][1], points[knee][1])
    sx, sy, _ = points[shoulder]
    hx, hy, _ = points[hip]
    return trunk_angle(sx, sy, hx, hy, width=width, height=height)


def preview(landmarks: list[PoseLandmark], repetition: Repetition, item, side, *, width, height):
    """정식 평가 함수를 실행하고 표에 쓸 진단용 비율·공백만 별도로 집계한다."""
    results = assess_repetitions(landmarks, [repetition], width=width, height=height,
                                side={"왼쪽": "left", "오른쪽": "right"}[side], criteria=CRITERIA)
    if not results:
        return None
    start_ms, end_ms = repetition.start_ms, repetition.end_ms
    frames = {}
    for landmark in landmarks:
        entry = frames.setdefault(landmark.frame, {"time_ms": landmark.time_ms, "points": {}})
        if entry["time_ms"] != landmark.time_ms:
            raise ValueError("같은 프레임의 시각이 다릅니다.")
        if landmark.landmark is not None:
            entry["points"][landmark.landmark] = (landmark.x, landmark.y, landmark.visibility)
    # 시작·종료 경계와 유효 관측 사이의 최대 공백을 함께 확인한다.
    selected = [entry for entry in frames.values() if start_ms <= entry["time_ms"] < end_ms]
    observed = [(entry["time_ms"], observation(entry["points"], item, side, width=width, height=height))
                for entry in selected]
    valid = [(time_ms, value) for time_ms, value in observed if value is not None]
    ratio = len(valid) / len(selected) if selected else 0
    times = [start_ms, *(time_ms for time_ms, _ in sorted(valid)), end_ms]
    max_gap = max((b - a for a, b in zip(times, times[1:])), default=end_ms - start_ms)
    result = next(result for result in results if result.item == item)
    return result, ratio, max_gap


def check_contract():
    sample = AssessmentResult(1, "depth", "good", Measurement("hip_knee_y_difference", 0.05, "ratio"),
                              "시험 입력입니다.", Evidence(100, 900))
    wire = json.loads(json.dumps(asdict(sample), ensure_ascii=False, allow_nan=False))
    check(set(wire) == {"rep_index", "item", "status", "measurement", "reason", "evidence"}, "약속서 필드 불일치")
    check(set(wire["measurement"]) == {"name", "value", "unit"}, "측정값 필드 불일치")
    check(wire["evidence"] == {"start_ms": 100, "end_ms": 900}, "근거 구간 변환")
    withheld = AssessmentResult(1, "trunk_lean", "withheld", None, "관절 정보가 없습니다.", Evidence(100, 900))
    check(json.loads(json.dumps(asdict(withheld)))["measurement"] is None, "보류의 null 변환")
    # 기록된 관측이 모두 유효해도 중간에 긴 미처리 구간이 있으면 보류한다.
    landmarks = [PoseLandmark(i, t, number, 0.5, y, None, 1.0)
                 for i, t in enumerate((0, 33, 66, 900, 933, 966)) for number, y in ((23, 0.4), (25, 0.45))]
    repetition = Repetition(1, 0, None, 1000, True, "final")
    result, ratio, _ = preview(landmarks, repetition, "depth", "왼쪽", width=1280, height=720)
    check(ratio == 1 and result.status == "withheld", "행 없음 구간의 보류")
    empty, _, _ = preview([], repetition, "depth", "왼쪽", width=1280, height=720)
    check(empty.status == "withheld" and empty.measurement is None, "빈 입력 보류")
    unfinished = Repetition(2, 1000, None, None, False, "final")
    check(preview([], unfinished, "depth", "왼쪽", width=1280, height=720) is None, "불완전 반복 제외")
    missed = [PoseLandmark(frame=0, time_ms=0, landmark=None, x=None, y=None, z=None, visibility=None)]
    withheld, _, _ = preview(missed, repetition, "depth", "왼쪽", width=1280, height=720)
    check(withheld.status == "withheld", "미검출 행 전달")
    contradictory = Repetition(3, 0, None, None, True, "final")
    try:
        preview([], contradictory, "depth", "왼쪽", width=1280, height=720)
    except ValueError:
        pass
    else:
        raise AssertionError("모순된 완료 입력을 관측 보류로 처리함")


def main():
    check_contract()
    previous = load_previous("calculate_depth")
    base = Path(__file__).resolve().parent
    output = base / "outputs"
    output.mkdir(exist_ok=True)
    rows, exported = [], 0
    for name, repetitions in previous.REPETITIONS.items():
        path = ROOT / "experiments" / "06" / "노지연" / "outputs" / f"{name}_pose.csv"
        landmarks = read_landmarks(path)
        results = []
        for index, (_, start_ms, end_ms) in enumerate(repetitions, 1):
            # 수동 요약 구간을 시험상 완전한 반복으로 표현한다. 최저점은 추정하지 않는다.
            repetition = Repetition(index, start_ms, None, end_ms, True, "final")
            for item in ("depth", "trunk_lean"):
                for side in ("왼쪽", "오른쪽"):
                    result, ratio, gap = preview(landmarks, repetition, item, side, width=1280, height=720)
                    value = f"{result.measurement.value:.6f}" if result.measurement else "보류"
                    recorded_count = len({point.frame for point in landmarks if start_ms <= point.time_ms < end_ms})
                    valid_count = round(recorded_count * ratio)
                    excluded_count = recorded_count - valid_count
                    rows.append(f"| {name} | {index} | {item} | {side} | {valid_count}/{recorded_count} | {excluded_count} | {ratio:.1%} | {gap} | {value} | {result.status} |")
                    # 파일 안에서는 외부 결과 필드를 늘리지 않고 왼쪽 시험 결과만 저장한다.
                    if side == "왼쪽":
                        results.append(asdict(result))
        (output / f"{name}_assessment.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        exported += len(results)
    (base / "임시기준-시험결과.md").write_text(
        "# 임시 기준 시험 결과\n\n2026-10-22. Python 3.12.10. 6주차 1280×720 CSV, 수동 요약 구간, 시작 포함·끝 제외.\n\n"
        "가시성 0.5, 유효 비율 80%, 최대 공백 200ms, 깊이 문턱값 0.08, 상체 문턱값 40도는 모두 임시값이다.\n"
        "왼쪽을 시험 설정으로 선택하고 오른쪽은 비교용으로 기록했다. 양쪽을 평균하거나 자동 대체하지 않았다.\n"
        "#110의 PoseLandmark·Repetition을 실제 입력으로 사용했다. 반복 구간은 기존 관찰 기록이며 complete를 자동 검증하지 않았다. 완전 반복이라고 가정한 시험이다.\n\n"
        "reason은 화면에 표시할 짧은 문장으로 작성하고, 진단 수치는 아래 표에 따로 기록했다. 평가 결과 형식과 측정 이름·단위는 약속서 3절(D37)을 따른다.\n\n"
        "| 입력 | 반복 | 항목 | 방향 | 유효/기록 프레임 | 제외 프레임 | 유효 비율 | 최대 공백 ms | 대표값 | 시험 상태 |\n"
        "|---|---:|---|---|---:|---:|---:|---:|---:|---|\n" + "\n".join(rows)
        + "\n\n가려짐 영상에서 good이 나와도 좌표 정확성이나 자세가 검증됐다는 뜻이 아니다. 높은 가시성의 잘못된 관절은 놓칠 수 있다.\n"
        "유효 비율의 분모는 기록된 프레임이며, 미처리 구간은 시간 공백으로 별도 확인한다. 정확한 누락 개수는 추정하지 않는다.\n"
        "상태·측정값·이유·근거 구간은 src/domain/assessment/evaluate.py의 assess_repetitions가 생성했다. JSON은 약속서 3절 구조다.\n",
        encoding="utf-8")
    print(f"자료형 JSON 변환·관측 공백 확인 통과. 시험 표 {len(rows)}행, 영상별 왼쪽 결과 총 {exported}개 생성.")


if __name__ == "__main__":
    main()
