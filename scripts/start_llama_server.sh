#!/usr/bin/env bash
# Jetson 에서 llama-server 실행 (Function Calling 을 쓰려면 --jinja 필수)
#   bash scripts/start_llama_server.sh tuned   # 튜닝 모델 = 기본 모델 + LoRA 어댑터 (기본값)
#   bash scripts/start_llama_server.sh base    # 튜닝 전 기본 모델 (평가용)
# 필요한 파일 (Jetson 은 인터넷이 없으니 PC 에서 받아 scp):
#   jetson/models/Qwen3-1.7B-Q8_0.gguf          https://huggingface.co/Qwen/Qwen3-1.7B-GGUF
#   jetson/models/magicwand-teacher-lora-f16.gguf  (Colab 노트북 5단계 결과)
# 메모리(8GB 공유) 부족 오류를 피하려고 컨텍스트 2048 + KV 캐시 8비트를 쓴다.
cd "$(dirname "$0")/.."
LLAMA=${LLAMA:-$HOME/llama.cpp/build/bin/llama-server}
BASE=${BASE:-jetson/models/Qwen3-1.7B-Q8_0.gguf}
LORA=${LORA:-jetson/models/magicwand-teacher-lora-f16.gguf}
MODEL_ARGS="-m $BASE"
if [ "${1:-tuned}" = "tuned" ]; then
  MODEL_ARGS="$MODEL_ARGS --lora $LORA"
fi
exec $LLAMA $MODEL_ARGS --jinja -ngl 99 -c 2048 -fa on -ctk q8_0 -ctv q8_0 --host 127.0.0.1 --port 8080
