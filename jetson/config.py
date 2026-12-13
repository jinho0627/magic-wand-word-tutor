"""전체 설정값. 팀 확정 사항(글자 목록, 함수 목록, 임계값)은 여기만 바꾸면 된다."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"
MODEL_DIR = ROOT / "models"

# ---- Serial (Jetson USB) ----
UNO_PORT = "/dev/ttyACM0"      # ls /dev/ttyACM* 로 확인. 순서가 바뀌면 자동 판별(READY 문자열)함
NANO_PORT = "/dev/ttyACM1"
UNO_BAUD = 9600
NANO_BAUD = 115200

# ---- 글자 / 제스처 모델 (보완 ②) ----
LETTERS = ["A", "E", "L", "N", "O", "P", "S", "T"]   # 팀 확정 후 수정. 바꾸면 데이터 재수집
ERASE_GESTURE = "DEL"   # 좌우로 흔들기 = 직전 글자 지우기 (제스처 모델의 9번째 클래스)
GESTURE_CLASSES = LETTERS + [ERASE_GESTURE]
MAX_WORD_LEN = 6        # LCD 16칸 첫 줄 "L1 WORD ____" 에 들어가는 최대 단어 길이
SEQ_LEN = 64            # 제스처 하나를 64 스텝으로 리샘플
N_CH = 6                # ax ay az gx gy gz
MIN_SAMPLES = 15        # 이보다 짧은 입력(0.15초 미만)은 무시
# 유령 눌림(버튼1 이 혼자 눌림) 방지: 마법봉이 실제로 움직였을 때만 글자로 인정
MOTION_GYRO_PEAK = 80.0 # 각속도 크기 최댓값(도/초)이 이 이상이면 움직임 있음. 가만히 들고 있으면 10 이하
MOTION_ACC_STD = 0.08   # 또는 가속도 크기의 표준편차(g)가 이 이상이면 움직임 있음
COLLECT_MIN_SEC = 0.50  # 데이터 수집 때 이보다 짧게 누른 샘플은 저장하지 않음 (팀원 제안 0.30 → 0.50)
B1_REFRACTORY_SEC = 0.5 # 수집 때 버튼1 을 뗀 뒤 이 시간 안에 다시 눌리면 튐으로 보고 무시
COLLECT_MAX_SEC = 15.0  # 이보다 길면 버튼이 눌린 채 잊힌 것으로 보고 버림 (IMU 버퍼는 30초)
GESTURE_ONNX = MODEL_DIR / "gesture_fp32.onnx"
GESTURE_META = MODEL_DIR / "gesture_meta.json"
# onnxruntime provider 우선순위. Jetson용 onnxruntime-gpu 가 있으면 TensorRT EP 사용
ORT_PROVIDERS = ["TensorrtExecutionProvider", "CUDAExecutionProvider", "CPUExecutionProvider"]
ORT_TRT_FP16 = True

# ---- 판단 기준 (파인튜닝 데이터의 기준과 동일해야 함) ----
LOW_CONF = 0.60          # 이보다 낮은 확신도 = 다시 그리기 권유
DARK_LIGHT = 100         # TEMT6000 A0 값이 이보다 낮으면 어두운 환경 (실측: 실내 조명 약 245 → 밝음)
LEVEL_UP_STREAK = 3      # 연속 정답 3회 → 난이도 +1
MAX_LEVEL = 3
LONG_PRESS_SEC = 0.8     # 버튼2 길게 = 마지막 글자 지우기 (흔들기 지우기의 예비 수단)
MIN_PRESS_SEC = 0.05     # 버튼1 을 이보다 짧게 누르면 무시 (튐·실수 방지, 펌웨어 디바운스와 별도)

# ---- LLM (llama-server) ----
LLM_URL = "http://127.0.0.1:8080/v1/chat/completions"
LLM_MODEL = "magicwand-teacher"     # llama-server 는 이름을 무시하지만 로그용
LLM_TIMEOUT = 30
LLM_REPORT_ROUND = True   # 함수 실행 결과를 다시 넣어 '보고' 문장을 받음 (④ 보고)
LLM_FALLBACK_RULES = True # LLM 실패·잘못된 호출 시 규칙 기반으로 대체 (로그에 표시)


# ---- 부품 도착 전(기본 키트) 테스트 ----
# LCD 가 없으면 LCD 명령 내용을 터미널에 출력. 완성본에서도 켜 두면 디버깅에 편함
LCD_TO_TERMINAL = True
