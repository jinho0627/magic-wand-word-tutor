"""onnxruntime 기준 정밀도별 정확도·지연시간 비교 (보고서 표용).
  python -m gesture.benchmark                    # 모은 데이터 전체(학습 데이터 포함)
  python -m gesture.benchmark --val-person jinho # 학습에 안 쓴 사람의 데이터만 (보고서 검증 정확도와 같은 조건)
FP32 / FP16(TensorRT EP) / INT8(QDQ) 각각 정확도와 1회 추론 지연시간(ms) 출력. torch 없이 동작.
TensorRT 순수 엔진 지연시간은 gesture/build_trt.sh 결과를 함께 쓴다.
"""
import argparse
import json
import sys
import time

import numpy as np
try:
    import onnxruntime as ort
except ImportError:
    sys.exit("onnxruntime 이 없습니다. JetPack 에 맞는 onnxruntime-gpu 휠을 설치하세요 (README 5절).")

import config
from gesture.dataset import load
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--val-person", default=None, help="이 사람의 데이터만 평가 (학습 때 --val-person 과 같게)")
    a = ap.parse_args()
    meta = json.loads(config.GESTURE_META.read_text())
    X, y, who = load(meta["letters"])
    if a.val_person:
        keep = who == a.val_person
        if not keep.any():
            sys.exit(f"{a.val_person} 데이터가 없습니다. 있는 이름: {sorted(set(who.tolist()))}")
        X, y = X[keep], y[keep]
    print(f"평가 샘플 {len(y)}개" + (f" ({a.val_person})" if a.val_person else " (전체)") + f", 사용 가능 provider: {ort.get_available_providers()}")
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
