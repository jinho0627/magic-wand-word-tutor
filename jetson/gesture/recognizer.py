"""런타임 제스처 인식기 (전문가 모델). 출력: 글자, 확신도(softmax), 전체 확률, 추론 ms."""
import json
import time

import numpy as np

import config
from gesture.preprocess import prepare


class GestureRecognizer:
    def __init__(self, onnx_path=config.GESTURE_ONNX, meta_path=config.GESTURE_META):
        import onnxruntime as ort
        self.meta = json.loads(meta_path.read_text())
        avail = ort.get_available_providers()
        provs = []
        for p in config.ORT_PROVIDERS:
            if p not in avail:
                continue
            if p == "TensorrtExecutionProvider":
                provs.append((p, {"trt_fp16_enable": config.ORT_TRT_FP16, "trt_engine_cache_enable": True,
                                  "trt_engine_cache_path": str(config.MODEL_DIR / "trt_cache")}))
            else:
                provs.append(p)
        self.sess = ort.InferenceSession(str(onnx_path), providers=provs)
        self.inp = self.sess.get_inputs()[0].name
        self.provider = self.sess.get_providers()[0]
        self.predict(np.zeros((40, 6), dtype=np.float32))   # 워밍업 (TensorRT 엔진 빌드)

    def predict(self, seg):
        x = prepare(seg, self.meta)[None]
        t0 = time.perf_counter()
        logits = self.sess.run(None, {self.inp: x})[0][0]
        ms = (time.perf_counter() - t0) * 1000
        e = np.exp(logits - logits.max())
        prob = e / e.sum()
        k = int(prob.argmax())
        return self.meta["letters"][k], float(prob[k]), prob.tolist(), ms
