import time
import serial

port = serial.Serial("COM4", 9600)
time.sleep(2)  # 연결 직후 아두이노가 재시작되므로 잠시 기다림
port.write(b"1")
time.sleep(1)
port.write(b"0")
port.close()