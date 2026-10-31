"""분석하기 UseCase를 MediaPipe 없이 가짜 저장 영상 인식으로 돌려 보는 실행 스크립트.

저장소 맨 위 폴더에서: python experiments/09/윤재이/run_analyze_squat.py
6주차 좌표 파일을 저장 영상 인식 결과처럼 넘기고, 경우별 진행 상태와 평가 결과를 출력한다.
"""

import csv
import json
import sys
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from src.application.ports.analysis import SavedVideoPoses
from src.application.usecases.analyze_squat import AnalyzeSquat
from src.domain.models.pose import PoseLandmark

OUTPUTS = ROOT / "experiments" / "06" / "노지연" / "outputs"
WIDTH, HEIGHT = 1280, 720  # 6주차 시험 영상(720p 사본)의 크기
NEAR_SIDE = {11, 23, 25, 27, 29, 31}  # 왼쪽 어깨·엉덩이·무릎·발목·뒤꿈치·발끝


def read_landmarks(path: Path) -> list[PoseLandmark]:
    """CSV를 관절 행 목록으로 읽는다. 빈 칸은 None(약속서 1절)."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [
            PoseLandmark(
                frame=int(row["frame"]), time_ms=int(row["time_ms"]),
                landmark=int(row["landmark"]) if row["landmark"] else None,
                **{name: float(row[name]) if row[name] else None
                   for name in ("x", "y", "z", "visibility")},
            )
            for row in csv.DictReader(handle)
        ]


class FakeReader:
    """영상 경로 대신 6주차 좌표 파일 이름을 받는다. 없는 이름이면 OSError(규약과 같음).

    hide_every를 주면 그 간격의 장면마다 가까운 쪽 관절의 visibility를 0으로 바꿔 가려진 영상을 흉내 낸다.
    """

    def __init__(self, hide_every: int | None = None, size: tuple[int, int] = (WIDTH, HEIGHT)):
        self._hide_every = hide_every
        self._size = size

    def read(self, video_path):
        path = OUTPUTS / f"{video_path}_pose.csv"
        if not path.is_file():
            raise FileNotFoundError(f"가짜 인식: 영상을 열 수 없음 ({video_path})")
        landmarks = read_landmarks(path)
        if self._hide_every:
            landmarks = [
                replace(point, visibility=0.0)
                if point.frame % self._hide_every and point.landmark in NEAR_SIDE else point
                for point in landmarks
            ]
        return SavedVideoPoses(*self._size, landmarks)


def run(title, video_path, reader=None):
    usecase = AnalyzeSquat(reader or FakeReader())
    progress = usecase.run(video_path)
    counts = {item: dict(Counter(r.status for r in usecase.results if r.item == item))
              for item in ("depth", "trunk_lean", "hip_shoulder_rise")}
    print(f"[{title}] {progress.to_dict()}")
    print(f"    반복 {len(usecase.repetitions)}개(완전 {progress.rep_count}), 평가 {len(usecase.results)}개 {counts}")
    return usecase


def main():
    for name in ("01_normal", "02_shallow", "03_occluded"):
        usecase = run(name, name)
        # 같은 좌표·같은 기본 기준으로 오윤식 9주차가 낸 결과와 한 글자도 다르지 않은지 확인한다
        expected = json.loads((ROOT / "experiments/09/오윤식/outputs" / f"{name}_assessment.json")
                              .read_text(encoding="utf-8"))
        print(f"    오윤식 9주차 결과와 같음: {[asdict(r) for r in usecase.results] == expected}")

    print()
    # 장면 4개 중 3개에서 가까운 쪽 관절이 안 보이게 하면 보이는 장면이 25%라 재촬영 안내가 나와야 한다
    run("가까운 쪽 관절을 장면 4개 중 3개에서 가림", "01_normal", FakeReader(hide_every=4))
    run("영상을 열 수 없음", "없는_영상")
    # 인식 결과가 모순되면(평가가 ValueError) 멈추지 않고 오류 상태로 끝나야 한다
    run("영상 크기를 0으로 받음", "01_normal", FakeReader(size=(0, 0)))


if __name__ == "__main__":
    main()
