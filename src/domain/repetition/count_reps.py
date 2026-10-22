"""7주차의 양쪽 엉덩이 높이 규칙을 사용하는 순수 반복 계산."""

from typing import Literal

from src.domain.models.pose import PoseLandmark
from src.domain.models.repetition import Repetition

# 임시값: 7주차 시연 기준. 최종 반복 판정 기준은 Q07에서 정한다.
ENTER_Y = 0.60
EXIT_Y = 0.58
CONFIRM_FRAMES = 3


def count_reps(
    landmarks: list[PoseLandmark],
    source: Literal["live", "final"] = "final",
) -> list[Repetition]:
    """관절 행 목록을 받아 반복 목록을 반환한다. 파일·화면을 사용하지 않는다.

    시작은 내려감 문턱을 연속 통과한 첫 장면, 끝은 올라옴 확정 장면이다.
    최저점은 그 구간의 평균 엉덩이 y가 최대인 첫 장면이다.
    미검출·한쪽 엉덩이 누락은 연속 확인을 끊는다. 건너뛴 장면은
    입력에 없으므로 연속 처리 장면 사이에 가상의 미검출을 넣지 않는다.
    입력이 끝났을 때 내려간 상태라면 end_ms=None인 미완료 반복을 남긴다.
    """
    if source not in ("live", "final"):
        raise ValueError("source는 live 또는 final이어야 합니다")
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
    start_ms = bottom_ms = None
    max_y = float("-inf")
    in_down_phase = False
    previous_ms = -1

    for frame in sorted(frames):
        rows = frames[frame]
        time_ms = next(iter(rows.values())).time_ms
        if time_ms < previous_ms:
            raise ValueError("장면 순서에 따라 time_ms가 감소했습니다")
        previous_ms = time_ms
        hips = [rows.get(23), rows.get(24)]
        if None in rows or any(hip is None or hip.y is None for hip in hips):
            down_count = up_count = 0
            if not in_down_phase:
                start_ms = bottom_ms = None
                max_y = float("-inf")
            continue
        hip_y = sum(hip.y for hip in hips) / 2
        if not in_down_phase:
            if hip_y < ENTER_Y:
                down_count = 0
                start_ms = bottom_ms = None
                max_y = float("-inf")
                continue
            if down_count == 0:
                start_ms = time_ms
            down_count += 1
            if hip_y > max_y:
                max_y, bottom_ms = hip_y, time_ms
            if down_count >= CONFIRM_FRAMES:
                in_down_phase = True
                up_count = 0
        else:
            if hip_y > max_y:
                max_y, bottom_ms = hip_y, time_ms
            up_count = up_count + 1 if hip_y <= EXIT_Y else 0
            if up_count >= CONFIRM_FRAMES:
                results.append(Repetition(
                    len(results) + 1, start_ms, bottom_ms, time_ms, True, source,
                ))
                in_down_phase = False
                down_count = up_count = 0
                start_ms = bottom_ms = None
                max_y = float("-inf")
    if in_down_phase:
        results.append(Repetition(
            len(results) + 1, start_ms, bottom_ms, None, False, source,
        ))
    return results
