"""분석값을 바꾸지 않고 비교 기준·리뷰 경계 주석·집계 문구를 생성한다."""

import copy
import re
from collections import Counter

AUTO_BASIS = '자동 구간 [start_ms, end_ms)'
HUMAN_BASIS = '사람 구간 [start_ms, end_ms)'
# 리뷰 #7100922580에서 대응을 확인한 두 사례만 표시한다. 시간 문턱이나 동작 대응 규칙이 아니다.
REVIEW_BOUNDARIES = {'02_heel_lift': {(13867, 14633), (16267, 17167)}}
ROW_REPORT_FIELDS = frozenset({'comparison_basis', 'boundary_note', 'sensor_before_start_ms',
                              'sensor_before_start_offset_ms', 'agreement_interpretation'})


def automatic_comparison(status, start, end, events, *, available):
    if not available:
        return None, '센서 확인 불가'
    selected = [t for t in events if start <= t < end]
    comparison = ('보류' if status == 'withheld' else
                  '일치' if (status == 'improve') == bool(selected) else '불일치')
    return selected, comparison


def annotate_rows(name, rows, events, *, available):
    result = []
    for row in rows:
        decorated = {**row, 'comparison_basis': AUTO_BASIS, 'boundary_note': '',
                     'sensor_before_start_ms': None, 'sensor_before_start_offset_ms': None,
                     'agreement_interpretation': ''}
        interval = row['start_ms'], row['end_ms']
        if available and interval in REVIEW_BOUNDARIES.get(name, set()):
            preceding = [t for t in events if t < row['start_ms'] and not any(
                r['start_ms'] <= t < r['end_ms'] for r in rows)]
            if not preceding:
                raise ValueError('리뷰에서 확인한 구간 시작 전 감지를 찾지 못했습니다.')
            event = max(preceding)
            decorated.update(boundary_note='자동 구간 시작 직전 감지', sensor_before_start_ms=event,
                             sensor_before_start_offset_ms=row['start_ms']-event,
                             agreement_interpretation=('구간 내 감지 0건에 따른 형식상 일치. 실제 들림 정답으로 해석하지 않음.'
                                 if row['camera_sensor_comparison_auto_interval'] == '일치' else ''))
        result.append(decorated)
    return result


def comparison_summary(rows, human_comparison):
    counts = Counter(r['camera_sensor_comparison_auto_interval'] for r in rows)
    automatic = {'basis': AUTO_BASIS,
                 'counts': {key: counts[key] for key in ('일치', '불일치', '보류', '센서 확인 불가')},
                 'review_boundary_repetitions': [r['rep'] for r in rows if r['boundary_note']]}
    human = None
    if human_comparison is not None:
        human_counts = Counter(r['카메라-센서 비교'] for r in human_comparison['rows'])
        human = {'basis': HUMAN_BASIS, 'counts': {key: human_counts[key] for key in
            ('일치', '불일치', '보류', '대응 없음', '대응 모호', '카메라 결과 없음', '센서 확인 불가')}}
    return {'automatic': automatic, 'human': human}


def without_reporting(data):
    """명시한 표시 필드만 제외한다. 미지 필드·분석 결과는 비교에서 제외하지 않는다."""
    result = copy.deepcopy(data)
    result.pop('comparison_summary', None)
    result['rows'] = [{k: v for k, v in row.items() if k not in ROW_REPORT_FIELDS}
                      for row in result['rows']]
    return result


def comparison_claims(report):
    claims = []
    for name, label, basis in [('02_heel_lift', '②', 'automatic'),
                               ('l09', 'L09', 'human'), ('l09', 'L09', 'automatic')]:
        summary = report['datasets'][name]['comparison_summary'][basis]
        title = '자동 구간 기준' if basis == 'automatic' else '사람 구간 기준'
        count = summary['counts']
        claims.append(f"{label} {title}: 일치 {count['일치']}회·불일치 {count['불일치']}회.")
    for row in report['datasets']['02_heel_lift']['rows']:
        if row['boundary_note']:
            claims.append(f"② {row['rep']}회: {row['boundary_note']} {row['sensor_before_start_ms']:,}ms"
                          f"(자동 시작 {row['start_ms']:,}ms보다 {row['sensor_before_start_offset_ms']}ms 앞섬).")
    return claims


def validate_reporting(report):
    for name, data in report['datasets'].items():
        events = data['sensor_events'] or []
        available = data['sensor_events'] is not None
        rows = data['rows']
        for row in rows:
            if row['sensor_available'] != available:
                raise ValueError('센서 확인 가능 여부 불일치: '+name)
            expected = automatic_comparison(row['status'], row['start_ms'], row['end_ms'], events, available=available)
            if expected != (row['sensor_events_auto_interval'], row['camera_sensor_comparison_auto_interval']):
                raise ValueError('자동 구간 비교값 불일치: '+name)
        annotated = annotate_rows(name, rows, events, available=available)
        if annotated != rows:
            raise ValueError('비교 기준 또는 경계 주석 불일치: '+name)
        if comparison_summary(rows, data['comparison']) != data['comparison_summary']:
            raise ValueError('비교 기준별 집계 불일치: '+name)


def validate_comparison_text(body, report):
    validate_reporting(report)
    for claim in comparison_claims(report):
        if claim not in body:
            raise ValueError('비교 기준·집계·경계 설명 누락 또는 불일치: '+claim)
    for line in body.splitlines():
        if '②' in line and re.search(r'(?:5회\s*불일치|각\s*1[건개])', line):
            raise ValueError('②의 잘못된 자동 구간 집계 문구가 남아 있습니다.')
        if ('L09' in line and '10회 일치' in line and '사람 구간 기준' not in line):
            raise ValueError('L09 10회 일치의 사람 구간 기준이 누락됐습니다.')
