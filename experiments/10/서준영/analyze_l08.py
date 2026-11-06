"""L08의 사람이 작성한 영상·소리 시각을 대조합니다. 미입력은 정상으로 간주하지 않습니다."""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path

FIELDS = ['repetition','kind','start_ms','end_ms','gap_ms','contact_ms','buzzer_ms','video_reviewed','audio_reviewed','gap_status','note']


def integer(value, field):
    if value == '': return None
    if not value.isdecimal(): raise ValueError(f'{field}: 0 이상의 ms 정수를 입력하세요.')
    return int(value)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',required=True,type=Path)
    parser.add_argument('--output-dir',required=True,type=Path)
    args=parser.parse_args()
    with args.input.open(encoding='utf-8-sig',newline='') as stream:
        reader=csv.DictReader(stream)
        if reader.fieldnames != FIELDS: raise ValueError('CSV 헤더가 정해진 양식과 다릅니다.')
        rows=list(reader)
    if len(rows)!=11: raise ValueError('시작 동작 0번과 반복 1~10번의 11행이 필요합니다.')
    results=[];seen=set();all_sounds=set();windows=[]
    for row in rows:
        if None in row or any(v is None for v in row.values()): raise ValueError('CSV 열 수가 올바르지 않습니다.')
        row={k:v.strip() for k,v in row.items()}
        rep=integer(row['repetition'],'repetition')
        if rep is None or rep not in range(11) or rep in seen: raise ValueError('반복 번호는 중복 없이 0~10이어야 합니다.')
        seen.add(rep)
        expected='sync' if rep==0 else 'normal' if rep<=5 else 'lift'
        if row['kind'] != expected: raise ValueError(f'{rep}번 kind는 {expected}이어야 합니다.')
        vr,ar=row['video_reviewed'],row['audio_reviewed']
        if vr not in ('yes','no') or ar not in ('yes','no'): raise ValueError('관찰 완료는 yes/no로 입력하세요.')
        gap_status=row['gap_status'] or 'unreviewed'
        if gap_status not in ('unreviewed','no_gap','gap','unclear'): raise ValueError('gap_status가 올바르지 않습니다.')
        begin=integer(row['start_ms'],'start_ms');end=integer(row['end_ms'],'end_ms')
        gap=integer(row['gap_ms'],'gap_ms');contact=integer(row['contact_ms'],'contact_ms')
        if (begin is None)!=(end is None) or (begin is not None and begin>=end): raise ValueError('시작·끝은 함께 입력하고 시작 < 끝이어야 합니다.')
        if contact is not None and (gap is None or gap>=contact): raise ValueError('재접촉을 입력했다면 틈이 있고 틈 < 재접촉이어야 합니다.')
        if gap_status=='gap' and gap is None: raise ValueError('gap 상태에는 틈 발생 시각이 필요합니다.')
        if gap_status=='no_gap' and gap is not None: raise ValueError('no_gap 상태와 틈 발생 시각이 모순됩니다.')
        if gap is not None and begin is not None and (not begin<=gap<=end or (contact is not None and contact>end)):
            raise ValueError('틈·재접촉은 반복 구간 안이어야 합니다. 구간을 먼저 확인하세요.')
        pieces=row['buzzer_ms'].split(';') if row['buzzer_ms'] else []
        if any(not v.strip() for v in pieces): raise ValueError('소리 시각은 빈 항목 없이 세미콜론으로 구분하세요.')
        sounds=[integer(v.strip(),'buzzer_ms') for v in pieces]
        if len(set(sounds))!=len(sounds) or sounds!=sorted(sounds): raise ValueError('소리 시각은 중복 없이 오름차순으로 입력하세요.')
        if all_sounds.intersection(sounds): raise ValueError('같은 소리 시각이 여러 반복에 중복 입력됐습니다.')
        all_sounds.update(sounds)
        if begin is not None:windows.append((begin,end,rep))
        inside=[t for t in sounds if begin is not None and begin<=t<=end]
        outside=[t for t in sounds if begin is not None and not begin<=t<=end]
        if rep==0 and vr=='yes' and ar=='yes' and gap_status not in ('unreviewed','unclear'):
            outcome='시작 동작·정상/들림 반복 평가 제외'
        elif vr!='yes' or ar!='yes' or begin is None or gap_status in ('unreviewed','unclear'):
            outcome='미확인(영상·오디오 관찰과 반복 구간 입력 필요)'
        elif expected=='normal' and gap is not None:
            outcome='계획과 다른 영상 관찰(정상 반복에 틈 있음)·확인 필요'
        elif expected=='lift' and gap is None:
            outcome='영상 들림 시각 미확인·들림 시험 조건 확인 필요'
        elif outside:
            outcome='경계/반복 구간 밖 소리·대조 필요'
        elif expected=='normal':
            outcome='잘못 울림' if inside else '정상 반복에서 소리 없음'
        else:
            outcome='들림 반복 중 소리 있음' if inside else '들림 반복 중 소리 없음'
        # 한 알림 묶음(3비프) 중 첫 소리만 입력합니다. 별도 알림 묶음이 여럿이면 복수 입력합니다.
        differences=[t-gap for t in sounds] if gap is not None and vr=='yes' and ar=='yes' and gap_status=='gap' else []
        results.append({'반복 번호':rep,'동작':expected,'반복 시작ms':begin,'반복 끝ms':end,
            '영상 틈ms':gap,'재접촉ms':contact,'부저 소리 시작ms':';'.join(map(str,sounds)),
            '각 소리-틈 차이ms':';'.join(map(str,differences)),
            '최초 소리-틈 차이ms':differences[0] if differences else None,
            '구간 밖 소리ms':';'.join(map(str,outside)),
            '영상 관찰 완료':vr,'소리 관찰 완료':ar,'틈 관찰 상태':gap_status,'관찰 결과':outcome,'메모':row['note']})
    if [r for _,_,r in sorted(windows)] != sorted(r for _,_,r in windows):
        raise ValueError('반복 번호 순서와 영상 시각 순서가 다릅니다.')
    windows.sort()
    if any(a[1]>=b[0] for a,b in zip(windows,windows[1:])):
        raise ValueError('반복 구간이 겹치거나 경계를 공유합니다. 소리 배정이 중복되므로 확인하세요.')
    results.sort(key=lambda x:x['반복 번호'])
    report={'시간축':'모든 시각은 같은 제출 영상 기준 ms. JSON 시간 보정은 이 도구에서 하지 않음.',
        '차이 정의':'부저 소리 시작 - 첫 틈. 음수는 소리가 먼저 난 경우이며 음수를 그대로 유지함.',
        '주석':'buzzer_ms는 알림 묶음(3비프)의 첫 소리 시작 시각만 입력함. 별도 알림 묶음이 여러 번이면 세미콜론으로 모두 입력함. 지연 합격 허용값은 정하지 않음.',
        '소리관찰 주의':'영상만 먼저 음소거 관찰 완료한 뒤 소리 시각을 입력해야 함. 스크립트는 실제 관찰 순서를 인증하지 않음.',
        '시작 동작 소리ms':[t for row in results if row['반복 번호']==0 for t in map(int,filter(None,row['부저 소리 시작ms'].split(';')))],
        '반복 밖 입력 소리ms':sorted(t for row in results if row['반복 번호']!=0 for t in map(int,filter(None,row['부저 소리 시작ms'].split(';'))) if not any(a<=t<=b for a,b,_ in windows)),
        '결과':results}
    args.output_dir.mkdir(parents=True,exist_ok=True)
    outputs=[args.output_dir/'l08_result.csv',args.output_dir/'l08_calculation.json']
    if any(p.exists() for p in outputs): raise ValueError('출력 파일이 이미 있습니다. 새 출력 폴더를 지정하세요.')
    with outputs[0].open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(results[0]));writer.writeheader();writer.writerows(results)
    outputs[1].write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'입력 {len(results)}행. 평가 미확인 {sum(r["관찰 결과"].startswith("미확인") for r in results)}행.')
    print('실제 영상·장치 시험 여부는 자동 확인하지 않습니다.')


if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError) as error:
        raise SystemExit(f'오류: {error}')
