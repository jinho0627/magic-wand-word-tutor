"""onnxruntime 기준 정밀도별 정확도·지연시간 비교 (보고서 표용).
  python -m gesture.benchmark
FP32 / FP16(TensorRT EP) / INT8(QDQ) 각각 검증 데이터 정확도와 1회 추론 지연시간(ms) 출력.
TensorRT 순수 엔진 지연시간은 gesture/build_trt.sh 결과를 함께 쓴다.
"""
import json
import time

import numpy as np
import onnxruntime as ort

import config
from gesture.train import load
from gesture.preprocess import normalize


def bench(path, providers, X, y, n=500):
    sess = ort.InferenceSession(str(path), providers=providers)
    inp = sess.get_inputs()[0].name
    for _ in range(20):
        sess.run(None, {inp: X[:1]})
    t0 = time.perf_counter()
    for i in range(n):
        sess.run(None, {inp: X[i % len(X)][None]})
    lat = (time.perf_counter() - t0) / n * 1000
    pred = np.concatenate([sess.run(None, {inp: X[i:i + 64]})[0].argmax(1) for i in range(0, len(X), 64)])
    return (pred == y).mean(), lat, sess.get_providers()[0]


def main():
    meta = json.loads(config.GESTURE_META.read_text())
    X, y, _ = load(meta["letters"])
    X = np.stack([normalize(x, meta["mean"], meta["std"]) for x in X]).astype(np.float32)
    avail = ort.get_available_providers()
    rows = []
    cases = [("FP32", config.GESTURE_ONNX, [("CUDAExecutionProvider", {}), "CPUExecutionProvider"]),
             ("FP16", config.GESTURE_ONNX, [("TensorrtExecutionProvider", {"trt_fp16_enable": True}), "CPUExecutionProvider"]),
             ("INT8", config.MODEL_DIR / "gesture_int8_qdq.onnx", [("TensorrtExecutionProvider", {"trt_int8_enable": True}), "CPUExecutionProvider"]),
             ("CPU-FP32", config.GESTURE_ONNX, ["CPUExecutionProvider"])]
    for name, path, prov in cases:
        prov = [p for p in prov if (p[0] if isinstance(p, tuple) else p) in avail]
        if not path.exists():
            continue
        acc, lat, used = bench(path, prov, X, y)
        rows.append((name, used, acc, lat))
    print(f"{'precision':10} {'provider':28} {'acc':>6} {'latency(ms)':>12}")
    for r in rows:
        print(f"{r[0]:10} {r[1]:28} {r[2]:6.3f} {r[3]:12.3f}")


if __name__ == "__main__":
    main()
