"""촬영하기 UseCase: 녹화 시작 → 반복 집계 → 종료 판단 → 파일 마감(아키텍처 2절)."""

import uuid
from typing import Literal

from src.application.policies.capture_session import CaptureSession
from src.application.policies.stop_policy import StopPolicy, StopReason
from src.application.ports.capture import Camera, PoseRecognizer, Recorder
from src.application.usecases.progress import Progress
from src.domain.models.pose import PoseLandmark
from src.domain.repetition.count_reps import count_reps

_STOP_MESSAGES: dict[StopReason, str | None] = {
    "target_reps": None,
    "manual": "직접 종료했습니다.",
    "time_limit": "60초가 지나 촬영을 마쳤습니다.",
}


class RecordSquat:
    """화면(또는 bootstrap)이 start()를 한 번 부르고, 촬영 중인 동안 step()을 반복해 부른다.

    촬영을 마치면 state가 "analyzing"이 되고 video_path에 영상 위치가 남는다.
    저장 영상 분석은 분석하기 UseCase(analyze_squat.py)가 video_path를 받아 이어받는다.
    뒤꿈치 들림 알림은 센서 판정 검증(L09) 뒤에 따로 붙인다(D15).
    """

    def __init__(
        self,
        camera: Camera,
        recorder: Recorder,
        recognizer: PoseRecognizer,
        policy: StopPolicy = StopPolicy(),
        side: Literal["left", "right"] = "left",  # 카메라와 가까운 쪽. 카메라는 사용자 왼쪽(D38)
    ) -> None:
        if side not in ("left", "right"):
            raise ValueError("side는 left 또는 right여야 합니다")  # 촬영 도중이 아니라 만들 때 알린다
        self._camera = camera
        self._recorder = recorder
        self._recognizer = recognizer
        self._policy = policy
        self._side = side
        self._session: CaptureSession | None = None
        self._pending: list[PoseLandmark] = []  # 마지막 완료 반복 뒤의 관절 행
        self.video_path: str | None = None

    def start(self) -> Progress:
        self._session = CaptureSession(session_id=uuid.uuid4().hex)
        self._pending = []
        self.video_path = None
        try:
            self._camera.open(self._session.session_id)
            self._recorder.start(self._session.session_id)
        except OSError as error:
            return self._fail(f"카메라나 녹화를 시작하지 못했습니다. ({error})")
        self._session.state = "recording"
        return self.progress()

    def request_stop(self) -> None:
        """수동 종료. 다음 step()에서 장면을 더 읽지 않고 마감한다."""
        if self._session is not None:
            self._session.stop_requested = True

    def step(self) -> Progress:
        """장면 하나를 처리하고 진행 상태를 돌려준다. 촬영 중이 아니면 상태만 돌려준다."""
        session = self._session
        if session is None or session.state != "recording":
            return self.progress()
        if not session.stop_requested:
            frame = self._camera.read()
            if frame is None:
                return self._fail("카메라 입력이 끊겼습니다. 다시 촬영해 주세요.")
            try:
                self._recorder.write(frame)
            except OSError as error:
                return self._fail(f"영상을 저장하지 못했습니다. ({error})")
            session.elapsed_ms = frame.time_ms
            landmarks = self._recognizer.recognize(frame)
            if landmarks is not None:
                self._count(landmarks)
        reason = self._policy.stop_reason(
            session.rep_count, session.last_rep_end_ms, session.elapsed_ms,
            session.stop_requested,
        )
        if reason is not None:
            self._finish(reason)
        return self.progress()

    def progress(self) -> Progress:
        session = self._session
        if session is None:
            return Progress("ready", 0, 0, None)
        return Progress(session.state, session.rep_count, session.elapsed_ms, session.message)

    def _count(self, landmarks: list[PoseLandmark]) -> None:
        self._pending.extend(landmarks)
        completed = [rep for rep in count_reps(self._pending, source="live", side=self._side) if rep.complete]
        if not completed:
            return
        last = completed[-1]
        self._session.rep_count += len(completed)
        self._session.last_rep_end_ms = last.end_ms
        # count_reps는 반복이 끝나면 처음 상태로 돌아가므로, 끝난 반복까지의 행은 다시 셀 필요가 없다
        self._pending = [row for row in self._pending if row.time_ms > last.end_ms]

    def _finish(self, reason: StopReason) -> None:
        self._camera.close()
        try:
            self.video_path = self._recorder.finish()
        except OSError as error:
            self._session.state = "error"
            self._session.message = f"영상 파일을 마감하지 못했습니다. ({error})"
            return
        self._session.state = "analyzing"
        self._session.message = _STOP_MESSAGES[reason]

    def _fail(self, message: str) -> Progress:
        """촬영 실패. 성공한 촬영처럼 보이지 않게 error로 둔다(아키텍처 5절)."""
        self._camera.close()
        if self._session.state == "recording":
            try:
                self._recorder.finish()  # 반쯤 쓴 파일을 닫기만 한다. 결과로 쓰지 않는다
            except OSError:
                pass
        self._session.state = "error"
        self._session.message = message
        return self.progress()
