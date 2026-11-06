"""선택한 JSON 시간 구간의 기준값과 기존 판정 결과를 비교합니다. 자세의 안정성은 사람이 확인해야 합니다."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

LIFT_RATIO = 0.50  # 임시값
RECOVERY_RATIO = 0.80  # 임시값


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', required=True, type=Path)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--baseline-start-ms', required=True, type=int, help='JSON 시간축의 시작, 포함')
    parser.add_argument('--baseline-end-ms', required=True, type=int, help='JSON 시간축의 끝, 제외')
    parser.add_argument('--output-dir', required=True, type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.repo_root.resolve()))
    from src.domain.models.pressure import PressureFrame
    from src.domain.pressure.heel_lift import HeelLiftDetector
    from src.domain.pressure.pressure_value import calculate_pressure_sum
    source = args.input.resolve()
    source_bytes = source.read_bytes()
    records = json.loads(source_bytes.decode('utf-8-sig'))
    if not isinstance(records, list) or not records or any(not isinstance(r, dict) for r in records):
        raise ValueError('입력은 비어 있지 않은 압력 레코드 배열이어야 합니다.')
    frames = [PressureFrame.from_dict(record) for record in records]
    if any(a.time_ms > b.time_ms for a, b in zip(frames, frames[1:])):
        raise ValueError('JSON 시각은 오름차순이어야 합니다.')
    if len({(f.rows, f.columns) for f in frames}) != 1:
        raise ValueError('기록 중 행렬 크기가 달라집니다.')
    start, end = args.baseline_start_ms, args.baseline_end_ms
    if not 0 <= start < end <= frames[-1].time_ms:
        raise ValueError('기준 구간은 기록 범위 안의 0 <= 시작 < 끝이어야 합니다.')
    folder = args.repo_root/'experiments'/'09'/'서준영'
    official = json.loads((folder/'l09_retake_calculation.json').read_text(encoding='utf-8'))
    original = folder/'pressure_l09_retake.json'
    if source_bytes != original.read_bytes():
        raise ValueError('이 도구는 9주차 L09 원본과 일치하는 JSON에만 +832ms를 적용합니다.')
    offset = official['offset_ms']
    if offset != 832:
        raise ValueError('기존 L09 시간 환산값이 832ms와 다릅니다. 검토가 필요합니다.')
    selected = [calculate_pressure_sum(f) for f in frames if start <= f.time_ms < end]
    old_samples = [calculate_pressure_sum(f) for f in frames if f.time_ms < 2000]
    if not selected:
        raise ValueError('선택 구간에 압력 프레임이 없습니다.')

    def detect(samples, cutoff):
        detector = HeelLiftDetector(lift_ratio=LIFT_RATIO, recovery_ratio=RECOVERY_RATIO)
        baseline = detector.calibrate(samples)
        events = [f.time_ms for f in frames if f.time_ms >= cutoff and detector.update(calculate_pressure_sum(f))]
        return baseline, events

    old_baseline, original_events = detect(old_samples, 2000)
    if abs(old_baseline-official['baseline']) > 1e-8 or original_events != official['sensor_events_json_ms']:
        raise ValueError('기존 기준값·이벤트를 재현하지 못했습니다.')
    _, old_same_cutoff = detect(old_samples, end)
    new_baseline, new_events = detect(selected, end)
    mapped = [e + offset for e in new_events]
    comparison = []
    for row in official['rows']:
        begin, finish = row['반복 시작(ms)'], row['반복 끝(ms)']
        old_in = [e+offset for e in old_same_cutoff if begin <= e+offset <= finish]
        new_in = [t for t in mapped if begin <= t <= finish]
        if finish < end+offset:
            observation = '재판정 시작 전 구간·평가하지 않음'
        elif not new_in:
            observation = '구간 안 새 감지 없음·경계 및 상태 유지 별도 확인 필요'
        else:
            observation = '구간 안 새 감지 있음'
        comparison.append({'반복 번호':row['반복 번호'],'동작':row['동작'],
            '반복 시작_영상ms':begin,'반복 끝_영상ms':finish,
            '기존 공식 결과':row['결과'],'기존 공식 구간 내 감지_영상ms':row['센서 감지 시각(ms)'],
            '같은 시작점_이전 기준 감지_영상ms':';'.join(map(str,old_in)),
            '같은 시작점_새 기준 감지_영상ms':';'.join(map(str,new_in)), '관찰':observation})
    sync_time = official['sync_video_gap_ms']
    report = {
        '원본 SHA256':hashlib.sha256(source_bytes).hexdigest(),
        '합계 방법':'전체 행렬 합계', '들림 비율_임시':LIFT_RATIO,'회복 비율_임시':RECOVERY_RATIO,
        '기준 구간_JSONms_시작포함끝제외':[start,end],
        '기준 구간_영상환산ms_시작포함끝제외':[start+offset,end+offset],
        '선택 프레임 수':len(selected),'선택 프레임 합계_최소':min(selected),'선택 프레임 합계_최대':max(selected),
        '안정 자세 확인':'도구로 확인하지 않음. 사람이 영상으로 선택 구간을 확인해야 함.',
        '기존 기준값':old_baseline,'새 기준값':new_baseline,
        '기존 공식 이벤트_JSONms':original_events,'기존 공식 이벤트_영상ms':[e+offset for e in original_events],
        '같은 시작점_이전 기준 이벤트_JSONms':old_same_cutoff,
        '새 기준 이벤트_JSONms':new_events,'새 기준 이벤트_영상ms':mapped,
        '시작 동작_영상 틈ms':sync_time,
        '시작 동작 전후_새 기준 이벤트_영상ms':[t for t in mapped if t < official['rows'][0]['반복 시작(ms)']],
        '시간 환산':'기존 L09 동기화 +832ms를 고정 사용. 새 기준의 첫 감지로 다시 동기화하지 않음.',
        '판정 시작_JSONms':end,
        '상태 초기화 주의':'같은 시작점 비교는 두 판정기를 기준 구간 끝에서 새로 시작함. 기존 공식 판정은 2000ms부터 상태를 누적했으므로 이벤트 차이에 시작점·상태 초기화 영향도 있음.',
        '경계 주의':'기존 9회차 경계 표기는 보존. 새 기준에서 구간 내 감지가 없다는 이유만으로 놓침을 확정하지 않음. 원시 압력 하강과 회복 상태 대조 필요.',
        '반복 비교':comparison,
        '같은 시작점_새로 생긴 이벤트_JSONms':sorted(set(new_events)-set(old_same_cutoff)),
        '같은 시작점_없어진 이벤트_JSONms':sorted(set(old_same_cutoff)-set(new_events)),
    }
    args.output_dir.mkdir(parents=True,exist_ok=True)
    json_path=args.output_dir/'baseline_comparison.json'
    csv_path=args.output_dir/'baseline_repetition_comparison.csv'
    for target in (json_path,csv_path):
        if target.exists(): raise ValueError(f'기존 출력이 있습니다. 다른 출력 폴더를 지정하세요: {target.name}')
    json_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with csv_path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(comparison[0]));writer.writeheader();writer.writerows(comparison)
    print(f'기존 기준 {old_baseline:.6f}, 선택 구간 기준 {new_baseline:.6f}, 프레임 {len(selected)}개')
    print('선택 구간의 안정 자세는 영상 확인이 필요합니다. 실제 시험 완료 결과로 자동 확정하지 않습니다.')


if __name__ == '__main__':
    try: main()
    except (ValueError,OSError,KeyError,TypeError) as error:
        raise SystemExit(f'오류: {error}')
