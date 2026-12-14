# 제스처 마법봉 영어 단어 학습 에이전트

마법봉으로 허공에 영어 글자를 그리면, Jetson 위의 **제스처 인식 1D-CNN(전문가 모델)** 이 글자를 알아보고
**파인튜닝한 LLM 선생님(llama.cpp)** 이 함수 호출로 칭찬·힌트·다시 그리기·난이도·피드백 방식을 정하는 온디바이스 학습 도구.

- 시연 영상: [docs/demo.mp4](docs/demo.mp4) (68초, 1080p. 브라우저에서 재생되지 않으면 내려받아 보세요)

```
마법봉 Nano 33 BLE Rev2 ──USB②── IMU 100Hz ─┐
                                              ├─ Jetson: 버튼1 구간 IMU 자르기 → 1D-CNN(ONNX/TensorRT) → 글자+확신도
책상 Uno ──USB①── 버튼·조도 이벤트 ───────────┘          ↓
        ◀── LCD / RGB / 책상 LED / 부저 / 진동 명령 ◀── LLM(llama-server) 함수 호출 → 검증 → 실행 → 보고
```

## 1. 시스템 구성

### 1.1 Jetson
- Jetson Orin Nano / JetPack 6.2 (L4T R36.4.7), TensorRT 10.3, Python 3.10
- 네트워크 없이 동작: LLM(llama-server)과 제스처 모델 모두 Jetson 안에서 추론

### 1.2 LLM 오케스트레이터와 전문가 모델
| 구성 | 역할 |
|---|---|
| 전문가 모델: 제스처 1D-CNN | 버튼1 을 누른 동안의 IMU 6축 데이터 → 글자 + 확신도. ONNX → TensorRT(FP32/FP16/INT8) |
| LLM 선생님: Qwen3-1.7B (GGUF q8_0) + LoRA 어댑터 (GGUF f16) | 판정 상황(입력 글자, 확신도, 정답 여부, 시도 횟수, 연속 정답/오답, 레벨, 조도)을 받아 아래 함수 중 무엇을 부를지 결정 |
| 검증기 `teacher/tools.py` | LLM 이 낸 함수 이름·인자 타입·범위·상황을 실행 전에 검사, 틀리면 실행하지 않고 `[거부]` 로 기록 |
| 규칙 `teacher/rules.py` | 데이터셋 정답 라벨, LLM 실패 시 대체, 성능 비교 기준선 |

### 1.3 LLM 에 제공하는 함수 (6개)
| 함수 | 동작 | 기준 규칙 |
|---|---|---|
| `praise(message)` | LCD 칭찬 + 봉 끝 초록 + 책상 초록 LED + 진동 1번 | 정답 |
| `next_word()` | 다음 단어 | 정답, 확신도 모두 0.6 이상 |
| `set_difficulty(level)` | 레벨 변경 + 새 단어 (LCD 표시) | 연속 3번 정답 ↑ / 4번째 오답 ↓ |
| `request_redraw(letter_index, reason)` | 해당 글자만 다시 입력 | 첫 오답 / 정답이지만 확신도 낮은 글자 |
| `give_hint(letter_index, style)` | LCD 힌트 (shape: 모양, reveal: 정답) | 같은 단어 2·3번째 오답 |
| `set_feedback(led_brightness, sound)` | 봉 끝 RGB 기본 밝기 | 조도 100 미만 = 60, 이상 또는 센서 없음 = 255 (바뀔 때만). `sound` 는 학습 데이터 호환용으로 남겨 두었고, 현재 진동은 맞든 틀리든 항상, 부저는 오답이면서 밝을 때(조도 100 이상 또는 센서 없음)만 |

글자 입력 중(`letter` 이벤트)에는 LLM 을 부르지 않으며, 이 "호출 불필요" 사례도 데이터셋에 포함된다.
판정에 유효한 호출이 하나도 없으면 규칙으로 대체(`source=rules-fallback`)한다.

### 1.4 센서·액추에이터와 핀 연결 (완성 브레드보드 배선도)
![완성 배선도](docs/wiring_final.png)

> 긴 브레드보드는 전원줄(+/−)이 가운데(29↔32열)에서 끊겨 있어 점퍼로 이어야 한다. 마법봉 묶음선은 10가닥(신호 D2·D3·D5·D6·D7, VCC 2, GND 3) + Nano USB. 버튼2 는 책상 브레드보드에 있다.

| 부품 | 종류 | Uno 핀 | 비고 |
|---|---|---|---|
| Nano 33 BLE Rev2 IMU(BMI270) | 센서 | 핀 연결 없음 | 봉 끝에 부착, USB 로 Jetson 연결 (IMU 전용) |
| 버튼1 택트 스위치 모듈 OUT | 센서 | D2 | 누르는 동안 글자 그리기. 선이 길어 잡음이 들어오므로 D2–GND 사이 10kΩ 풀다운 저항, D2 선은 GND 선과 꼬아 RGB·진동 선과 떨어뜨림 |
| 버튼2 택트 스위치 (D4–GND, `BTN2_ACTIVE_HIGH 0`) | 센서 | D4 | 짧게 = 정답 판정, 0.8초 이상 = 마지막 글자 지우기 (예비) |
| TEMT6000 조도 | 센서 | A0 | 어두움 기준 100 (실내 실측 약 245). 없으면 `uno_desk.ino` 의 `USE_LIGHT 0` |
| 봉 끝 RGB LED | 액추에이터 | R D6 · G D5 · B D3 | 마법봉 상태색 (아래 표) |
| 진동모터 ELB060416 IN | 액추에이터 | D7 | 마법봉 진동: 정답 1번, 오답 2번 (조도와 상관없이 항상) |
| 책상 초록 LED (220Ω) | 액추에이터 | D9 | 정답: 2초 (밝기는 조도에 따라) |
| 책상 빨강 LED (220Ω) | 액추에이터 | D10 | 오답: 진동(+밝을 때 부저)과 함께 2초 |
| 부저 GEC05S | 액추에이터 | D13 → 1kΩ → NPN B | 오답 소리 (조도 100 미만 어두울 때는 안 울림) |
| LCD1602 I2C | 액추에이터 | SDA A4 · SCL A5 | 주소 0x27 (안 되면 0x3F) |

### 1.5 사용 흐름
1. LCD 첫 줄에 **단어의 영어 뜻**이 문제로 나오고, 둘째 줄에 레벨과 빈칸이 나온다. 정답 단어는 보여 주지 않는다
   ```
   Opposite of down
   L1 ___
   ```
   문제 목록(단어 + 16자 이내 뜻)은 `jetson/game/words.py`, 점검은 `python -m game.words`
2. 버튼1 을 누른 채 글자 하나를 공중에 그리고 떼면 제스처 모델이 인식해 빈칸을 채운다. 다음 글자도 같은 방법
3. 잘못 그렸으면 버튼1 을 누른 채 좌우로 흔들면 직전 글자가 지워진다
4. 다 채우면 버튼2 를 짧게 눌러 제출 → LLM 이 칭찬·다시 그리기·힌트·난이도 변경을 결정
5. 틀리면 커서(`?`)가 틀린 글자 중 맨 앞 글자로 이동하고, 다음에 그린 글자가 그 자리를 바꾼다
6. 4번 틀려 넘어가면 LCD 에 정답(`Answer: TOP`)을 보여 주고 다음 문제로 간다
7. 둘째 줄 안내 문구(`T95%`, `Great job!`, 힌트 등)는 2.5초 뒤 입력 칸 표시로 돌아간다

봉 끝 RGB 상태색

| 상태 | 완성본 RGB (`uno_desk`) | 부품 도착 전 LED 3개 (`uno_kit`) | 언제 |
|---|---|---|---|
| 켜짐·대기 | 분홍 | 노랑 | 시작, 글자 입력 후, 결과 표시 2초 후 |
| 글자 입력 중 | 노랑 (R+G) | 빨강+초록 | 버튼1 누르는 동안 |
| 제출·판정 중 | 보라 (R+B) | 빨강+노랑 | 버튼2 를 누른 뒤 LLM 판단까지 |
| 틀림 | 빨강 | 빨강 깜빡임 | 오답 (책상 빨강 LED + 마법봉 진동, 밝을 때만 부저도) |
| 맞음 | 초록 | 초록 | 정답 (책상 초록 LED 같이) |

밝기: 봉 끝 RGB·책상 LED 는 조도에 따라 Uno 가 자동 조절한다 (조도 300 이상 = 최대, 어두울수록 어둡게, 최저 25%). 봉 끝 RGB 는 여기에 `set_feedback` 밝기가 곱해진다. LCD 백라이트는 항상 켜짐(최대). 부저·진동은 PWM 핀이 아니라 세기 조절 없이 켜고 끄기만 한다. 진동은 조도와 상관없이 맞든 틀리든 항상 울린다 (정답 1번, 오답 2번). 부저는 어두우면(조도 100 미만) 울리지 않는다.

## 2. 디렉터리 구조
| 경로 | 내용 |
|---|---|
| `arduino/uno_desk/uno_desk.ino` | 책상 Uno 펌웨어: 버튼 디바운스, 조도 전송(`USE_LIGHT`), LCD·봉 끝 RGB 상태색·책상 LED·부저·진동 명령 처리 (논블로킹) |
| `arduino/uno_kit/uno_kit.ino` | 부품 도착 전 기본 키트용 Uno 펌웨어 (같은 프로토콜, LED 3개·내장 LED로 대체, 조도 없음) |
| `arduino/nano_imu/nano_imu.ino` | Nano 33 BLE Rev2 IMU(BMI270) 6축 100Hz USB 스트리밍 |
| `jetson/main.py` | 메인 Perceive-Plan-Act-Report 루프, 지우기, 로그 |
| `jetson/config.py` | 포트, 글자 목록, 임계값(확신도·조도), LLM 주소 등 모든 설정 |
| `jetson/hw/serial_link.py` | Uno/Nano Serial 수신 스레드, 포트 자동 판별, IMU 링버퍼, 시뮬레이터 |
| `jetson/gesture/` | 데이터 수집 `collect.py`, 학습·혼동행렬·ONNX `train.py`, INT8 PTQ `quantize_int8.py`, TensorRT 빌드·지연시간 `build_trt.sh`, 정밀도별 비교 `benchmark.py`, 런타임 `recognizer.py` |
| `jetson/game/` | 단어 목록 `words.py`, 게임 상태(시도·연속 정답/오답·레벨) `state.py` |
| `jetson/teacher/tools.py` | LLM 함수 6개 정의 + **실행 전 검증**(이름·타입·범위·상황) |
| `jetson/teacher/rules.py` | 기획안 3.3 판단 규칙 → 데이터셋 라벨 / LLM 실패 시 대체 / 기준선 |
| `jetson/teacher/llm_client.py` | llama-server 호출, tool_calls 파싱, 보고 라운드 |
| `jetson/teacher/executor.py` | 함수 → Uno 명령. 밝음/어두움 피드백 조합 |
| `finetune/make_dataset.py` | 상황→함수 호출 데이터 1500건 생성(8:2), 팀 검토용 `review.csv` |
| `finetune/data/` | 데이터셋 `train.jsonl`(1200건), `test.jsonl`(300건), 검토표 `review.csv` |
| `finetune/finetune_colab.ipynb` | Colab LoRA 파인튜닝, 튜닝 전/후 평가, LoRA 어댑터 GGUF 변환 |
| `finetune/eval_fc.py`, `fc_metrics.py` | Jetson 에서 기본/튜닝 모델 함수 호출 정확도·지연·tok/s 비교 |
| `scripts/start_llama_server.sh` | llama-server 실행 (`--jinja` 필수) |
| `docs/` | 배선도 그림 (완성본, 부품 도착 전 키트) |

TensorRT 엔진·GGUF(용량·장비 의존)와 실행 로그(`jetson/logs/`)는 repo 에 넣지 않고
아래 스크립트로 다시 만든다.

## 3. 전문가 모델 준비 (제스처 1D-CNN)
제스처 데이터를 모은 뒤 아래 순서로 모델을 만든다. 학습이 끝나면 작은 `gesture_fp32.onnx`·`gesture_int8_qdq.onnx`·`gesture_meta.json` 은 repo 에 커밋해 둔다 (Nano 33 BLE 가 Jetson 에 연결돼 있어야 함).
```bash
cd jetson
python -m gesture.collect --person kim --reps 40     # 팀원마다 실행. 글자 8개 + 좌우 흔들기(DEL). 버튼2 = 직전 샘플 삭제
python -m gesture.train --val-person kim             # 사람별 분리 검증, 혼동행렬 → logs/gesture_confusion.csv, ONNX 변환
python -m gesture.quantize_int8                      # INT8 PTQ (QDQ ONNX)
sudo nvpmodel -m 0 && sudo jetson_clocks             # 측정 전 클럭 고정
bash gesture/build_trt.sh                            # trtexec 로 FP32/FP16/INT8 TensorRT 엔진 빌드 + 지연시간
```
결과물: `jetson/models/gesture_fp32.onnx`, `gesture_meta.json`, `gesture_int8_qdq.onnx`, `gesture_*.engine`

## 4. LLM Fine-tuning (Colab)
- 노트북: [`finetune/finetune_colab.ipynb`](finetune/finetune_colab.ipynb)
  [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jinho0627/magic-wand-word-tutor/blob/main/finetune/finetune_colab.ipynb)
- 데이터셋: `finetune/data/train.jsonl`(1200건), `test.jsonl`(300건). 한 줄 = 한 사례
- LLM 입력에는 원래 값과 함께 Python 이 미리 계산한 `analysis`(낮은 확신도 글자 위치, 첫 오답 위치, 밝음/어두움/센서 없음, 피드백 설정 일치 여부, 레벨업·레벨다운 가능 여부)가 들어간다.
  1차 튜닝(700건)에서 숫자 비교가 필요한 판단(확신도 < 0.6, 조도 < 300, 연속 정답 + 1 ≥ 3)만 틀려 함수 이름 정확도가 63.6% 였기 때문 (`teacher/prompt.py`)
  `{"id", "ctx": 판정 상황 JSON, "expected": 정답 함수 호출 목록, "messages": system/user/assistant(tool_calls)/tool/assistant(보고) 대화}`
- 데이터셋 다시 만들기: `python finetune/make_dataset.py --n 1500` → `review.csv` 를 팀원이 전수 검토(`ok(O/X)`, `memo` 열).
  규칙이 바뀌면 `jetson/teacher/rules.py` 수정 후 재생성

실행 순서
1. Colab 에서 노트북을 열고 런타임을 GPU(T4 이상)로 변경
2. 왼쪽 파일 패널에 `train.jsonl`, `test.jsonl`, `fc_metrics.py` 업로드 → 전체 실행
3. 튜닝 전/후 비교표(`colab_eval.json`)와 `magicwand-teacher-lora-f16.gguf`(LoRA 어댑터, 약 35MB) 다운로드
4. Jetson 으로 전송: `scp magicwand-teacher-lora-f16.gguf <user>@<jetson-ip>:~/magic_wand/jetson/models/`
   기본 모델 `Qwen3-1.7B-Q8_0.gguf`(Hugging Face `Qwen/Qwen3-1.7B-GGUF`)도 같은 폴더에 둔다

> 처음에는 LoRA 를 기본 모델에 병합한 뒤 q8_0 으로 변환했는데, Jetson 평가 점수가 튜닝 전과 소수점까지 같았다. LoRA 가 바꾼 작은 값이 8비트 양자화 오차에 묻힌 것으로 보고, 어댑터를 따로 f16 GGUF 로 저장해 실행 시 `--lora` 로 얹는 방식으로 바꿨다.

## 5. Jetson 환경 설치
```bash
git clone https://github.com/jinho0627/magic-wand-word-tutor ~/magic_wand && cd ~/magic_wand
sudo usermod -aG dialout $USER     # 시리얼 권한 (재로그인)
pip install -r requirements-jetson.txt
# onnxruntime-gpu: JetPack 버전에 맞는 휠을 Jetson AI Lab 에서 설치 (TensorRT EP 사용)
# llama.cpp CUDA 빌드
git clone https://github.com/ggml-org/llama.cpp ~/llama.cpp && cd ~/llama.cpp
cmake -B build -DGGML_CUDA=ON && cmake --build build -j --config Release
```
- llama-server 실행: `bash scripts/start_llama_server.sh` (튜닝 모델 = 기본 모델 + `--lora` 어댑터), `... base` (튜닝 전)
  → `--jinja -ngl 99 -c 2048 -fa on -ctk q8_0 -ctv q8_0`. `--jinja` 가 있어야 함수 호출이 동작하고, 8GB 공유 메모리에서 KV 캐시 할당 실패를 피하려고 컨텍스트 2048·KV 8비트를 쓴다
- 모델 파일 위치: LLM GGUF(기본 모델, LoRA 어댑터)와 제스처 ONNX/엔진 모두 `jetson/models/`

### Arduino 업로드
1. Arduino IDE 라이브러리 관리자에서 설치: **LiquidCrystal I2C** (Frank de Brabander), **Arduino_BMI270_BMM150**
2. 보드 매니저: Uno 는 `Arduino AVR Boards`, Nano 는 `Arduino Mbed OS Nano Boards`
3. `uno_desk.ino` 맨 위 설정 확인
   - `RGB_COMMON_ANODE` 공통 양극 RGB 모듈이면 1
   - `BTN_ACTIVE_HIGH` 버튼 모듈이 누를 때 LOW 를 내면 0
4. 업로드 후 시리얼 모니터(9600)에서 `READY`, `SEN 512` 같은 줄이 나오면 정상. `WAND DRAW`, `WAND RIGHT`, `DESK WRONG`, `BUZ ERR`, `VIB 2 200`, `LCD 1 hello` 를 직접 보내 동작 확인.
5. Nano 업로드 후 시리얼 모니터(115200)에서 `IMU ...` 줄이 100Hz 로 나오면 정상.

> 주의: 부저 `tone()` 이 Timer2 를 써서 멜로디 재생 중 D3(RGB 파랑) PWM 이 잠깐 멈춘다. 오답 때는 빨강만 켜지므로 보이는 차이는 없고, 멜로디가 끝나면 자동 복구된다.
> LCD1602 는 한글을 표시하지 못해 LCD 문구는 영어, 한국어 보고는 터미널·로그에 남는다.

## 6. 실행 방법
### 6.1 전체 실행 (시연)
```bash
bash scripts/start_llama_server.sh &   # ① LLM 서버 (튜닝 모델)
cd jetson && python main.py           # ② 메인 앱 (제스처 모델은 앱 안에서 로드). 포트 자동 판별, 안 되면 --uno /dev/ttyACM0 --nano /dev/ttyACM1
```
Wi-Fi 를 끄고 다른 터미널에 `jtop` 을 띄워 온디바이스 추론을 보여 준다. 터미널에 매 판정마다
`[상황] → [호출] → [거부] → [보고] → [시간](LLM ms, 버튼2→피드백 ms, tok/s)` 이 출력되고
`jetson/logs/session_*.jsonl` 에 같은 내용이 남는다.

### 6.2 부품 도착 전 테스트 (기본 키트, 조도센서 없음)
![키트 배선도](docs/wiring_kit.png)

| 부품 | Uno 핀 | 완성본에서 대신하는 것 |
|---|---|---|
| 버튼1 / 버튼2 (택트, 한쪽 GND) | D2 / D4 | 마법봉 버튼1·2 |
| LED 빨강 / 초록 / 노랑 (220Ω) | D6 / D5 / D3 | 봉 끝 RGB LED (빨강 = R, 초록 = G, 노랑 = B 대체) |
| (없음) | | 책상 정답/오답 LED → 없는 것으로 가정 (`DESK` 명령 무시) |
| 보드 내장 LED | D13 | 진동모터·부저 (깜빡임) |
| (없음) | | LCD → 터미널에 `[LCD0] ...` 로 출력 |

1. `arduino/uno_kit/uno_kit.ino` 를 Uno 에 업로드 (추가 라이브러리 필요 없음)
2. `pip install pyserial numpy requests`
3. 실행
   ```bash
   cd jetson
   python main.py --rules --keyboard            # 포트 자동 판별
   python main.py --rules --keyboard --uno COM3 # Windows, 포트 직접 지정
   ```
   - 버튼1 을 눌렀다 떼면 터미널에 그린 글자를 입력한다 (`T`, 확신도까지 주려면 `A 0.4`). 제스처 모델이 생기면 `--keyboard` 를 뺀다.
   - 키보드 모드에서 `-` 를 치면 좌우 흔들기(직전 글자 지우기)로 처리된다.
   - 버튼2 짧게 = 판정, 길게(0.8초) = 지우기.
   - llama-server 를 띄웠다면 `--rules` 를 빼서 LLM 선생님으로 돌린다.
   - 브레드보드 전원줄(+/−)이 가운데에서 끊긴 긴 보드는 양쪽 절반을 점퍼로 이어야 버튼이 동작한다.

## 7. 검증 방법
### 7.1 테스트 시나리오 (하드웨어 없이 시뮬레이션)
```bash
cd jetson
python main.py --sim --rules         # 규칙 선생님
python main.py --sim                 # llama-server 가 떠 있으면 LLM 선생님
```
터미널의 `[문제] Opposite of down  (정답 TOP, level 1)` 줄에 정답이 함께 찍히니 그 단어를 기준으로 입력한다 (아래 예: `TOP`). `d 글자 확신도` = 버튼1 로 글자 하나, `s` = 버튼2 판정, `l 값` = 조도 (`l -1` = 센서 없음).

| 입력 (센서 조건 / 명령) | 전문가 모델 결과 | 기대 함수 호출 | 기대 동작 |
|---|---|---|---|
| `d T 0.94` `d O 0.91` `d P 0.9` → `s` | 정답, 확신도 모두 0.6 이상 | `praise`, `next_word` | LCD 칭찬, 봉 끝 초록, 책상 초록 LED, 다음 단어 |
| `d T 0.94` `d O 0.41` `d P 0.9` → `s` | 정답이지만 2번째 글자 확신도 0.41 | `praise`, `request_redraw(1, low_confidence)` | 칭찬 후 2번째 글자만 다시 그리기 |
| `d T` `d A` `d P` → `s` (첫 시도) | 오답 | `request_redraw(1, wrong_letter)` | 봉 끝 빨강, 책상 빨강 LED + 진동 (+ 밝으면 부저) |
| 같은 단어 2번째 / 3번째 오답 | 오답 | `give_hint(1, shape)` / `give_hint(1, reveal)` | LCD 에 모양 힌트 / 정답 글자 |
| 같은 단어 4번째 오답 | 오답 | `set_difficulty(level-1)` (레벨 1 이면 `next_word`) | 쉬운 단어로 변경 |
| `l 60` 후 판정 | 조도 60 (기준 100 미만) | `set_feedback(60, vibration)` + 판정 호출 | 봉 끝 RGB 어둡게 |
| 연속 3번째 정답 | 정답 | `praise`, `set_difficulty(level+1)` | LCD 에 새 레벨·단어 |
| 글자 하나 입력 (`d X`) | 글자 1개 | 호출 없음 | 봉 끝 노랑 → 분홍 |

### 7.2 LLM 튜닝 전후 비교 (Jetson, 같은 test 셋 300건)
```bash
bash scripts/start_llama_server.sh base &     # listening on 이 뜬 뒤 평가
python finetune/eval_fc.py --tag base
pkill -f llama-server
bash scripts/start_llama_server.sh tuned &
python finetune/eval_fc.py --tag tuned
```
지표: 함수 이름 정확도, 인자 정확도, 호출 불필요 판단 정확도, 평균 응답시간, tok/s → `finetune/results/*.json`. Jetson에서 잰 결과는 `finetune/results/base.json`(튜닝 전), `tuned.json`(튜닝 후)에 있다.
결과 (Jetson, test 300건):

| 모델 | 함수 이름 | 전체 정답(full) | 평균 응답시간 | tok/s |
|---|---|---|---|---|
| 튜닝 전 (Qwen3-1.7B q8_0) | 0.103 | 0.063 | 893 ms | 33.0 |
| 튜닝 후 (+ LoRA 어댑터 f16) | 1.000 | 1.000 | 1561 ms | 25.9 |

튜닝 후에는 모든 지표(함수 이름·인자·호출 불필요 판단·전체)가 1.0 이다. 응답이 느려진 건 LoRA 어댑터를 따로 얹어 계산하기 때문이다.
### 7.4 실제 게임 응답시간과 사용 정확도
시연·시험 로그(`jetson/logs/session_*.jsonl`, 12월 12~13일 21개 세션)에서 LLM 이 판단한 33회 기준이다.

| 항목 | 값 |
|---|---|
| 제스처 모델 추론 (게임 안, 전처리 포함) | 평균 2.41 ms (중앙값 1.08 ms, 119회) |
| LLM 판단 응답 | 평균 2,977 ms (중앙값 3,152 ms, 1,184~4,783 ms) |
| 버튼2 → 피드백 | 평균 3,043 ms (중앙값 3,236 ms, 1,220~4,866 ms) |
| LLM 생성 속도 | 마법봉 사용 17.6 tok/s (30회) / 키보드 입력 25.4 tok/s (3회) |
| 제출한 글자의 위치 일치율 | 81.6% (120/147, 일부러 틀린 시연 포함) |
| 단어 정답률 (첫 시도) | 56% (14/25, 일부러 틀린 시연 포함) |
| LLM 호출 검증 거부 | 0건 (33회 중) |
| LLM 판단이 규칙 정답과 일치 | 100% (33/33) |
| 규칙 대체(rules-fallback) | 17건 / 판정 50회 (모두 llama-server 를 켜지 않은 한 세션) |

버튼2 → 피드백 시간의 약 98% 가 LLM 판단이며, 부르는 함수 수가 1·2·3개일 때 평균 1,872·3,306·4,181 ms 였다.

### 7.3 제스처 모델 정밀도별 지연시간 (FP32 / FP16 / INT8)
```bash
cd jetson
bash gesture/build_trt.sh       # trtexec 지연시간 (엔진별)
python -m gesture.benchmark     # 같은 검증셋으로 정밀도별 정확도·지연 표
```
결과 (Jetson, trtexec 평균 GPU 시간):

| 정밀도 | 평균 GPU 시간 |
|---|---|
| FP32 | 0.113 ms |
| FP16 | 0.106 ms |
| INT8 (QDQ) | 0.128 ms |

모델이 작아(입력 64×6) 세 정밀도 모두 0.1 ms 수준이다. INT8 은 Q/DQ 변환 비용 때문에 오히려 조금 느렸다. 전체 응답시간은 LLM 이 대부분을 차지한다.

정확도 (Jetson onnxruntime, 학습에 쓰지 않은 jinho 데이터 180개, `python -m gesture.benchmark --val-person jinho`):

| 정밀도 | 정확도 | CPU 지연시간 |
|---|---|---|
| FP32 | 0.972 | 0.137 ms |
| INT8 (QDQ) | 0.967 | 0.182 ms |

Jetson 의 onnxruntime 은 CPU 빌드라 게임에서는 CPU FP32 로 인식한다. 모델 파일과 원본 출력은 `jetson/models/` (`gesture_fp32.onnx`, `gesture_int8_qdq.onnx`, `gesture_meta.json`, `gesture_benchmark_jinho.txt`)에 있다.

## 8. 팀원 및 역할
6조 젯슨핑. 기여도는 팀원 세 명이 합의한 값이다 (최종 보고서 13절, 2026-12-13 확인).

| 이름 | 역할 | 기여도(%) |
|---|---|---|
| 유진호 (jinho0627, 팀장) | Jetson 코드 실행·통합, 제스처 1D-CNN 학습과 ONNX·INT8·TensorRT 최적화, Colab LoRA 파인튜닝과 Jetson 배포·평가, 제스처 데이터 180개 수집, 시연 | 33 |
| 이승헌 (moong119) | 책상 Uno·마법봉 회로 배선과 하드웨어 디버깅(버튼 잡음 등), 제스처 데이터 180개 수집, 시연 | 33 |
| 이윤채 (edbsco0416) | 최종 보고서·발표자료 작성, 마법봉 회로 배선 제작, 제스처 데이터 180개 수집, 시연 | 33 |
| AI 도구 (Claude, ChatGPT) | 코드·문서 초안과 디버깅 보조 | 1 |
| 합계 | | 100 |

## 부록 A. 부품 구매 내역
수업에서 디바이스마트로 일괄 구매 (2026-11-26 신청, 부가세 포함). 한도 20,000원.

| 부품 | 수량 | 금액(원) | 쓰임 |
|---|---|---|---|
| 진동모터 모듈 ELB060416 (YwRobot) | 1 | 3,300 | 어두울 때 오답 알림, 다시 그리기 알림 |
| 1602 I2C 캐릭터 LCD (SMG) | 1 | 3,850 | 문제, 입력 칸, 안내 문구 |
| TEMT6000 조도센서 모듈 SEN060103 (YwRobot) | 1 | 3,300 | 주변 밝기 측정 |
| RGB LED 모듈 SZH-EK058 (SMG) | 1 | 770 | 봉 끝 상태색 |
| 부저 GEC05S (GEC) | 2 | 1,584 | 오답 소리 |
| 택트 스위치 모듈 ONE002 (SMG-A) | 1 | 1,760 | 버튼 1 |
| 버튼 스위치 모듈 ELB060671 (YwRobot) | 1 | 1,980 | 버튼 2 |
| 합계 | 8 | 16,544 | |

Jetson Orin Nano, Arduino Uno R3, Nano 33 BLE Rev2, 브레드보드, 점퍼선, LED, 저항, NPN 트랜지스터, 택트 스위치, USB 케이블은 수업 키트와 학교 장비를 썼다.

## 부록 B. 참고문헌
1. 지능형 IoT 통신시스템 강의 자료와 실습 워크북, 기말 프로젝트 안내서 (한성대학교, 2026-2)
2. Qwen3-1.7B 모델 카드: https://huggingface.co/Qwen/Qwen3-1.7B , https://huggingface.co/Qwen/Qwen3-1.7B-GGUF (접속일: 2026-12-13)
3. llama.cpp (llama-server, convert_hf_to_gguf.py, convert_lora_to_gguf.py): https://github.com/ggml-org/llama.cpp (접속일: 2026-12-13)
4. E. J. Hu et al., "LoRA: Low-Rank Adaptation of Large Language Models," arXiv:2106.09685, 2021. https://arxiv.org/abs/2106.09685
5. Hugging Face PEFT, Transformers 문서: https://huggingface.co/docs/peft , https://huggingface.co/docs/transformers (접속일: 2026-12-14)
6. ONNX Runtime 정적 양자화(QDQ), TensorRT Execution Provider: https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html , https://onnxruntime.ai/docs/execution-providers/TensorRT-ExecutionProvider.html (접속일: 2026-12-14)
7. NVIDIA TensorRT 문서 (trtexec): https://docs.nvidia.com/deeplearning/tensorrt/ (접속일: 2026-12-14)
8. LiquidCrystal I2C: https://github.com/johnrickman/LiquidCrystal_I2C , Arduino_BMI270_BMM150: https://github.com/arduino-libraries/Arduino_BMI270_BMM150 (접속일: 2026-12-14)
9. Arduino Nano 33 BLE Rev2 문서: https://docs.arduino.cc/hardware/nano-33-ble-rev2/ (접속일: 2026-12-14)

## 부록 C. 팀이 정하면 바꿀 곳
| 결정 | 수정 위치 |
|---|---|
| 글자 6~8개 | `jetson/config.py` `LETTERS` (바꾸면 제스처 데이터 재수집), 단어는 `game/words.py` |
| 함수 목록·규칙 | `teacher/tools.py`, `teacher/rules.py`, `teacher/prompt.py` → `make_dataset.py` 재실행 |
| 지우기 방식 | 버튼1 누른 채 좌우로 흔들기 = 직전 글자 지우기 (제스처 모델의 `DEL` 클래스, `config.ERASE_GESTURE`). 버튼2 길게는 예비 |
| 버튼 튐 | 펌웨어 `DEBOUNCE_MS 30` + Jetson 에서 0.05초 미만 버튼1 눌림 무시 (`config.MIN_PRESS_SEC`) |
| 단어 길이 | LCD 16칸에 맞춰 최대 6글자 (`config.MAX_WORD_LEN`), 단어 목록은 `game/words.py` |
