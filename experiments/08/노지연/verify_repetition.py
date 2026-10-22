"""저장소 루트에서 python -m experiments.08.노지연.verify_repetition 으로 실행."""

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path

from src.domain.models.pose import PoseLandmark
from src.domain.repetition.count_reps import count_reps

ROOT = Path(__file__).resolve().parents[3]
EXPECTED = {
    "01_normal": [4504, 11512, 18819, 26493],
    "02_shallow": [2736, 7307, 11645, 16316, 21221],
    "03_occluded": [4771, 9443, 15015],
}


def read_landmarks(path: Path) -> list[PoseLandmark]:
    """CSV의 빈 관절 칸을 0이 아닌 None으로 읽는다."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [PoseLandmark(
            frame=int(row["frame"]), time_ms=int(row["time_ms"]),
            landmark=int(row["landmark"]) if row["landmark"] else None,
            **{name: float(row[name]) if row[name] else None
               for name in ("x", "y", "z", "visibility")},
        ) for row in csv.DictReader(handle)]


def make_rows(heights):
    rows = []
    for frame, y in enumerate(heights):
        if y is None:
            rows.append(PoseLandmark(frame, frame * 100, None, None, None, None, None))
        else:
            rows.extend(PoseLandmark(frame, frame * 100, hip, 0.5, y, 0.0, 1.0)
                        for hip in (23, 24))
    return rows


def verify_boundaries():
    """시작·종료·누락 경계를 작은 인공 입력으로 확인한다."""
    assert count_reps([]) == []
    assert count_reps(make_rows([0.5] * 5)) == []
    assert count_reps(make_rows([0.61, 0.62])) == []
    rep, = count_reps(make_rows([0.5, 0.61, 0.65, 0.63, 0.57, 0.56, 0.55]))
    assert (rep.start_ms, rep.bottom_ms, rep.end_ms, rep.complete) == (100, 200, 600, True)
    rep, = count_reps(make_rows([0.61, 0.65, 0.63]), source="live")
    assert (rep.bottom_ms, rep.end_ms, rep.complete, rep.source) == (100, None, False, "live")
    assert count_reps(make_rows([0.61, 0.62, None, 0.63])) == []
    # 미검출 행은 연속 확인을 끊지만, 처리하지 않은 장면은 행 자체가 없다.
    rows = make_rows([0.61, 0.62, None, 0.63])
    assert len(count_reps([row for row in rows if row.frame != 2])) == 1
    # 한쪽 엉덩이가 없으면 역시 연속 확인이 끊긴다.
    rows = make_rows([0.61, 0.62, 0.63])
    assert count_reps([row for row in rows if not (row.frame == 1 and row.landmark == 24)]) == []
    # 올라오는 중 미검출이 끼면 이후 3개 관측을 다시 확인한다.
    rep, = count_reps(make_rows([0.61] * 3 + [0.57, None, 0.57, 0.57, 0.57]))
    assert rep.end_ms == 700
    print("인공 입력 경계 확인: 통과")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path,
                        default=ROOT / "experiments/06/노지연/outputs")
    args = parser.parse_args()
    verify_boundaries()
    # 약속서 예시 CSV의 빈칸을 포함한 형식이 자료형으로 변환되는지 확인한다.
    read_landmarks(ROOT / "samples/pose_landmarks.csv")
    for name, expected in EXPECTED.items():
        reps = count_reps(read_landmarks(args.input_dir / f"{name}_pose.csv"))
        completed = [rep for rep in reps if rep.complete]
        assert [rep.end_ms for rep in completed] == expected, name
        assert all(rep.start_ms <= rep.bottom_ms <= rep.end_ms for rep in completed)
        print(f"{name}: 완료 {len(completed)}회, 미완료 {len(reps) - len(completed)}회")
        print(json.dumps([asdict(rep) for rep in reps], ensure_ascii=False))


if __name__ == "__main__":
    main()
