/*
 * 제스처 마법봉 - Nano 33 BLE Rev2 IMU 스트리머
 * 핀 연결 없음. 스펀지째 봉 끝에 부착, USB 로 Jetson 에 연결(전원 겸용).
 *
 * 출력 (USB Serial, 115200):
 *   IMU <ms> <ax> <ay> <az> <gx> <gy> <gz>
 *   가속도 단위 g, 자이로 단위 deg/s, 약 100Hz
 * Jetson 은 수신 시각으로 버퍼링하고, Uno 의 버튼1 누름~뗌 구간을 잘라 제스처 1개로 사용.
 * 내장 LED: 스트리밍 중 깜빡임 (동작 확인용)
 *
 * 필요한 라이브러리: Arduino_BMI270_BMM150 (Rev2 용. Rev1 이면 Arduino_LSM9DS1)
 */
#include "Arduino_BMI270_BMM150.h"

const unsigned long PERIOD_US = 10000;   // 100Hz
unsigned long nextUs = 0, ledToggle = 0;
float ax, ay, az, gx, gy, gz;

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  unsigned long t0 = millis();
  while (!Serial && millis() - t0 < 3000) {}
  if (!IMU.begin()) {
    while (1) { Serial.println("ERR IMU"); digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN)); delay(500); }
  }
  Serial.println("READY NANO");
}

void loop() {
  unsigned long now = micros();
  if ((long)(now - nextUs) < 0) return;
  nextUs = now + PERIOD_US;

  if (IMU.accelerationAvailable()) IMU.readAcceleration(ax, ay, az);
  if (IMU.gyroscopeAvailable())    IMU.readGyroscope(gx, gy, gz);

  Serial.print("IMU "); Serial.print(millis());
  Serial.print(' '); Serial.print(ax, 3); Serial.print(' '); Serial.print(ay, 3); Serial.print(' '); Serial.print(az, 3);
  Serial.print(' '); Serial.print(gx, 2); Serial.print(' '); Serial.print(gy, 2); Serial.print(' '); Serial.println(gz, 2);

  if (millis() - ledToggle > 250) { ledToggle = millis(); digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN)); }
}
