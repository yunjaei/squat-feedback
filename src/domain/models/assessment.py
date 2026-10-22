"""데이터 약속서 3절의 평가 결과. 판정 규칙과 입력 자료형은 포함하지 않는다."""

from dataclasses import dataclass
from typing import Literal


AssessmentItem = Literal["depth", "hip_shoulder_rise", "trunk_lean", "heel_lift"]
AssessmentStatus = Literal["good", "improve", "withheld"]


@dataclass(frozen=True)
class Measurement:
    """측정 이름·값·단위. name과 unit은 Q12에서 합의하며 여기에 고정하지 않는다."""

    name: str
    value: float
    unit: str


@dataclass(frozen=True)
class Evidence:
    """녹화 시작 기준 정수 ms의 근거 구간. None인 시각은 넣지 않는다."""

    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class AssessmentResult:
    """완전한 반복의 항목별 결과. 보류면 measurement=None과 이유를 넣는다.

    값만 담는 자료형이다. 입력 유효성 검사와 판단은 평가 코드 책임이다.
    PoseLandmark와 Repetition은 평가 함수가 입력으로 받고 결과에 중복 저장하지 않는다.
    """

    rep_index: int
    item: AssessmentItem
    status: AssessmentStatus
    measurement: Measurement | None
    reason: str | None
    evidence: Evidence
