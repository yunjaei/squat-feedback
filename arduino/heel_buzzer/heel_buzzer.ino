#include <string.h>

// D36: ID?에는 장치 ID로, H에는 ACK를 먼저 보낸 뒤 부저로 응답합니다.
const byte BUZZER_PIN = 8;
const bool BUZZER_IS_ACTIVE = true;  // 액티브 부저는 true, 패시브 부저는 false
const unsigned long BEEP_DURATION_MS = 120;
const unsigned long BEEP_GAP_MS = 100;

char inputLine[16];
byte inputLength = 0;
bool inputOverflow = false;

void beepOnce() {
  if (BUZZER_IS_ACTIVE) {
    digitalWrite(BUZZER_PIN, HIGH);
    delay(BEEP_DURATION_MS);
    digitalWrite(BUZZER_PIN, LOW);
  } else {
    tone(BUZZER_PIN, 2000);
    delay(BEEP_DURATION_MS);
    noTone(BUZZER_PIN);
  }
}

void playHeelAlert() {
  for (byte i = 0; i < 3; i++) {
    beepOnce();
    if (i < 2) delay(BEEP_GAP_MS);
  }
}

void handleCommand(const char* command) {
  if (strcmp(command, "ID?") == 0) {
    Serial.println("ID,HEEL_BUZZER,1");
  } else if (strcmp(command, "H") == 0) {
    Serial.println("ACK");
    Serial.flush();  // ACK를 부저 동작보다 먼저 전송합니다.
    playHeelAlert();
  }
}

void setup() {
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
  Serial.begin(9600);
}

void loop() {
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
}
