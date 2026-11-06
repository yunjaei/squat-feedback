"""새 압력 어댑터의 실제 수신 확인용. 부저·카메라를 열지 않습니다."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', type=float, default=15.0, help='수집 길이(초), 기본 15초')
    args = parser.parse_args()
    if not 0 < args.seconds <= 120:
        parser.error('수집 길이는 0초 초과 120초 이하여야 합니다.')
    if args.output.exists():
        parser.error('출력 파일이 이미 있습니다. 다른 파일 이름을 사용하세요.')
    sys.path.insert(0, str(args.repo_root.resolve()))
    from src.adapters.pressure.snowforce_tcp import SnowForcePressureSource
    source = SnowForcePressureSource()
    frames = []
    idle_reads = 0
    failed = False
    try:
        print('SnowForce3에서 Send Data TCP를 먼저 체크하고 Connect를 누른 상태여야 합니다.')
        source.open()
        input('연결했습니다. Enter를 누르면 15초 기본 수집을 시작합니다: ')
        source.start(time.monotonic_ns())
        deadline = time.monotonic() + args.seconds
        print('센서를 손으로 눌렀다 떼며 합계 변화와 수신 여부를 확인하세요. Ctrl+C로도 끝낼 수 있습니다.')
        while time.monotonic() < deadline:
            frame = source.read()
            if frame is None:
                idle_reads += 1
                continue
            frames.append(frame)
            print(f'{frame.time_ms}ms / {frame.rows}x{frame.columns} / 합계 {sum(frame.values)}')
    except KeyboardInterrupt:
        print('\n수집을 중단했습니다.')
    except (OSError, EOFError) as error:
        failed = True
        print(f'확인 중 오류: {error}')
    finally:
        source.close()
    if not frames:
        print('정상 프레임이 없어 JSON을 저장하지 않았습니다. 실제 수신 확인은 미완료입니다.')
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # 파일을 새로 만들 때도 기존 결과를 덮어쓰지 않습니다.
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump([frame.to_dict() for frame in frames], stream, ensure_ascii=False, separators=(',', ':'))
        stream.write('\n')
    values = [sum(frame.values) for frame in frames]
    print(f'저장: {args.output.name}, {len(frames)}프레임, 합계 {min(values)}~{max(values)}, 미수신 대기 {idle_reads}회')
    print('합계 변화가 누르기·떼기에 맞았는지는 직접 확인해 알려 주세요. 저장만으로 시험 통과를 단정하지 않습니다.')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
