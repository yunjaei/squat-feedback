"""반복별 자세 평가. 영상·파일·반복 인식 코드는 호출하지 않는다."""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from numbers import Real
from statistics import median
from typing import Literal

from src.domain.assessment.measurements import depth_difference, hip_shoulder_rise_difference, trunk_angle
from src.domain.models.assessment import AssessmentResult, Evidence, Measurement
from src.domain.models.pose import PoseLandmark
from src.domain.models.repetition import Repetition


@dataclass(frozen=True)
class TemporaryCriteria:
    """개인 시험 설정이며 Q06 최종 기준이 아니다."""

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
    # 임시값: 최저점 몸통 길이의 10%를 기능 확인용 경계로 선택했다.
    # 검증으로 구한 자세 기준이 아니다. 관절 튐과 실제 상대 움직임을 구분하지 못한다.
    hip_shoulder_rise_max: float = 0.10
    # 임시값: 반복 전 발 길이의 23%. L09 조정 자료의 정상·들림 범위 사이에서 골랐다.
    # L08은 두 범위가 겹친다. 다른 영상에서의 정확도를 보장하는 기준이 아니다.
    heel_lift_max: float = 0.23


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
    if not _finite(criteria.hip_shoulder_rise_max) or criteria.hip_shoulder_rise_max < 0:
        raise ValueError("상승 차이의 임시 문턱값은 유한한 0 이상의 수여야 합니다.")
    if not _finite(criteria.heel_lift_max) or criteria.heel_lift_max < 0:
        raise ValueError("뒤꿈치 들림의 임시 문턱값은 유한한 0 이상의 수여야 합니다.")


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
    valid, failures = [], set()
    for time_ms, points in selected:
        value, reason = _observe(points, item, side, width, height, criteria)
        if value is None:
            failures.add(reason)
        else:
            valid.append((time_ms, value))
    ratio = len(valid) / len(selected) if selected else 0.0
    times = [rep.start_ms, *(time_ms for time_ms, _ in valid), rep.end_ms]
    gaps = [(b - a, a, b) for a, b in zip(times, times[1:])]
    gap_ms, gap_start, gap_end = max(gaps, key=lambda gap: gap[0])
    side_name = "왼쪽" if side == "left" else "오른쪽"
    if not valid or ratio < criteria.min_valid_ratio or gap_ms > criteria.max_gap_ms:
        joints = "엉덩이와 무릎을" if item == "depth" else "어깨와 엉덩이를"
        if not selected:
            reason = "이 동작의 움직임을 확인할 정보가 없어 판단하지 못했습니다."
        elif "사람 미검출" in failures:
            reason = "몸의 움직임이 잘 보이지 않아 판단을 보류했습니다."
        elif failures:
            reason = f"{side_name} {joints} 충분히 확인하기 어려워 판단을 보류했습니다."
        else:
            body = "다리" if item == "depth" else "상체"
            reason = f"{side_name} {body}의 움직임을 이어서 확인하기 어려워 판단을 보류했습니다."
        evidence = (Evidence(gap_start, gap_end) if gap_ms > criteria.max_gap_ms
                    else Evidence(rep.start_ms, rep.end_ms))
        return AssessmentResult(rep.rep_index, item, "withheld", None, reason, evidence)
    representative = (min if item == "depth" else max)(valid, key=lambda pair: pair[1])
    representative_ms, value = representative
    limit = criteria.depth_max if item == "depth" else criteria.trunk_max_deg
    status = "good" if value <= limit else "improve"
    name = "hip_knee_y_difference" if item == "depth" else "trunk_angle_from_vertical"
    unit = "ratio" if item == "depth" else "deg"
    if item == "depth":
        reason = "엉덩이가 충분히 내려갔습니다." if status == "good" else "엉덩이를 조금 더 내려 보세요."
    else:
        reason = "상체 기울기가 적절했습니다." if status == "good" else "상체 기울기를 조금 줄여 보세요."
    # 임시 근거 구간: 대표 프레임 앞뒤로 max_gap_ms만큼 보여 주되 반복 밖으로 나가지 않는다.
    evidence = Evidence(max(rep.start_ms, representative_ms - criteria.max_gap_ms),
                        min(rep.end_ms, representative_ms + criteria.max_gap_ms))
    return AssessmentResult(rep.rep_index, item, status, Measurement(name, value, unit), reason, evidence)


def _heel_samples(selected, side, width, height, criteria):
    """발끝은 기준 발 길이에 쓰고, 현재 발끝 높이로 뒤꿈치 상승을 상쇄하지 않는다."""
    heel, toe = (29, 31) if side == "left" else (30, 32)
    valid = []
    for time_ms, points in selected:
        foot = (points.get(heel), points.get(toe))
        if not all(point is not None and point.visibility is not None
                   and all(_finite(v) and 0 <= v <= 1 for v in (point.x, point.y, point.visibility))
                   and point.visibility >= criteria.min_visibility for point in foot):
            continue
        back, front = foot
        dy = (front.y - back.y) * height
        length = math.hypot((front.x - back.x) * width, dy)
        if length > 0 and math.isfinite(length):
            valid.append((time_ms, back.y * height, length))
    return valid


def _assess_heel_lift(frames, rep, side, width, height, criteria):
    # 임시값: 자동 구간 시작이 실제 내려감보다 늦는 L09 관찰을 반영한다.
    # 시작 1,000 ~ 500ms 전의 500ms를 기준으로 쓴다. 서 있는지는 별도로 판정하지 않는다.
    # 기준이 없으면 이미 들린 반복 시작 자세로 대체하지 않고 보류한다.
    baseline_start, baseline_end = rep.start_ms - 1000, rep.start_ms - 500
    baseline_frames = [(t, points) for t, points in frames if baseline_start <= t < baseline_end]
    baseline = _heel_samples(baseline_frames, side, width, height, criteria)
    baseline_times = [max(0, baseline_start), *(t for t, _, _ in baseline), max(0, baseline_end)]
    baseline_gap = max(b - a for a, b in zip(baseline_times, baseline_times[1:]))
    baseline_ratio = len(baseline) / len(baseline_frames) if baseline_frames else 0.0
    if (baseline_start < 0 or len(baseline) < 3 or baseline_ratio < criteria.min_valid_ratio
            or baseline_gap > criteria.max_gap_ms):
        return AssessmentResult(
            rep.rep_index, "heel_lift", "withheld", None,
            "동작 전의 뒤꿈치와 발끝을 충분히 확인할 수 없어 판단을 보류했습니다.",
            Evidence(max(0, baseline_start), rep.end_ms),
        )

    selected = [(t, points) for t, points in frames if rep.start_ms <= t < rep.end_ms]
    valid = _heel_samples(selected, side, width, height, criteria)
    times = [rep.start_ms, *(time_ms for time_ms, _, _ in valid), rep.end_ms]
    gap, gap_start, gap_end = max((b - a, a, b) for a, b in zip(times, times[1:]))
    ratio = len(valid) / len(selected) if selected else 0.0
    if not valid or ratio < criteria.min_valid_ratio or gap > criteria.max_gap_ms:
        evidence = (Evidence(gap_start, gap_end) if gap > criteria.max_gap_ms
                    else Evidence(rep.start_ms, rep.end_ms))
        reason = "뒤꿈치와 발끝의 움직임을 충분히 확인할 수 없어 판단을 보류했습니다."
        return AssessmentResult(rep.rep_index, "heel_lift", "withheld", None, reason, evidence)

    baseline_height = median(y for _, y, _ in baseline)
    baseline_length = median(length for _, _, length in baseline)
    peak_ms, peak_height, _ = min(valid, key=lambda sample: sample[1])
    value = max(0.0, (baseline_height - peak_height) / baseline_length)
    status = "good" if value <= criteria.heel_lift_max else "improve"
    reason = ("동작 전에 비해 뒤꿈치가 올라가는 움직임이 적었습니다." if status == "good"
              else "뒤꿈치가 바닥에서 뜨지 않도록 해 보세요.")
    # 개선 근거에서는 측정 기준인 시작 자세부터 최대 상승 장면까지 비교할 수 있게 한다.
    evidence_start = baseline_start if status == "improve" else max(rep.start_ms, peak_ms - criteria.max_gap_ms)
    evidence = Evidence(evidence_start,
                        min(rep.end_ms, peak_ms + criteria.max_gap_ms))
    return AssessmentResult(rep.rep_index, "heel_lift", status,
                            Measurement("heel_vertical_rise", value, "ratio"), reason, evidence)


def assess_repetitions(
    landmarks: Iterable[PoseLandmark],
    repetitions: Iterable[Repetition],
    *,
    width: float,
    height: float,
    side: Literal["left", "right"],
    criteria: TemporaryCriteria = TemporaryCriteria(),
) -> list[AssessmentResult]:
    """완전한 반복마다 depth·trunk_lean·hip_shoulder_rise·heel_lift 결과를 반환한다.

    기존 호출로 네 항목을 모두 평가한다.
    영상 크기·신체 방향은 호출자가 명시한다. 구간은 임시로 시작 포함·끝 제외다.
    깊이·상체 기울기 두 항목은 bottom_ms를 각각의 극값 시각과 같다고 가정하지 않는다.
    상승 관계는 bottom_ms를 기준으로 사용한다. 자동 대체·보간은 없다.
    뒤꿈치 들림은 반복 전 1,000 ~ 500ms의 기준 관측도 필요하므로 전체 영상 좌표를 받는다.
    고정 카메라에서 뒤꿈치의 수직 상승을 재며, 기준 관측이 없으면 보류한다.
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
        diagnostic = _measure_rise(frames, rep, width, height, side, criteria)
        if diagnostic.value is None:
            results.append(AssessmentResult(rep.rep_index, "hip_shoulder_rise", "withheld", None,
                                            diagnostic.reason, diagnostic.evidence))
        else:
            status = "good" if diagnostic.value <= criteria.hip_shoulder_rise_max else "improve"
            reason = ("엉덩이가 먼저 올라가는 움직임이 적었습니다." if status == "good"
                      else "어깨와 엉덩이를 함께 올려 보세요.")
            results.append(AssessmentResult(
                rep.rep_index, "hip_shoulder_rise", status,
                Measurement("hip_shoulder_rise_difference", diagnostic.value, "ratio"),
                reason, diagnostic.evidence,
            ))
        results.append(_assess_heel_lift(frames, rep, side, width, height, criteria))
    return results


@dataclass(frozen=True)
class RiseDiagnostic:
    """평가 내부의 측정 단계 진단. 약속서의 AssessmentResult가 아니다.

    value=None이면 관측 부족이며 reason을 남긴다. 측정 가능해도 자세 판정은 하지 않는다.
    """

    value: float | None
    peak_ms: int | None
    evidence: Evidence
    reason: str | None
    recorded_frames: int
    valid_frames: int
    max_gap_ms: int


def measure_hip_shoulder_rise(
    landmarks: Iterable[PoseLandmark],
    repetition: Repetition,
    *,
    width: float,
    height: float,
    side: Literal["left", "right"],
    criteria: TemporaryCriteria = TemporaryCriteria(),
) -> RiseDiagnostic | None:
    """상승 구간의 최대 양의 상승 차이와 시점을 측정한다. good/improve는 정하지 않는다.

    미완료 반복은 제외한다. 최저점은 입력 시각과 정확히 같은 장면만 쓰며 대체·보간하지 않는다.
    구간은 임시로 최저점 포함·종료 제외다. 최댓값이 같으면 가장 이른 시점을 남긴다.
    상대 상승량은 상체의 투영 변화에도 영향을 받으며, 최댓값은 순간 관절 튐에 민감하다.
    """
    _validate_settings(width, height, side, criteria)
    _validate_repetitions([repetition])
    if not repetition.complete:
        return None
    frames = _frames(landmarks)
    return _measure_rise(frames, repetition, width, height, side, criteria)


def _measure_rise(frames, repetition, width, height, side, criteria):
    """검증된 프레임·완전 반복으로 상승 관계를 측정한다."""
    bottom, end = repetition.bottom_ms, repetition.end_ms
    if bottom is None or bottom == end:
        return RiseDiagnostic(None, None, Evidence(repetition.start_ms, end),
                              "올라오기 시작한 시점을 확인할 수 없어 판단을 보류했습니다.", 0, 0,
                              end - repetition.start_ms)
    selected = [(t, points) for t, points in frames if bottom <= t < end]
    shoulder, hip = (11, 23) if side == "left" else (12, 24)

    def visible(points):
        if None in points:
            return False
        for number in (shoulder, hip):
            point = points.get(number)
            if point is None:
                return False
            values = (point.x, point.y, point.visibility)
            if (not all(_finite(v) and 0 <= v <= 1 for v in values)
                    or point.visibility < criteria.min_visibility):
                return False
        return True

    baseline = next((points for t, points in selected if t == bottom), None)
    if baseline is None or not visible(baseline):
        return RiseDiagnostic(None, None, Evidence(bottom, end),
                              "가장 낮은 자세의 어깨와 엉덩이가 잘 보이지 않아 판단을 보류했습니다.",
                              len(selected), 0, end - bottom)
    bs, bh = baseline[shoulder], baseline[hip]
    valid = []
    for t, points in selected:
        if not visible(points):
            continue
        value = hip_shoulder_rise_difference(bs.x, bs.y, bh.x, bh.y,
                                             points[shoulder].y, points[hip].y,
                                             width=width, height=height)
        if value is not None:
            valid.append((t, value))
    times = [bottom, *(t for t, _ in valid), end]
    gap, gap_start, gap_end = max((b - a, a, b) for a, b in zip(times, times[1:]))
    ratio = len(valid) / len(selected) if selected else 0.0
    if (len(valid) < 2 or ratio < criteria.min_valid_ratio or gap > criteria.max_gap_ms):
        evidence = Evidence(gap_start, gap_end) if gap > criteria.max_gap_ms else Evidence(bottom, end)
        return RiseDiagnostic(None, None, evidence,
                              "올라오는 동안 어깨와 엉덩이를 충분히 확인하기 어려워 판단을 보류했습니다.",
                              len(selected), len(valid), gap)
    peak_ms, value = max(valid, key=lambda pair: pair[1])
    # 최저점의 값이 0이므로 대표값은 항상 0 이상이다. 음수 차이는 이상으로 세지 않는다.
    # 임시값: 근거 구간은 최대 차이 시점 앞뒤 max_gap_ms로 두고 상승 구간 안으로 제한한다.
    evidence = Evidence(max(bottom, peak_ms - criteria.max_gap_ms),
                        min(end, peak_ms + criteria.max_gap_ms))
    return RiseDiagnostic(value, peak_ms, evidence, None, len(selected), len(valid), gap)
