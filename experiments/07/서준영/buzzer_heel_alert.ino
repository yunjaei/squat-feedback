// SnowForce3 센서 알림 시험: PC가 H와 줄바꿈을 보내면 짧게 세 번 울립니다.

const int BUZZER_PIN = 8;

// 우레탄 마감 부저를 쓰면 true, 마감이 없는 부저를 쓰면 false로 설정합니다.
// true: 액티브 부저, false: 패시브 부저
const bool BUZZER_IS_ACTIVE = true;

void beepOnce() {
  if (BUZZER_IS_ACTIVE) {
    digitalWrite(BUZZER_PIN, HIGH);
    delay(120);
    digitalWrite(BUZZER_PIN, LOW);
  } else {
    tone(BUZZER_PIN, 2000);
    delay(120);
    noTone(BUZZER_PIN);
  }
}

void playHeelAlert() {
  for (int count = 0; count < 3; count++) {
    beepOnce();
    delay(100);
  }
}

void setup() {
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
  Serial.begin(9600);
}

void loop() {
  while (Serial.available() > 0) {
    const char command = Serial.read();
    if (command == 'H') {
      playHeelAlert();
    }
  }
}
