#!/usr/bin/env bash
# Jetson 에서 llama-server 실행 (Function Calling 을 쓰려면 --jinja 필수)
#   bash scripts/start_llama_server.sh jetson/models/magicwand-teacher-q8_0.gguf   # 튜닝 모델
#   bash scripts/start_llama_server.sh base                                         # 튜닝 전 기본 모델 (평가용)
# llama.cpp 를 CUDA 로 빌드해 두었다고 가정: cmake -B build -DGGML_CUDA=ON && cmake --build build -j
LLAMA=${LLAMA:-$HOME/llama.cpp/build/bin/llama-server}
if [ "$1" = "base" ] || [ -z "$1" ]; then
  MODEL_ARGS="-hf Qwen/Qwen3-1.7B-GGUF:Q8_0"     # 최초 1회 다운로드 필요 (시연 전에 미리)
else
  MODEL_ARGS="-m $1"
fi
exec $LLAMA $MODEL_ARGS --jinja -ngl 99 -c 4096 --host 127.0.0.1 --port 8080
