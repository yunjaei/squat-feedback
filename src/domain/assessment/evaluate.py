"""두 항목의 반복별 평가. 영상·파일·반복 인식 코드는 호출하지 않는다."""

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from numbers import Real
from typing import Literal

from src.domain.assessment.measurements import depth_difference, trunk_angle
from src.domain.models.assessment import AssessmentResult, Evidence, Measurement
from src.domain.models.pose import PoseLandmark
from src.domain.models.repetition import Repetition


@dataclass(frozen=True)
class TemporaryCriteria:
    """개인 시험 설정이며 Q06 최종 기준이 아니다. 선택 이유는 8주차 메모 참고."""

    # 임시값: 정상·얕음의 기존 왼쪽 높이 차이 사이에서 고른 시연용 값.
    depth_max: float = 0.08
    # 임시값: 출력 분기를 시험하려고 고른 각도. 실제 권장 자세의 근거는 없다.
    trunk_max_deg: float = 40.0
    # 임시값: 7주차 참고값을 유지한다. 좌표 정확도의 확률이 아니다.
    min_visibility: float = 0.5
    # 임시값: 대부분의 기록 관측을 요구하는 시험 시작값.
    min_valid_ratio: float = 0.8
    # 임시값: 비율이 높아도 약 여섯 프레임 간격의 공백을 드러내기 위한 값.
    max_gap_ms: int = 200


def _finite(value: object) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


def _integer(value: object, minimum: int = 0) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def _validate_settings(width, height, side, criteria):
    if side not in ("left", "right"):
        raise ValueError("분석할 신체 방향은 left 또는 right여야 합니다.")
    if not all(_finite(value) and value > 0 for value in (width, height)):
        raise ValueError("영상 가로·세로 크기는 유한한 양수여야 합니다.")
    bounds = ((criteria.depth_max, -1, 1), (criteria.trunk_max_deg, 0, 180),
              (criteria.min_visibility, 0, 1), (criteria.min_valid_ratio, 0, 1))
    if any(not _finite(value) or not lo <= value <= hi for value, lo, hi in bounds):
        raise ValueError("임시 평가 설정의 수치 범위가 올바르지 않습니다.")
    if not _integer(criteria.max_gap_ms, 1):
        raise ValueError("관측 최대 공백은 양의 정수 ms여야 합니다.")


def _frames(landmarks: Iterable[PoseLandmark]):
    grouped = {}
    for point in landmarks:
        if not _integer(point.frame) or not _integer(point.time_ms):
            raise ValueError("프레임과 시각은 0 이상의 정수여야 합니다.")
        entry = grouped.setdefault(point.frame, (point.time_ms, {}))
        time_ms, points = entry
        if time_ms != point.time_ms:
            raise ValueError("같은 프레임의 시각이 다릅니다.")
        if point.landmark is not None and not _integer(point.landmark):
            raise ValueError("관절 번호는 0 ~ 32 또는 None이어야 합니다.")
        if point.landmark is not None and point.landmark > 32:
            raise ValueError("관절 번호는 0 ~ 32 또는 None이어야 합니다.")
        if point.landmark in points:
            raise ValueError("같은 프레임에 관절 또는 미검출 행이 중복됐습니다.")
        if points and (point.landmark is None or None in points):
            raise ValueError("미검출 행과 관절 행이 같은 프레임에 섞였습니다.")
        if point.landmark is None and any(value is not None for value in
                                          (point.x, point.y, point.z, point.visibility)):
            raise ValueError("미검출 행의 관절 값은 모두 None이어야 합니다.")
        for value in (point.x, point.y, point.z, point.visibility):
            if value is not None and (not isinstance(value, Real) or isinstance(value, bool)):
                raise ValueError("관절 수치는 숫자 또는 None이어야 합니다.")
        points[point.landmark] = point
    ordered = [grouped[frame] for frame in sorted(grouped)]
    if any(a[0] >= b[0] for a, b in zip(ordered, ordered[1:])):
        raise ValueError("프레임 순서에서 시각이 증가하지 않습니다.")
    return ordered


def _validate_repetitions(repetitions):
    seen = set()
    for rep in repetitions:
        if not _integer(rep.rep_index, 1) or rep.rep_index in seen:
            raise ValueError("반복 번호는 중복 없는 양의 정수여야 합니다.")
        seen.add(rep.rep_index)
        if not isinstance(rep.complete, bool) or rep.source not in ("live", "final"):
            raise ValueError("반복의 완료 여부 또는 source가 올바르지 않습니다.")
        if not _integer(rep.start_ms):
            raise ValueError("반복 시작은 0 이상의 정수 ms여야 합니다.")
        if rep.end_ms is not None and (not _integer(rep.end_ms) or rep.end_ms <= rep.start_ms):
            raise ValueError("반복 종료는 시작보다 뒤의 정수 ms여야 합니다.")
        if rep.complete and rep.end_ms is None:
            raise ValueError("완전한 반복에는 종료 시각이 필요합니다.")
        if rep.bottom_ms is not None:
            if (not _integer(rep.bottom_ms) or rep.bottom_ms < rep.start_ms
                    or (rep.end_ms is not None and rep.bottom_ms > rep.end_ms)):
                raise ValueError("반복 최저점 시각이 구간 밖에 있습니다.")


def _observe(points, item, side, width, height, criteria):
    if None in points:
        return None, "사람 미검출"
    shoulder, hip, knee = (11, 23, 25) if side == "left" else (12, 24, 26)
    required = (hip, knee) if item == "depth" else (shoulder, hip)
    for number in required:
        point = points.get(number)
        if point is None:
            return None, "필수 관절 누락"
        if point.x is None or point.y is None or point.visibility is None:
            return None, "필수 관절 값 누락"
        if not all(_finite(value) for value in (point.x, point.y, point.visibility)):
            return None, "유한하지 않은 관절 값"
        if not 0 <= point.x <= 1 or not 0 <= point.y <= 1:
            return None, "화면 밖 좌표"
        if not 0 <= point.visibility <= 1:
            return None, "가시성 범위 밖"
        if point.visibility < criteria.min_visibility:
            return None, "낮은 가시성"
    if item == "depth":
        return depth_difference(points[hip].y, points[knee].y), None
    value = trunk_angle(points[shoulder].x, points[shoulder].y, points[hip].x, points[hip].y,
                        width=width, height=height)
    return value, "어깨·엉덩이 좌표 겹침" if value is None else None


def _assess_item(selected, rep, item, side, width, height, criteria):
    valid, failures = [], Counter()
    for time_ms, points in selected:
        value, reason = _observe(points, item, side, width, height, criteria)
        if value is None:
            failures[reason] += 1
        else:
            valid.append((time_ms, value))
    ratio = len(valid) / len(selected) if selected else 0.0
    times = [rep.start_ms, *(time_ms for time_ms, _ in valid), rep.end_ms]
    gaps = [(b - a, a, b) for a, b in zip(times, times[1:])]
    gap_ms, gap_start, gap_end = max(gaps, key=lambda gap: gap[0])
    side_name = "왼쪽" if side == "left" else "오른쪽"
    if not valid or ratio < criteria.min_valid_ratio or gap_ms > criteria.max_gap_ms:
        details = []
        if not selected:
            details.append("구간에 처리된 프레임 기록이 없습니다")
        elif not valid:
            details.append("필요한 관절의 유효 관측이 없습니다")
        if selected and ratio < criteria.min_valid_ratio:
            details.append(f"유효 관측 {len(valid)}/{len(selected)}프레임({ratio:.1%}), 임시 기준 {criteria.min_valid_ratio:.0%} 미만")
        if gap_ms > criteria.max_gap_ms:
            details.append(f"최대 관측 공백 {gap_ms}ms, 임시 기준 {criteria.max_gap_ms}ms 초과")
        if failures:
            details.append("관측 제외: " + ", ".join(f"{reason} {count}프레임" for reason, count in sorted(failures.items())))
        evidence = (Evidence(gap_start, gap_end) if gap_ms > criteria.max_gap_ms
                    else Evidence(rep.start_ms, rep.end_ms))
        return AssessmentResult(rep.rep_index, item, "withheld", None,
                                f"{side_name} 관절로 판단을 보류합니다. " + "; ".join(details) + ".", evidence)
    representative = (min if item == "depth" else max)(valid, key=lambda pair: pair[1])
    representative_ms, value = representative
    limit = criteria.depth_max if item == "depth" else criteria.trunk_max_deg
    status = "good" if value <= limit else "improve"
    name = "hip_knee_y_difference" if item == "depth" else "trunk_angle_from_vertical"
    unit = "ratio" if item == "depth" else "deg"
    if item == "depth":
        description = f"무릎−엉덩이 높이 차이의 최솟값은 화면 높이 대비 {value:.6f}입니다"
    else:
        description = f"화면 수직선 기준 상체 기울기의 최댓값은 {value:.2f}도입니다"
    comparison = "이하" if value <= limit else "초과"
    reason = f"{side_name} 관절의 {description}. 시험용 임시 기준 {limit:g}{'도' if item == 'trunk_lean' else '(비율)'} {comparison}입니다."
    # 임시 근거 구간: 대표 프레임 앞뒤로 max_gap_ms만큼 보여 주되 반복 밖으로 나가지 않는다.
    evidence = Evidence(max(rep.start_ms, representative_ms - criteria.max_gap_ms),
                        min(rep.end_ms, representative_ms + criteria.max_gap_ms))
    return AssessmentResult(rep.rep_index, item, status, Measurement(name, value, unit), reason, evidence)


def assess_repetitions(
    landmarks: Iterable[PoseLandmark],
    repetitions: Iterable[Repetition],
    *,
    width: float,
    height: float,
    side: Literal["left", "right"],
    criteria: TemporaryCriteria = TemporaryCriteria(),
) -> list[AssessmentResult]:
    """완전한 반복마다 depth·trunk_lean 결과를 반환한다. 나머지 두 항목은 구현 전이다.

    영상 크기·신체 방향은 호출자가 명시한다. 구간은 임시로 시작 포함·끝 제외다.
    bottom_ms를 두 항목의 극값 시각과 같다고 가정하지 않는다. 자동 대체·보간은 없다.
    구조가 모순된 입력은 ValueError, 관측 부족은 항목별 withheld로 구분한다.
    """
    _validate_settings(width, height, side, criteria)
    reps = list(repetitions)
    _validate_repetitions(reps)
    frames = _frames(landmarks)
    results = []
    for rep in reps:
        if not rep.complete:
            continue
        selected = [(time_ms, points) for time_ms, points in frames if rep.start_ms <= time_ms < rep.end_ms]
        for item in ("depth", "trunk_lean"):
            results.append(_assess_item(selected, rep, item, side, width, height, criteria))
    return results
