"""가짜 로컬 TCP로 PressureSource 규약을 확인합니다. 실제 센서 시험이 아닙니다."""
from pathlib import Path
import json
import socket
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.adapters.pressure.snowforce_tcp import SnowForcePressureSource, SnowForceTcpReceiver


def packet(values=(1,2,3,4), rows=2, columns=2):
    data=bytearray(96+len(values));data[:4]=b'~~~~'
    data[4:7]=(len(data)-8).to_bytes(3,'little')
    data[88:91]=rows.to_bytes(3,'little');data[92:95]=columns.to_bytes(3,'little')
    data[96:]=bytes(values)
    return bytes(data)


def require(value, message):
    if not value:raise AssertionError(message)


def wait_for(predicate):
    until=time.monotonic()+1
    while not predicate():
        if time.monotonic()>=until:raise AssertionError('가짜 서버 수신 대기 초과')
        time.sleep(0.005)


def main():
    checks=[]
    server=socket.socket();server.bind(('127.0.0.1',0));server.listen()
    source=SnowForcePressureSource(port=server.getsockname()[1])
    peer=None
    try:
        source.open();peer,_=server.accept();source.open()
        peer.sendall(packet((9,9,9,9)))
        time.sleep(0.04)
        origin=time.monotonic_ns()-200_000_000
        source.start(origin)
        before=time.monotonic();require(source.read() is None,'시작 전 값 폐기 실패')
        elapsed=time.monotonic()-before
        require(0.08<=elapsed<0.3,'100ms 유한 대기 실패')
        checks.append('시작 전 값 폐기·100ms None·연결 유지')
        first=packet((0,2,3,4))
        peer.sendall(first[:5]);require(source.read() is None,'부분 헤더에서 대기 실패')
        peer.sendall(first[5:98]);require(source.read() is None,'부분 행렬에서 대기 실패')
        last_send=time.monotonic_ns();peer.sendall(first[98:])
        frame=source.read();require(frame is not None and frame.values==(0,2,3,4),'부분 패킷 복구·원시0 유지 실패')
        require(frame.time_ms>200 and frame.time_ms>=(last_send-origin)//1_000_000,'원점 시간 실패')
        checks.append('헤더·행렬 분할 및 idle 뒤 복구·원시 0·촬영 원점')
        peer.sendall(packet((5,6,7,8))+packet((10,11,12,13)))
        wait_for(lambda:len(source._frames)==2)
        received_limit=(time.monotonic_ns()-origin)//1_000_000
        time.sleep(0.12)
        a,b=source.read(),source.read()
        require(a.values==(5,6,7,8) and b.values==(10,11,12,13),'FIFO 실패')
        require(a.time_ms<=b.time_ms<=received_limit,'소비 지연이 수신 시각을 바꿈')
        checks.append('한 recv 여러 장 FIFO·소비 지연과 수신 시각 분리')
        peer.sendall(packet((8,),rows=0)+packet((1,),rows=2,columns=2)+b'~~~~\x00\x00\x00!'+packet((8,7,6,5)))
        require(source.read().values==(8,7,6,5),'잘못된 패킷 뒤 정상 복구 실패')
        checks.append('행렬 크기·데이터 부족·잘못된 길이 폐기 후 복구')
        oversized=bytearray(packet());oversized[4:7]=(100000-8).to_bytes(3,'little')
        peer.sendall(oversized+packet((7,8,9,10)))
        recovered=source.read()
        require(recovered is not None and recovered.values==(7,8,9,10),'불량 긴 길이가 정상 패킷을 막음')
        checks.append('행렬과 맞지 않는 긴 패킷 길이 조기 폐기·후속 정상 복구')
        peer.sendall(packet((99,99,99,99)))
        wait_for(lambda:len(source._frames)==1)
        peer.sendall(packet()[:50]);wait_for(lambda:len(source._buffer)==50)
        source.start(time.monotonic_ns())
        require(source.read() is None,'재시작 시 queue/부분 패킷 폐기 실패')
        peer.sendall(packet()[50:]+packet((21,22,23,24)))
        require(source.read().values==(21,22,23,24),'재시작 잔여 조각 복구 실패')
        checks.append('반복 start의 이전 대기값·부분 패킷 폐기')
        peer.close();peer=None
        wait_for(lambda:source._error is not None)
        try:source.read()
        except OSError:pass
        else:raise AssertionError('EOF가 OSError 아님')
        checks.append('연결 종료 OSError')
        source.close();source.close()
        try:source.read()
        except OSError:pass
        else:raise AssertionError('닫힌 연결이 OSError 아님')
        checks.append('close 반복·닫힌 read')
    finally:
        source.close()
        if peer:peer.close()
        server.close()
    for exception in (RuntimeError('가짜 오류'),ValueError('가짜 오류')):
        with patch('socket.create_connection',side_effect=exception):
            try:SnowForcePressureSource().open()
            except OSError:pass
            else:raise AssertionError('라이브러리 오류 변환 실패')
    checks.append('라이브러리 오류의 OSError 변환')
    failed_source=SnowForcePressureSource();sentinel=object()
    failed_source._socket=sentinel;failed_source._origin_ns=time.monotonic_ns()
    with patch('select.select',side_effect=RuntimeError('가짜 수신 라이브러리 오류')):
        failed_source._receive_loop(sentinel)
    try:failed_source.read()
    except OSError:pass
    else:raise AssertionError('수신 흐름 라이브러리 오류 변환 실패')
    failed_source.close()
    checks.append('수신 흐름 라이브러리 오류도 read OSError로 변환')
    # 이전 실험용 connect/read_matrix 경로도 가짜 소켓으로 확인합니다.
    class FakeSocket:
        def __init__(self):self.data=[packet()]
        def settimeout(self,value):pass
        def recv(self,size):return self.data.pop(0)
        def close(self):pass
    with patch('socket.create_connection',return_value=FakeSocket()):
        with SnowForceTcpReceiver() as legacy:
            require(legacy.shape==(2,2) and legacy.read_matrix()==((1,2),(3,4)),'이전 API 호환 실패')
    checks.append('이전 connect/read_matrix/context API 호환')
    out=Path(__file__).with_name('pressure_adapter_result.json')
    out.write_text(json.dumps({'검증 종류':'가짜 로컬 TCP·가짜 소켓, 실제 장치 아님','통과 묶음 수':len(checks),'확인 항목':checks,'빈 read 대기초':elapsed},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'압력 규약 검증 {len(checks)}개 묶음 통과')

if __name__=='__main__':main()
