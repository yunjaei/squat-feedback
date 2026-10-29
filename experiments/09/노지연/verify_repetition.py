"""6주차 CSV와 먼 쪽 튐 인공 입력으로 가까운 쪽 반복 인식을 확인한다."""

import csv
from dataclasses import replace
import importlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
previous = importlib.import_module('experiments.08.노지연.verify_repetition')
from src.domain.repetition.count_reps import count_reps


def main():
    rows = previous.make_rows([.61] * 3 + [.55] * 3)
    assert len(count_reps([r for r in rows if r.landmark == 23])) == 1
    assert count_reps([r for r in rows if r.landmark == 24]) == []
    jumped = [replace(r, y=.1 if r.frame < 3 else .95) if r.landmark == 24 else r for r in rows]
    assert count_reps(jumped) == count_reps(rows)
    assert len(count_reps([r for r in rows if r.landmark == 24], side='right')) == 1
    assert count_reps([r for r in rows if r.landmark == 23], side='right') == []
    left_standing = [replace(r, y=.5) if r.landmark == 23 else r for r in rows]
    assert count_reps(left_standing) == []
    assert len(count_reps(left_standing, side='right')) == 1
    assert count_reps([]) == []
    assert count_reps(previous.make_rows([.61, .61])) == []
    assert count_reps(previous.make_rows([.61] * 3))[0].complete is False
    assert count_reps(rows, source='live')[0].source == 'live'
    for side in ('LEFT', '', None):
        try:
            count_reps(rows, side=side)
        except ValueError:
            pass
        else:
            raise AssertionError('잘못된 side를 거부해야 합니다')
    assert count_reps(previous.make_rows([.61, .61, None, .61])) == []
    output = []
    for name, expected in [('01_normal', 4), ('02_shallow', 5), ('03_occluded', 3)]:
        rows = previous.read_landmarks(ROOT / f'experiments/06/노지연/outputs/{name}_pose.csv')
        groups = {}
        for row in rows:
            groups.setdefault(row.frame, {})[row.landmark] = row
        averaged = []
        for row in rows:
            pair = groups[row.frame]
            if row.landmark == 23:
                other = pair.get(24)
                row = replace(row, y=(row.y + other.y) / 2 if other and row.y is not None and other.y is not None else None)
            averaged.append(row)
        left = sum(r.complete for r in count_reps(rows))
        average = sum(r.complete for r in count_reps(averaged))
        assert left == expected == average, (name, left, average)
        output.append([name, average, left, expected])
        print(f'{name}: 양쪽 평균 {average}회 / 가까운 왼쪽 {left}회 / 기대 {expected}회')
    path = Path(__file__).with_name('repetition_results.csv')
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['영상', '양쪽 평균', '가까운 왼쪽', '기대 횟수'])
        writer.writerows(output)
    print('좌우 선택·잘못된 side·가까운 쪽 누락·먼 쪽 튐·미완료 반복 확인 통과')


if __name__ == '__main__':
    main()
