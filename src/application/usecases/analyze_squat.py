"""분석하기 UseCase: 저장 영상 → 자세 인식 → 반복 구분 → 평가 → 결과(아키텍처 4절 촬영 종료 후)."""

from typing import Literal

from src.application.policies.retake_policy import RETAKE_MESSAGE, RetakePolicy
from src.application.ports.analysis import SavedVideoPoseReader
from src.application.usecases.analysis_report import AnalysisReport
from src.application.usecases.progress import Progress
from src.domain.assessment.evaluate import TemporaryCriteria, assess_repetitions
from src.domain.models.assessment import AssessmentResult
from src.domain.models.repetition import Repetition
from src.domain.repetition.count_reps import count_reps


class AnalyzeSquat:
    """촬영하기가 마감한 영상 위치를 받아 run()을 한 번 부른다.

    화면은 run()을 QThread에서 부르고 돌려받은 진행 상태만 표시한다(D39).
    분석을 마치면 state가 "done"이 되고 repetitions·results에 최종 반복과 평가가 남는다.
    결과 화면에 넘길 묶음은 run() 뒤에 report()로 받는다(약속서 8절).
    결과 파일 저장은 실행 구성(bootstrap)이 한다. Repository는 두지 않는다(D43).
    """

    def __init__(
        self,
        reader: SavedVideoPoseReader,
        side: Literal["left", "right"] = "left",  # 카메라와 가까운 쪽. 카메라는 사용자 왼쪽(D38)
        criteria: TemporaryCriteria = TemporaryCriteria(),
        retake_policy: RetakePolicy = RetakePolicy(),
    ) -> None:
        if side not in ("left", "right"):
            raise ValueError("side는 left 또는 right여야 합니다")
        self._reader = reader
        self._side = side
        self._criteria = criteria
        self._retake_policy = retake_policy
        self.repetitions: list[Repetition] = []
        self.results: list[AssessmentResult] = []
        self._video_path: str | None = None
        self._progress: Progress | None = None

    def run(self, video_path: str) -> Progress:
        self._progress = self._analyze(video_path)
        self._video_path = video_path if self._progress.state == "done" else None
        return self._progress

    def report(self) -> AnalysisReport:
        """마지막 run()의 결과 묶음. run() 전에 부르면 ValueError."""
        if self._progress is None:
            raise ValueError("run()을 먼저 불러야 합니다")
        return AnalysisReport(self._progress, self._video_path, tuple(self.repetitions), tuple(self.results))

    def _analyze(self, video_path: str) -> Progress:
        self.repetitions, self.results = [], []
        try:
            poses = self._reader.read(video_path)
            # 촬영 중 집계가 아니라 저장 영상 전체로 반복을 다시 정한다(D25)
            self.repetitions = count_reps(poses.landmarks, source="final", side=self._side)
            self.results = assess_repetitions(
                poses.landmarks, self.repetitions,
                width=poses.width, height=poses.height, side=self._side, criteria=self._criteria,
            )
        except (OSError, ValueError) as error:
            # 영상을 못 읽거나 인식 결과가 모순되면 화면이 분석 중에 멈추지 않게 오류로 돌려준다
            self.repetitions, self.results = [], []
            return Progress("error", 0, 0, f"저장 영상을 분석하지 못했습니다. ({error})")

        needs_retake = self._retake_policy.needs_retake(poses.landmarks, self.results, self._side)
        rep_count = sum(rep.complete for rep in self.repetitions)  # 완료에서는 확정한 완전한 반복 수(약속서 4절)
        video_ms = max((point.time_ms for point in poses.landmarks), default=0)
        return Progress("done", rep_count, video_ms, RETAKE_MESSAGE if needs_retake else None)
