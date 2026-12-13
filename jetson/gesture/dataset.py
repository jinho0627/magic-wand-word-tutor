"""제스처 샘플 불러오기 (torch 없이 동작: Jetson 의 benchmark 에서도 사용)."""
import numpy as np

import config
from gesture.preprocess import resample


def load(letters):
    root = config.DATA_DIR / "gestures"
    X, y, who = [], [], []
    for pdir in sorted(p for p in root.iterdir() if p.is_dir()):
        for f in sorted(pdir.glob("*.npy")):
            L = f.stem.split("_")[0]
            if L not in letters:
                continue
            seg = np.load(f)
            if len(seg) < config.MIN_SAMPLES:
                continue
            X.append(resample(seg, config.SEQ_LEN))
            y.append(letters.index(L))
            who.append(pdir.name)
    return np.stack(X), np.array(y), np.array(who)
