/*
 * 제스처 마법봉 - 책상 Uno 펌웨어 [기본 키트 버전: 부품 도착 전 테스트용]
 *
 *  버튼1 D2 / 버튼2 D4  (키트 택트 스위치, 한쪽 GND → INPUT_PULLUP, 누르면 LOW)
 *  LED 빨강 D6 / 초록 D5 / 노랑 D3 (220Ω)  ← 봉 끝 RGB LED 대신 (마법봉 상태 표시)
 *  보드 내장 LED D13 ← 진동·부저 대신 깜빡임
 *  없음: 책상 정답/오답 LED (DESK 명령은 무시), LCD (Jetson 터미널에 출력), 조도센서 (SEN -1)
 *
 *  봉 끝 RGB 대신 LED 3개: 빨강 D6 = R, 초록 D5 = G, 노랑 D3 = B 대체 (완성본과 같은 조합)
 *    IDLE  켜짐·대기    노랑만          (완성본 파랑 B)
 *    DRAW  글자 입력 중 빨강+초록       (완성본 노랑 R+G)
 *    SEND  제출·판정 중 빨강+노랑       (완성본 보라 R+B)
 *    WRONG 틀림         빨강 깜빡임 2초 (완성본 빨강)
 *    RIGHT 맞음         초록 2초        (완성본 초록)
 *
 *  명령은 완성본(uno_desk)과 같다: WAND / DESK / LCD / BUZ / VIB / RGB / PING / OFF
 */
#define DEBOUNCE_MS      50     // 버튼 튐 방지 (50ms 동안 같은 값이어야 인정)
#define SENSOR_PERIOD_MS 500
#define RESULT_HOLD_MS   2000

const uint8_t PIN_BTN1 = 2, PIN_BTN2 = 4;
const uint8_t PIN_RED = 6, PIN_GREEN = 5, PIN_YELLOW = 3;
const uint8_t PIN_FX = 13;      // 내장 LED

// ---------- 버튼 ----------
struct Button { uint8_t pin; const char* name; bool stable; bool lastRaw; unsigned long changedAt; };
Button btns[2] = { {PIN_BTN1, "B1", false, false, 0}, {PIN_BTN2, "B2", false, false, 0} };

void pollButtons() {
  unsigned long now = millis();
  for (auto &b : btns) {
    bool raw = digitalRead(b.pin) == LOW;
    if (raw != b.lastRaw) { b.lastRaw = raw; b.changedAt = now; }
    if (raw != b.stable && now - b.changedAt >= DEBOUNCE_MS) {
      b.stable = raw;
      Serial.print(F("EVT ")); Serial.print(b.name); Serial.print(' '); Serial.println(raw ? 1 : 0);
    }
  }
}

// ---------- LED 3개 = 마법봉 상태 ----------
enum WandState { W_OFF, W_IDLE, W_DRAW, W_SEND, W_WRONG, W_RIGHT, W_MANUAL };
WandState wand = W_OFF;
uint8_t wandBright = 255;
unsigned long wandSince = 0;

void leds(uint8_t r, uint8_t g, uint8_t y) { analogWrite(PIN_RED, r); analogWrite(PIN_GREEN, g); analogWrite(PIN_YELLOW, y); }
void setWand(int s) { wand = (WandState)s; wandSince = millis(); }   // int 인자: Arduino 자동 프로토타입 오류 방지

void updateWand() {
  unsigned long t = millis() - wandSince;
  uint8_t B = wandBright;
  switch (wand) {
    case W_OFF:   leds(0, 0, 0); break;
    case W_IDLE:  leds(0, 0, B); break;
    case W_DRAW:  leds(B, B, 0); break;
    case W_SEND:  leds(B, 0, B); break;
    case W_WRONG: leds((t / 200) % 2 ? 0 : B, 0, 0); if (t > RESULT_HOLD_MS) setWand(W_IDLE); break;
    case W_RIGHT: leds(0, B, 0); if (t > RESULT_HOLD_MS) setWand(W_IDLE); break;
    case W_MANUAL: break;
  }
}

// ---------- 진동·부저 대신 내장 LED ----------
int fxLeft = 0; unsigned int fxMs = 0; bool fxOn = false; unsigned long fxNext = 0;
void startFx(int n, int ms) { fxLeft = constrain(n, 1, 10); fxMs = constrain(ms, 50, 1500); fxOn = false; fxNext = millis(); }
void updateFx() {
  if (fxLeft <= 0 && !fxOn) return;
  unsigned long now = millis();
  if ((long)(now - fxNext) < 0) return;
  if (fxOn) { digitalWrite(PIN_FX, LOW); fxOn = false; fxLeft--; }
  else if (fxLeft > 0) { digitalWrite(PIN_FX, HIGH); fxOn = true; }
  fxNext = now + fxMs;
}

// ---------- 센서 (조도센서 없음) ----------
unsigned long sensorNext = 0;
void pollSensors() {
  unsigned long now = millis();
  if ((long)(now - sensorNext) < 0) return;
  sensorNext = now + SENSOR_PERIOD_MS;
  Serial.println(F("SEN -1"));
}

// ---------- 명령 ----------
char line[48]; uint8_t lineLen = 0;

void handleCommand(char* cmd) {
  char* sp = strchr(cmd, ' ');
  char* arg = sp ? sp + 1 : cmd + strlen(cmd);
  if (sp) *sp = 0;
  int r, g, b, n, ms;

  if (!strcmp(cmd, "PING") || !strcmp(cmd, "LCD") || !strcmp(cmd, "LCDCLR") || !strcmp(cmd, "DESK")) { /* 부품 없음 */ }
  else if (!strcmp(cmd, "WAND")) {
    char* bs = strchr(arg, ' ');
    if (bs) { *bs = 0; wandBright = constrain(atoi(bs + 1), 0, 255); }
    if (!strcmp(arg, "IDLE")) setWand(W_IDLE);
    else if (!strcmp(arg, "DRAW")) setWand(W_DRAW);
    else if (!strcmp(arg, "SEND")) setWand(W_SEND);
    else if (!strcmp(arg, "WRONG")) setWand(W_WRONG);
    else if (!strcmp(arg, "RIGHT")) setWand(W_RIGHT);
    else { Serial.println(F("ERR WAND state")); return; }
  }
  else if (!strcmp(cmd, "RGB")) {   // 점검용: 빨강=r, 초록=g, 노랑=b
    if (sscanf(arg, "%d %d %d", &r, &g, &b) != 3) { Serial.println(F("ERR RGB args")); return; }
    setWand(W_MANUAL); leds(constrain(r, 0, 255), constrain(g, 0, 255), constrain(b, 0, 255));
  }
  else if (!strcmp(cmd, "VIB")) {
    if (sscanf(arg, "%d %d", &n, &ms) != 2) { Serial.println(F("ERR VIB args")); return; }
    startFx(n, ms);
  }
  else if (!strcmp(cmd, "BUZ")) {
    if (!strcmp(arg, "ERR")) startFx(1, 400);
    else if (!strcmp(arg, "LVUP")) startFx(4, 60);
    else startFx(1, 60);
  }
  else if (!strcmp(cmd, "OFF")) {
    setWand(W_OFF); fxLeft = 0; fxOn = false; digitalWrite(PIN_FX, LOW);
  }
  else { Serial.print(F("ERR unknown ")); Serial.println(cmd); return; }
  Serial.print(F("OK ")); Serial.println(cmd);
}

void pollSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') { line[lineLen] = 0; if (lineLen) handleCommand(line); lineLen = 0; }
    else if (lineLen < sizeof(line) - 1) line[lineLen++] = c;
  }
}

void setup() {
  Serial.begin(9600);
  pinMode(PIN_BTN1, INPUT_PULLUP); pinMode(PIN_BTN2, INPUT_PULLUP);
  pinMode(PIN_RED, OUTPUT); pinMode(PIN_GREEN, OUTPUT); pinMode(PIN_YELLOW, OUTPUT);
  pinMode(PIN_FX, OUTPUT);
  setWand(W_IDLE);              // 켜지면 노랑 LED (완성본 파랑)
  Serial.println(F("READY"));
}

void loop() {
  pollSerial(); pollButtons(); pollSensors(); updateWand(); updateFx();
}
