"""제스처 전처리: 길이가 다른 IMU 구간 (N,6) -> (6, SEQ_LEN) 고정 길이 + 채널 정규화."""
import numpy as np


def resample(seg, seq_len=64):
    seg = np.asarray(seg, dtype=np.float32)
    n = len(seg)
    src = np.linspace(0, 1, n)
    dst = np.linspace(0, 1, seq_len)
    return np.stack([np.interp(dst, src, seg[:, c]) for c in range(seg.shape[1])], axis=0)  # (6, T)


def normalize(x, mean, std):
    mean = np.asarray(mean, dtype=np.float32).reshape(-1, 1)
    std = np.asarray(std, dtype=np.float32).reshape(-1, 1)
    return (x - mean) / (std + 1e-6)


def prepare(seg, meta):
    x = resample(seg, meta["seq_len"])
    return normalize(x, meta["mean"], meta["std"]).astype(np.float32)
