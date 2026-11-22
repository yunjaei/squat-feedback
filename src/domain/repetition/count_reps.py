"""카메라와 가까운 쪽 엉덩이 높이로 반복을 계산한다."""

from bisect import bisect_left, bisect_right
from statistics import median
from typing import Literal

from src.domain.models.pose import PoseLandmark
from src.domain.models.repetition import Repetition

# 임시값: 서 있을 때 엉덩이~발목의 세로 길이 대비 내려간 비율(Q07).
ENTER_DROP = 0.17
EXIT_DROP = 0.08
REFERENCE_FRAMES = 8
CONFIRM_FRAMES = 3

# 임시값: 일반 내려감 문턱 바로 아래까지 앉은 동작도 한 번 더 확인한다(Q07).
FALLBACK_ENTER_DROP = 0.15

# 임시값: 내려감 문턱에 닿기 전 이미 크게 숙인 느린 준비 동작을 거른다(Q07).
PREP_LOOKBACK_MS = (500, 333)
PREP_LEAN_RATIO = 0.28
PREP_MIN_DURATION_MS = 1_000
# 임시값: 11주차 ② 실제 첫 반복 1.012와 L09 준비 동작 최소 1.0474 사이의 경계(Q07).
PREP_MAX_RATIO = 1.03

# 임시값: 처음 8장면에 유효한 서 있는 관절이 없을 때 쓸 세로 촬영용 문턱(Q07).
# 6주차 가로 영상의 0.60 대신, 세로 영상에서 확인한 0.43~0.55 범위의 가운데를 쓴다.
ENTER_Y = 0.49
EXIT_Y = 0.47


def _lean(rows: dict[int | None, PoseLandmark], hip_index: int) -> float | None:
    shoulder, hip = rows.get(hip_index - 12), rows.get(hip_index)
    if None in rows or shoulder is None or hip is None or shoulder.x is None or hip.x is None:
        return None
    return shoulder.x - hip.x


def _thresholds(
    first_frames: list[dict[int | None, PoseLandmark]], hip_index: int,
) -> tuple[float, float, float | None, float]:
    hip_heights = []
    leg_heights = []
    standing_leans = []
    for rows in first_frames:
        hip, knee, ankle = (rows.get(hip_index + offset) for offset in (0, 2, 4))
        if None in rows or hip is None or knee is None or ankle is None:
            continue
        if (hip.y is None or knee.y is None or ankle.y is None
                or not hip.y < knee.y < ankle.y):
            continue
        hip_heights.append(hip.y)
        leg_heights.append(ankle.y - hip.y)
        lean = _lean(rows, hip_index)
        if lean is not None:
            standing_leans.append(lean)

    if len(hip_heights) < CONFIRM_FRAMES:
        return ENTER_Y, EXIT_Y, None, 0.0
    standing_hip = median(hip_heights)
    standing_leg = median(leg_heights)
    standing_lean = median(standing_leans) if len(standing_leans) >= CONFIRM_FRAMES else None
    return (standing_hip + ENTER_DROP * standing_leg, standing_hip + EXIT_DROP * standing_leg,
            standing_lean, PREP_LEAN_RATIO * standing_leg)


def _fallback_enter_y(first_frames: list[dict[int | None, PoseLandmark]], hip_index: int) -> float:
    """일반 문턱을 넘지 못한 얕은 반복의 보조 내려감 문턱을 구한다."""
    hip_heights = []
    leg_heights = []
    for rows in first_frames:
        hip, knee, ankle = (rows.get(hip_index + offset) for offset in (0, 2, 4))
        if (None in rows or hip is None or knee is None or ankle is None
                or hip.y is None or knee.y is None or ankle.y is None
                or not hip.y < knee.y < ankle.y):
            continue
        hip_heights.append(hip.y)
        leg_heights.append(ankle.y - hip.y)
    if len(hip_heights) < CONFIRM_FRAMES:
        return ENTER_Y
    return median(hip_heights) + FALLBACK_ENTER_DROP * median(leg_heights)


def _preparation_ratio(frames, ordered, times, start_ms, hip_index, standing_lean, limit):
    if standing_lean is None:
        return None
    earlier, later = PREP_LOOKBACK_MS
    first = bisect_left(times, start_ms - earlier)
    last = bisect_right(times, start_ms - later)
    deviations = [abs(lean - standing_lean) for candidate in ordered[first:last]
                  if (lean := _lean(frames[candidate], hip_index)) is not None]
    return median(deviations) / limit if len(deviations) >= CONFIRM_FRAMES else None


def count_reps(
    landmarks: list[PoseLandmark],
    source: Literal["live", "final"] = "final",
    side: Literal["left", "right"] = "left",  # D38: 기본 촬영은 왼쪽 측면이다.
    *,
    standing_reference: list[PoseLandmark] | None = None,
) -> list[Repetition]:
    """관절 행 목록을 받아 반복 목록을 반환한다. 파일·화면을 사용하지 않는다.

    시작은 내려감 문턱을 연속 통과한 첫 장면, 끝은 올라옴 확정 장면이다.
    서 있는 상태에서 시작한 영상의 처음 관측으로 두 문턱을 정한다.
    최저점은 그 구간의 가까운 쪽 엉덩이 y가 최대인 첫 장면이다.
    미검출·가까운 쪽 엉덩이 누락은 연속 확인을 끊는다. 건너뛴 장면은
    입력에 없으므로 연속 처리 장면 사이에 가상의 미검출을 넣지 않는다.
    입력이 끝났을 때 내려간 상태라면 end_ms=None인 미완료 반복을 남긴다.
    """
    if source not in ("live", "final"):
        raise ValueError("source는 live 또는 final이어야 합니다")
    if side not in ("left", "right"):
        raise ValueError("side는 left 또는 right여야 합니다")
    frames: dict[int, dict[int | None, PoseLandmark]] = {}
    for row in landmarks:
        rows = frames.setdefault(row.frame, {})
        if row.landmark in rows:
            raise ValueError("같은 장면에 관절 행이 중복되었습니다")
        if rows and next(iter(rows.values())).time_ms != row.time_ms:
            raise ValueError("같은 장면의 time_ms가 서로 다릅니다")
        rows[row.landmark] = row

    results: list[Repetition] = []
    down_count = up_count = 0
    fallback_count = 0
    start_ms = bottom_ms = None
    fallback_start_ms = primary_start_ms = None
    max_y = float("-inf")
    in_down_phase = False
    previous_ms = -1

    ordered = sorted(frames)
    hip_index = 23 if side == "left" else 24
    enter_y, exit_y, standing_lean, prep_lean_limit = _thresholds(
        [frames[frame] for frame in ordered[:REFERENCE_FRAMES]], hip_index,
    )
    fallback_enter_y = _fallback_enter_y(
        [frames[frame] for frame in ordered[:REFERENCE_FRAMES]], hip_index,
    )
    if standing_reference is not None:
        reference_frames = {}
        for point in standing_reference:
            reference_frames.setdefault(point.frame, {})[point.landmark] = point
        _, _, standing_lean, prep_lean_limit = _thresholds(
            list(reference_frames.values())[:REFERENCE_FRAMES], hip_index,
        )
    times = [next(iter(frames[frame].values())).time_ms for frame in ordered]
    for frame, time_ms in zip(ordered, times):
        rows = frames[frame]
        if time_ms < previous_ms:
            raise ValueError("장면 순서에 따라 time_ms가 감소했습니다")
        previous_ms = time_ms
        # 가까운 쪽이 없더라도 먼 쪽 관절로 대체하거나 평균 내지 않는다.
        hip = rows.get(hip_index)
        if None in rows or hip is None or hip.y is None:
            down_count = up_count = fallback_count = 0
            if not in_down_phase:
                start_ms = bottom_ms = fallback_start_ms = primary_start_ms = None
                max_y = float("-inf")
            continue
        hip_y = hip.y
        if not in_down_phase:
            if hip_y < fallback_enter_y:
                down_count = fallback_count = 0
                start_ms = bottom_ms = fallback_start_ms = primary_start_ms = None
                max_y = float("-inf")
                continue
            if fallback_count == 0:
                fallback_start_ms = time_ms
            fallback_count += 1
            if hip_y > max_y:
                max_y, bottom_ms = hip_y, time_ms
            if hip_y >= enter_y:
                if down_count == 0:
                    primary_start_ms = time_ms
                down_count += 1
            else:
                down_count = 0
                primary_start_ms = None
            if fallback_count >= CONFIRM_FRAMES:
                in_down_phase = True
                start_ms = primary_start_ms or fallback_start_ms
                up_count = 0
        else:
            if hip_y > max_y:
                max_y, bottom_ms = hip_y, time_ms
            if primary_start_ms is None and hip_y >= enter_y:
                primary_start_ms = time_ms
                start_ms = primary_start_ms
            up_count = up_count + 1 if hip_y <= exit_y else 0
            if up_count >= CONFIRM_FRAMES:
                ratio = _preparation_ratio(frames, ordered, times, start_ms, hip_index,
                                           standing_lean, prep_lean_limit)
                duration_ms = time_ms - start_ms
                if (ratio is None or ratio <= PREP_MAX_RATIO
                        or duration_ms < PREP_MIN_DURATION_MS):
                    results.append(Repetition(
                        len(results) + 1, start_ms, bottom_ms, time_ms, True, source,
                    ))
                in_down_phase = False
                down_count = up_count = fallback_count = 0
                start_ms = bottom_ms = fallback_start_ms = primary_start_ms = None
                max_y = float("-inf")
    if in_down_phase:
        results.append(Repetition(
            len(results) + 1, start_ms, bottom_ms, None, False, source,
        ))
    return results
