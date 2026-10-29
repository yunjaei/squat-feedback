#include <string.h>

// D36: ID?에는 장치 ID로, H에는 ACK를 먼저 보낸 뒤 부저로 응답합니다.
const byte BUZZER_PIN = 8;
const bool BUZZER_IS_ACTIVE = true;  // 액티브 부저는 true, 패시브 부저는 false
const unsigned long BEEP_DURATION_MS = 120;  // 임시값: 짧은 알림 길이
const unsigned long BEEP_GAP_MS = 100;  // 임시값: 알림 사이 간격
const byte BEEP_COUNT = 3;

char inputLine[16];
byte inputLength = 0;
bool inputOverflow = false;
bool alertRunning = false;
bool beepIsOn = false;
byte completedBeeps = 0;
unsigned long nextAlarmChange = 0;

void setBuzzerOn() {
  if (BUZZER_IS_ACTIVE) {
    digitalWrite(BUZZER_PIN, HIGH);
  } else {
    tone(BUZZER_PIN, 2000);
  }
}

void setBuzzerOff() {
  if (BUZZER_IS_ACTIVE) {
    digitalWrite(BUZZER_PIN, LOW);
  } else {
    noTone(BUZZER_PIN);
  }
}

void startHeelAlert() {
  if (alertRunning) return;

  alertRunning = true;
  beepIsOn = true;
  completedBeeps = 0;
  setBuzzerOn();
  nextAlarmChange = millis() + BEEP_DURATION_MS;
}

void updateHeelAlert() {
  if (!alertRunning || static_cast<long>(millis() - nextAlarmChange) < 0) return;

  if (beepIsOn) {
    setBuzzerOff();
    beepIsOn = false;
    completedBeeps++;
    if (completedBeeps >= BEEP_COUNT) {
      alertRunning = false;
      return;
    }
    nextAlarmChange = millis() + BEEP_GAP_MS;
    return;
  }

  setBuzzerOn();
  beepIsOn = true;
  nextAlarmChange = millis() + BEEP_DURATION_MS;
}

void handleCommand(const char* command) {
  if (strcmp(command, "ID?") == 0) {
    Serial.println("ID,HEEL_BUZZER,1");
  } else if (strcmp(command, "H") == 0) {
    Serial.println("ACK");
    Serial.flush();  // ACK를 부저 동작보다 먼저 전송합니다.
    // 알림이 끝나기 전에 받은 H는 ACK만 보내고 무시해 중복 알림을 쌓지 않습니다.
    if (!alertRunning) startHeelAlert();
  }
}

void setup() {
  pinMode(BUZZER_PIN, OUTPUT);
  setBuzzerOff();
  Serial.begin(9600);
}

void loop() {
  updateHeelAlert();

  while (Serial.available() > 0) {
    const char incoming = static_cast<char>(Serial.read());
    if (incoming == '\r') continue;

    if (incoming == '\n') {
      if (!inputOverflow) {
        inputLine[inputLength] = '\0';
        handleCommand(inputLine);
      }
      inputLength = 0;
      inputOverflow = false;
      continue;
    }

    if (inputLength < sizeof(inputLine) - 1) {
      inputLine[inputLength++] = incoming;
    } else {
      inputOverflow = true;
    }
  }

  updateHeelAlert();
}
