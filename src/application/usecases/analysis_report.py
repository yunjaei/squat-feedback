"""분석하기가 결과 화면에 넘기는 결과 묶음(약속서 8절)."""

from dataclasses import asdict, dataclass

from src.application.usecases.progress import Progress
from src.domain.models.assessment import AssessmentResult
from src.domain.models.repetition import Repetition


@dataclass(frozen=True)
class AnalysisReport:
    progress: Progress  # done(완료) 또는 error(오류). 재촬영 안내는 progress.message(약속서 4절)
    video_path: str | None  # 근거 구간을 재생할 녹화 영상. 오류면 None
    repetitions: tuple[Repetition, ...]  # 저장 영상으로 확정한 반복(source "final", 약속서 2절)
    assessments: tuple[AssessmentResult, ...]  # 완전한 반복의 평가 결과(약속서 3절)

    def to_dict(self) -> dict:
        """약속서 2·3·4절 형식의 dict. 화면은 이 값만 받아 그린다."""
        return {
            "progress": self.progress.to_dict(),
            "video_path": self.video_path,
            "repetitions": [asdict(rep) for rep in self.repetitions],
            "assessments": [asdict(result) for result in self.assessments],
        }
