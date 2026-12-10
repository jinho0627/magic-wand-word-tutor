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


def main():
    calib = np.load(config.MODEL_DIR / "calib.npy")
    out = config.MODEL_DIR / "gesture_int8_qdq.onnx"
    quantize_static(str(config.GESTURE_ONNX), str(out), Reader(calib), quant_format=QuantFormat.QDQ,
                    activation_type=QuantType.QInt8, weight_type=QuantType.QInt8, per_channel=True)
    print("저장:", out)


if __name__ == "__main__":
    main()
