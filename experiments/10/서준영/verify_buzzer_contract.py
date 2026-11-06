"""가짜 시리얼로 Buzzer 실패 반환과 재전송 금지를 확인합니다. 실제 부저 시험이 아닙니다."""
from pathlib import Path
import json
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from src.adapters.device.heel_buzzer import HeelBuzzer


class FakeSerial:
    def __init__(self,replies=(),error=None):
        self.is_open=True;self._timeout=0.1;self.replies=list(replies);self.writes=[];self.error=error
        self.negative_timeouts=[];self.read_count=0
    @property
    def timeout(self):return self._timeout
    @timeout.setter
    def timeout(self,value):
        if value < 0:
            self.negative_timeouts.append(value)
            raise ValueError('음수 timeout')
        self._timeout=value
    def write(self,data):
        if self.error:raise self.error
        self.writes.append(data)
    def flush(self):pass
    def readline(self):
        self.read_count+=1
        return self.replies.pop(0) if self.replies else b''
    def close(self):self.is_open=False


def require(condition,message):
    if not condition:raise AssertionError(message)


def main():
    checks=[]
    good=FakeSerial([b'ID,HEEL_BUZZER,1\r\n',b'ACK\r\n'])
    with patch('serial.Serial',return_value=good):
        device=HeelBuzzer('FAKE',identify_timeout=.01)
        require(device.connect() and device.send_heel_lift(),'ID/ACK 성공 경로 실패')
        require(good.writes==[b'ID?\n',b'H\n'],'명령 형식·1회 전송 실패')
        require(good.timeout==.1,'읽기 timeout 복원 실패')
        device.close();device.close()
    checks.append('ID·ACK 성공·줄끝 처리·H 1회·close 반복')
    for error in (OSError('가짜 오류'),RuntimeError('가짜 오류'),ValueError('가짜 오류')):
        with patch('serial.Serial',side_effect=error):
            require(HeelBuzzer('FAKE').connect() is False,'포트 라이브러리 오류 누출')
        bad=FakeSerial(error=error);device=HeelBuzzer('FAKE');device._connection=bad
        require(device.send_heel_lift() is False,'송신 라이브러리 오류 누출')
        require(device._connection is None,'실패 연결 미종료')
    checks.append('포트·송신 라이브러리 3종 실패 False·연결 종료')
    empty=FakeSerial();device=HeelBuzzer('FAKE',ack_timeout=.002);device._connection=empty
    require(device.send_heel_lift() is False and empty.writes==[b'H\n'],'ACK 없음 재전송 발생')
    checks.append('ACK 없음 False·H 재전송 없음')
    for ticks in ([0,.49,.51],[0,.49,.5]):
        connection=FakeSerial();device=HeelBuzzer('FAKE');device._connection=connection
        with patch('src.adapters.device.heel_buzzer.time.monotonic',side_effect=ticks):
            require(device.send_heel_lift() is False,'마감 경계 오류')
        require(connection.timeout==.1 and connection.writes==[b'H\n'],'마감 복원·송신 횟수 오류')
        require(connection.negative_timeouts==[] and connection.read_count==0,'마감 뒤 timeout 설정 또는 읽기 발생')
    checks.append('ACK 마감 정각·직후 음수 timeout 방지')
    device=HeelBuzzer('FAKE')
    require(device.send_heel_lift() is False,'미연결 송신 실패')
    no_id=FakeSerial()
    with patch('serial.Serial',return_value=no_id):
        device=HeelBuzzer('FAKE',identify_timeout=.002)
        require(device.connect() is False,'ID 없는데 성공')
        require(device.send_heel_lift() is False and b'H\n' not in no_id.writes,'ID 없이 H 송신')
    checks.append('미연결·ID 미확인 시 H 송신 금지')
    out=Path(__file__).with_name('buzzer_contract_result.json')
    out.write_text(json.dumps({'검증 종류':'가짜 시리얼, 실제 부저 아님','통과 묶음 수':len(checks),'확인 항목':checks},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'부저 규약 검증 {len(checks)}개 묶음 통과')

if __name__=='__main__':main()
