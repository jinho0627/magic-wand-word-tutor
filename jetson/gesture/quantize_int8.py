"""PTQ(INT8): onnxruntime 정적 양자화로 QDQ ONNX 생성 → TensorRT 가 명시적 INT8 로 빌드.
  python -m gesture.quantize_int8
입력: models/gesture_fp32.onnx, models/calib.npy (train.py 가 저장)
출력: models/gesture_int8_qdq.onnx
"""
import numpy as np
from onnxruntime.quantization import CalibrationDataReader, QuantFormat, QuantType, quantize_static

import config


class Reader(CalibrationDataReader):
    def __init__(self, arr):
        self.it = iter([{"imu": a[None].astype(np.float32)} for a in arr])

    def get_next(self):
        return next(self.it, None)


def check_trt_compat(path):
    """TRT 가 못 읽는 QDQ 노드(INT8 이 아닌 DequantizeLinear, 0 이 아닌 zero_point)가 남았는지 검사."""
    import onnx
    from onnx import numpy_helper
    m = onnx.load(str(path))
    inits = {t.name: t for t in m.graph.initializer}
    bad = []
    for n in m.graph.node:
        if n.op_type not in ("QuantizeLinear", "DequantizeLinear"):
            continue
        src = n.input[0]
        if n.op_type == "DequantizeLinear" and src in inits and inits[src].data_type != onnx.TensorProto.INT8:
            bad.append(f"{n.name}: 입력이 INT8 이 아님")
        if len(n.input) > 2 and n.input[2] in inits:
            zp = numpy_helper.to_array(inits[n.input[2]])
            if zp.dtype != np.int8 or np.any(zp != 0):
                bad.append(f"{n.name}: zero_point {zp.dtype} 가 0 이 아님")
    if bad:
        print("!! TensorRT 가 못 읽을 수 있는 노드:", *bad[:10], sep="\n  ")
    else:
        print("TensorRT 호환 검사 통과 (모든 QDQ 가 INT8 대칭, 바이어스는 FP32)")


def main():
    calib = np.load(config.MODEL_DIR / "calib.npy")
    out = config.MODEL_DIR / "gesture_int8_qdq.onnx"
    # TensorRT 호환 설정 (TRT 10.3 에서 확인한 오류 대응)
    # - QuantizeBias=False: 바이어스를 INT32 로 양자화하면 TRT 가 DequantizeLinear 를 못 읽음 (head.3.bias 오류)
    # - 대칭(zero_point=0) INT8: TRT 는 INT8 대칭 양자화만 지원
    # - DedicatedQDQPair: 노드마다 Q/DQ 쌍을 따로 둬서 TRT 가 레이어를 묶기 쉽게
    quantize_static(str(config.GESTURE_ONNX), str(out), Reader(calib), quant_format=QuantFormat.QDQ,
                    activation_type=QuantType.QInt8, weight_type=QuantType.QInt8, per_channel=True,
                    extra_options={"QuantizeBias": False, "ActivationSymmetric": True, "WeightSymmetric": True,
                                   "DedicatedQDQPair": True})
    check_trt_compat(out)
    print("저장:", out)


if __name__ == "__main__":
    main()
