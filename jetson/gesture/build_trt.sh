#!/usr/bin/env bash
# TensorRT 엔진 빌드 + FP32/FP16/INT8 추론 지연시간 측정 (Jetson 에서 실행)
#   cd jetson && bash gesture/build_trt.sh
# 전력 모드·클럭 고정 후 측정 권장: sudo nvpmodel -m 0 && sudo jetson_clocks
set -e
cd "$(dirname "$0")/.."
TRTEXEC=${TRTEXEC:-/usr/src/tensorrt/bin/trtexec}
M=models
mkdir -p logs
SHAPE="--shapes=imu:1x6x64"
run() { # name onnx extra
  echo "== $1 =="
  $TRTEXEC --onnx=$2 $SHAPE --saveEngine=$M/gesture_$1.engine $3 --iterations=1000 --avgRuns=100 \
    2>&1 | tee logs/trt_$1.log | grep -E "GPU Compute Time|Latency:|Throughput" || true
}
run fp32 $M/gesture_fp32.onnx ""
run fp16 $M/gesture_fp32.onnx "--fp16"
run int8 $M/gesture_int8_qdq.onnx "--int8 --fp16"
echo
echo "요약 (mean GPU compute time):"
for p in fp32 fp16 int8; do
  printf "%-5s " $p; grep -m1 "GPU Compute Time" logs/trt_$p.log | sed -E 's/.*mean = ([0-9.]+) ms.*/\1 ms/'
done
