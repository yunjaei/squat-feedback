"""재촬영 안내 정책: 영상 전체의 정보가 부족한지 판단한다(D11)."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from src.domain.models.assessment import AssessmentResult
from src.domain.models.pose import PoseLandmark

RETAKE_MESSAGE = (
    "자세를 충분히 확인하지 못했습니다. 전신과 관절이 잘 보이도록 "
    "카메라 위치와 장애물을 확인한 뒤 다시 촬영해 주세요."
)

# 가까운 쪽 어깨·엉덩이·무릎·발목·발끝(D38). 장필규 7주차 시안의 핵심 관절과 같다
_CORE_JOINTS = {"left": (11, 23, 25, 27, 31), "right": (12, 24, 26, 28, 32)}
_CORE_ITEMS = {"depth", "trunk_lean"}


@dataclass(frozen=True)
class RetakePolicy:
    """장필규 8주차 실행 스크립트의 임시 기준을 옮겼다. 최종 기준은 검증하며 정한다."""

    min_visibility: float = 0.45  # 임시값: 7주차 시안의 관절이 보인다고 볼 기준
    min_usable_ratio: float = 0.60  # 임시값: 핵심 관절이 모두 보인 장면의 최소 비율
    max_core_withheld_ratio: float = 0.50  # 임시값: 핵심 항목 보류가 이 비율 이상이면 안내

    def needs_retake(
        self,
        landmarks: Iterable[PoseLandmark],
        results: list[AssessmentResult],
        side: Literal["left", "right"],
    ) -> bool:
        """핵심 관절이 보인 장면이 적거나, 평가 결과가 없거나, 핵심 항목 보류가 많으면 참."""
        if self._usable_ratio(landmarks, side) < self.min_usable_ratio:
            return True
        core = [result for result in results if result.item in _CORE_ITEMS]
        if not core:  # 완전한 반복이 없으면 평가 결과도 없다
            return True
        withheld = sum(result.status == "withheld" for result in core)
        return withheld / len(core) >= self.max_core_withheld_ratio

    def _usable_ratio(self, landmarks: Iterable[PoseLandmark], side: Literal["left", "right"]) -> float:
        """처리한 장면 중 가까운 쪽 핵심 관절이 모두 보인 장면의 비율. 미검출 장면도 분모에 든다."""
        visible: dict[int, set[int]] = {}
        for point in landmarks:
            seen = visible.setdefault(point.frame, set())
            if point.landmark is not None and (point.visibility or 0.0) >= self.min_visibility:
                seen.add(point.landmark)
        if not visible:
            return 0.0
        core = set(_CORE_JOINTS[side])
        return sum(core <= seen for seen in visible.values()) / len(visible)
