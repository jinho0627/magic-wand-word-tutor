/*
 * 제스처 마법봉 - 책상 Arduino Uno 펌웨어 [완성본: 부품 모두 도착 후]
 *
 *  입력  버튼1 택트 스위치 모듈 D2  (마법봉, 누르는 동안 글자 입력)
 *        버튼2 택트 스위치     D4  (책상, D4–GND. 짧게 = 제출 / 길게 = 예비 지우기, 기본 지우기는 좌우 흔들기 DEL)
 *        TEMT6000 OUT          A0  (조도 0~1023, 없으면 USE_LIGHT 0)
 *  출력  봉 끝 RGB LED         R D6 / G D5 / B D3 (PWM)  ← 마법봉 상태 표시
 *        책상 초록 LED         D9  (220Ω)  ← 정답
 *        책상 빨강 LED         D10 (220Ω)  ← 오답: 부저·진동과 함께
 *        진동모터 IN           D7   (마법봉, 오답일 때만)
 *        부저 GEC05S           D13 -> 1kΩ -> NPN 베이스
 *        LCD1602 I2C           SDA(A4) / SCL(A5)
 *
 *  봉 끝 RGB 색 (상태마다 다름)
 *    IDLE  켜짐·대기    분홍
 *    DRAW  글자 입력 중 노랑 (R+G)
 *    SEND  제출·판정 중 보라 (R+B, 판정 결과가 올 때까지)
 *    WRONG 틀림         빨강 (2초 후 IDLE)
 *    RIGHT 맞음         초록 (2초 후 IDLE)
 *
 *  밝기: 봉 끝 RGB 와 책상 LED 는 모두 조도(A0)에 따라 자동 조절 (밝은 방 = 최대, 어두울수록 어둡게, 최저 MIN_BRIGHT_PCT%)
 *        LCD 백라이트는 항상 최대(켜짐). 부저(D13)·진동(D7)은 PWM 핀이 아니라 세기 조절 없이 켜고 끄기만 한다
 *
 *  Jetson <-> Uno : USB Serial 9600, 줄 단위 텍스트 프로토콜
 *   Uno -> Jetson
 *     READY / EVT B1 1|0 / EVT B2 1|0 / SEN <light|-1> / OK <CMD> / ERR <내용>
 *   Jetson -> Uno
 *     WAND <IDLE|DRAW|SEND|WRONG|RIGHT> [밝기 0~255]   봉 끝 RGB 상태
 *     DESK <RIGHT|WRONG|OFF>        책상 LED 2초 (RIGHT=초록, WRONG=빨강. 부저·진동은 BUZ ERR, VIB 로 같이 보냄)
 *     LCD <row 0|1> <text> / LCDCLR LCD (16자, 영문만)
 *     BUZ <ERR|BEEP|LVUP>           부저
 *     VIB <n> <ms>                  진동 n회
 *     RGB <r> <g> <b>               봉 끝 RGB 직접 지정 (점검용)
 *     PING / OFF
 *
 *  필요한 라이브러리: LiquidCrystal I2C (Frank de Brabander)
 */
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

// ---------------- 설정 ----------------
#define USE_LIGHT        1      // TEMT6000 이 없으면 0 (light=-1 전송)
#define LCD_ADDR         0x27   // 안 보이면 0x3F 로 변경
#define RGB_COMMON_ANODE 0      // 공통 양극(+) RGB 모듈이면 1
#define BTN_ACTIVE_HIGH  1      // 버튼 모듈이 누를 때 LOW 를 내면 0 (키트 택트 스위치는 0)
#define BTN2_ACTIVE_HIGH 0      // 버튼2 = 택트 스위치 (D4–GND, 누르면 LOW)
#define BTN1_AUTO_POLARITY 1    // 1: 부팅할 때 버튼1(3핀 모듈)의 평소 레벨을 읽어 눌림 방향을 자동으로 정함
                                //    (부팅 중에는 버튼1 을 누르지 말 것). 0 이면 BTN_ACTIVE_HIGH 를 그대로 씀
#define DEBOUNCE_MS      30     // 버튼 튐 방지 (30ms 동안 같은 값이어야 인정)
#define SENSOR_PERIOD_MS 500
#define LIGHT_FULL       300    // 조도가 이 값 이상이면 LED 최대 밝기 (실내 약 245 → 약 85%)
#define MIN_BRIGHT_PCT   25     // 아주 어두울 때 LED 밝기 하한 (%)
#define RESULT_HOLD_MS   2000   // 맞음/틀림 표시 시간
#define BUZ_ACTIVE_LOW   1      // 부저가 LOW 일 때 울리면 1 (평소 HIGH 로 둬서 조용하게)
#define BUZ_IDLE         (BUZ_ACTIVE_LOW ? HIGH : LOW)

// ---------------- 핀 ----------------
const uint8_t PIN_BTN1 = 2, PIN_BTN2 = 4;
const uint8_t PIN_R = 6, PIN_G = 5, PIN_B = 3;
const uint8_t PIN_DESK_GREEN = 9, PIN_DESK_RED = 10;
const uint8_t PIN_VIB = 7;
const uint8_t PIN_BUZ = 13;
const uint8_t PIN_LIGHT = A0;

LiquidCrystal_I2C lcd(LCD_ADDR, 16, 2);

// ---------------- 버튼 ----------------
struct Button { uint8_t pin; const char* name; bool stable; bool lastRaw; unsigned long changedAt; };
Button btns[2] = { {PIN_BTN1, "B1", false, false, 0}, {PIN_BTN2, "B2", false, false, 0} };

bool btn1ActiveHigh = BTN_ACTIVE_HIGH;   // BTN1_AUTO_POLARITY 면 setup() 에서 다시 정함

bool readPressed(uint8_t pin) {
  bool v = digitalRead(pin);
  bool hi = (pin == PIN_BTN2) ? BTN2_ACTIVE_HIGH : btn1ActiveHigh;
  return hi ? v : !v;
}

void pollButtons() {
  unsigned long now = millis();
  for (auto &b : btns) {
    bool raw = readPressed(b.pin);
    if (raw != b.lastRaw) { b.lastRaw = raw; b.changedAt = now; }
    if (raw != b.stable && now - b.changedAt >= DEBOUNCE_MS) {
      b.stable = raw;
      Serial.print(F("EVT ")); Serial.print(b.name); Serial.print(' '); Serial.println(raw ? 1 : 0);
    }
  }
}

// ---------------- 조도 → 밝기 비율 ----------------
int lightNow = -1;                       // 최근 조도 (-1 = 센서 없음 → 최대 밝기)
uint8_t lightPct() {
  if (lightNow < 0) return 100;
  return map(constrain(lightNow, 0, LIGHT_FULL), 0, LIGHT_FULL, MIN_BRIGHT_PCT, 100);
}
uint8_t dim(uint8_t v) { return (uint16_t)v * lightPct() / 100; }

// ---------------- 봉 끝 RGB 상태 ----------------
enum WandState { W_OFF, W_IDLE, W_DRAW, W_SEND, W_WRONG, W_RIGHT };
WandState wand = W_OFF;
uint8_t wandBright = 255;
unsigned long wandSince = 0;

void writeRgb(uint8_t r, uint8_t g, uint8_t b) {
#if RGB_COMMON_ANODE
  r = 255 - r; g = 255 - g; b = 255 - b;
#endif
  analogWrite(PIN_R, r); analogWrite(PIN_G, g); analogWrite(PIN_B, b);
}

uint8_t sc(uint8_t v) { return dim((uint16_t)v * wandBright / 255); }   // Jetson 밝기(set_feedback) × 조도 비율

void setWand(int s) { wand = (WandState)s; wandSince = millis(); }   // int 인자: Arduino 자동 프로토타입 오류 방지

void updateWand() {
  unsigned long t = millis() - wandSince;
  switch (wand) {
    case W_OFF:   writeRgb(0, 0, 0); break;
    case W_IDLE:  writeRgb(sc(255), sc(20), sc(110)); break;      // 분홍
    case W_DRAW:  writeRgb(sc(255), sc(255), 0); break;           // 노랑
    case W_SEND:  writeRgb(sc(255), 0, sc(255)); break;           // 보라
    case W_WRONG: writeRgb(sc(255), 0, 0); if (t > RESULT_HOLD_MS) setWand(W_IDLE); break;  // 빨강
    case W_RIGHT: writeRgb(0, sc(255), 0); if (t > RESULT_HOLD_MS) setWand(W_IDLE); break;  // 초록
  }
}

// ---------------- 책상 LED ----------------
unsigned long deskUntil = 0; uint8_t deskG = 0, deskR = 0;
void desk(uint8_t green, uint8_t red, unsigned long ms) {
  deskG = green; deskR = red;
  deskUntil = ms ? millis() + ms : 0;
}
void updateDesk() {
  if (deskUntil && (long)(millis() - deskUntil) >= 0) desk(0, 0, 0);
  analogWrite(PIN_DESK_GREEN, dim(deskG)); analogWrite(PIN_DESK_RED, dim(deskR));   // 조도에 따라 밝기 조절
}

// ---------------- 진동 ----------------
int vibLeft = 0; unsigned int vibMs = 0; bool vibOn = false; unsigned long vibNext = 0;
void updateVib() {
  if (vibLeft <= 0 && !vibOn) return;
  unsigned long now = millis();
  if ((long)(now - vibNext) < 0) return;
  if (vibOn) { digitalWrite(PIN_VIB, LOW); vibOn = false; vibLeft--; }
  else if (vibLeft > 0) { digitalWrite(PIN_VIB, HIGH); vibOn = true; }
  vibNext = now + vibMs;
}

// ---------------- 부저 (tone 은 Timer2 → 재생 중 D3(파랑) PWM 이 잠깐 멈춤) ----------------
const int MEL_ERR[]  = {392, 250, 262, 350, 0};
const int MEL_BEEP[] = {1760, 80, 0};
const int MEL_LVUP[] = {784, 100, 988, 100, 1175, 100, 1568, 250, 0};
const int* mel = nullptr; int melIdx = 0; unsigned long melNext = 0;
void startMelody(const int* m) { mel = m; melIdx = 0; melNext = millis(); }
void updateMelody() {
  if (!mel) return;
  unsigned long now = millis();
  if ((long)(now - melNext) < 0) return;
  if (mel[melIdx] == 0) { noTone(PIN_BUZ); digitalWrite(PIN_BUZ, BUZ_IDLE); mel = nullptr; return; }
  tone(PIN_BUZ, mel[melIdx], mel[melIdx + 1]);
  melNext = now + mel[melIdx + 1] + 30;
  melIdx += 2;
}

// ---------------- 조도 ----------------
unsigned long sensorNext = 0;
void pollSensors() {
  unsigned long now = millis();
  if ((long)(now - sensorNext) < 0) return;
  sensorNext = now + SENSOR_PERIOD_MS;
#if USE_LIGHT
  long sum = 0; for (int i = 0; i < 4; i++) sum += analogRead(PIN_LIGHT);
  int light = sum / 4;
  lightNow = light;
#else
  int light = -1;
#endif
  Serial.print(F("SEN ")); Serial.println(light);
}

// ---------------- 명령 ----------------
char line[48]; uint8_t lineLen = 0;

void lcdPrintRow(int row, const char* text) {
  char buf[17]; uint8_t i = 0;
  for (; i < 16 && text[i]; i++) buf[i] = text[i];
  for (; i < 16; i++) buf[i] = ' ';
  buf[16] = 0;
  lcd.setCursor(0, row); lcd.print(buf);
}

void handleCommand(char* cmd) {
  char* sp = strchr(cmd, ' ');
  char* arg = sp ? sp + 1 : cmd + strlen(cmd);
  if (sp) *sp = 0;
  int r, g, b, n, ms;

  if (!strcmp(cmd, "PING")) { }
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
  else if (!strcmp(cmd, "DESK")) {
    if (!strcmp(arg, "RIGHT")) desk(255, 0, RESULT_HOLD_MS);
    else if (!strcmp(arg, "WRONG")) desk(0, 255, RESULT_HOLD_MS);
    else desk(0, 0, 0);
  }
  else if (!strcmp(cmd, "LCD")) {
    int row = atoi(arg);
    char* text = strchr(arg, ' ');
    lcdPrintRow(row ? 1 : 0, text ? text + 1 : "");
  }
  else if (!strcmp(cmd, "LCDCLR")) lcd.clear();
  else if (!strcmp(cmd, "RGB")) {
    if (sscanf(arg, "%d %d %d", &r, &g, &b) != 3) { Serial.println(F("ERR RGB args")); return; }
    wand = W_OFF; analogWrite(PIN_R, 0);   // 상태 표시 중지 후 직접 색
    writeRgb(constrain(r, 0, 255), constrain(g, 0, 255), constrain(b, 0, 255));
    Serial.println(F("OK RGB")); return;
  }
  else if (!strcmp(cmd, "BUZ")) {
    if (!strcmp(arg, "ERR")) startMelody(MEL_ERR);
    else if (!strcmp(arg, "LVUP")) startMelody(MEL_LVUP);
    else startMelody(MEL_BEEP);
  }
  else if (!strcmp(cmd, "VIB")) {
    if (sscanf(arg, "%d %d", &n, &ms) != 2) { Serial.println(F("ERR VIB args")); return; }
    vibLeft = constrain(n, 1, 10); vibMs = constrain(ms, 50, 1500); vibOn = false; vibNext = millis();
  }
  else if (!strcmp(cmd, "OFF")) {
    setWand(W_OFF); desk(0, 0, 0);
    vibLeft = 0; vibOn = false; digitalWrite(PIN_VIB, LOW);
    mel = nullptr; noTone(PIN_BUZ); digitalWrite(PIN_BUZ, BUZ_IDLE);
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
  pinMode(PIN_BTN1, BTN_ACTIVE_HIGH ? INPUT : INPUT_PULLUP);
#if BTN1_AUTO_POLARITY
  // 버튼1 모듈을 안 누른 상태의 레벨을 0.1초 동안 20번 읽는다.
  // 평소 LOW  -> 누르면 HIGH (active-high)
  // 평소 HIGH -> 누르면 LOW  (active-low, 모듈 안에 풀업이 있는 흔한 버튼 모듈)
  delay(50);
  int highs = 0;
  for (int i = 0; i < 20; i++) { highs += digitalRead(PIN_BTN1); delay(5); }
  btn1ActiveHigh = (highs < 10);
  Serial.print(F("INFO B1 idle="));
  if (highs >= 18) Serial.println(F("HIGH -> active-low"));
  else if (highs <= 2) Serial.println(F("LOW -> active-high"));
  else { Serial.print(highs); Serial.println(F("/20 FLOATING? add 10k D2-GND")); }
#endif
  pinMode(PIN_BTN2, BTN2_ACTIVE_HIGH ? INPUT : INPUT_PULLUP);
  pinMode(PIN_R, OUTPUT); pinMode(PIN_G, OUTPUT); pinMode(PIN_B, OUTPUT);
  pinMode(PIN_DESK_GREEN, OUTPUT); pinMode(PIN_DESK_RED, OUTPUT);
  pinMode(PIN_VIB, OUTPUT); pinMode(PIN_BUZ, OUTPUT); digitalWrite(PIN_BUZ, BUZ_IDLE);
  lcd.init(); lcd.backlight();
  lcdPrintRow(0, "Magic Wand");
  lcdPrintRow(1, "Waiting Jetson..");
  setWand(W_IDLE);                 // 켜지면 분홍
  Serial.println(F("READY"));
}

void loop() {
  pollSerial(); pollButtons(); pollSensors();
  updateWand(); updateDesk(); updateVib(); updateMelody();
}
