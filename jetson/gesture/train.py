"""제스처 1D-CNN 학습 + 평가(인식률·혼동행렬) + ONNX 내보내기.

  python -m gesture.train --val-person kim          # kim 데이터는 검증 전용 (사람별 분리)
  python -m gesture.train --val-ratio 0.2           # 무작위 분할
결과: models/gesture_fp32.onnx, models/gesture_meta.json, models/gesture.pt,
      logs/gesture_confusion.csv, models/calib.npy (INT8 보정용)
Colab 에서 돌려도 됨(data/gestures 폴더만 업로드).
"""
import argparse
import json
import random

import numpy as np
import torch
import torch.nn as nn

import config
from gesture.model import GestureCNN
from gesture.preprocess import normalize, resample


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


def augment(x):
    """x: (B,6,T) 정규화된 텐서. 크기·노이즈·시간 이동."""
    b = x.shape[0]
    x = x * (1 + 0.1 * torch.randn(b, 1, 1))
    x = x + 0.05 * torch.randn_like(x)
    shift = random.randint(-4, 4)
    return torch.roll(x, shifts=shift, dims=2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--val-person", default=None)
    ap.add_argument("--val-ratio", type=float, default=0.2)
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    torch.manual_seed(a.seed); np.random.seed(a.seed); random.seed(a.seed)

    letters = config.GESTURE_CLASSES   # 글자 8개 + 흔들기(DEL)
    X, y, who = load(letters)
    if a.val_person:
        va = who == a.val_person
    else:
        va = np.random.rand(len(y)) < a.val_ratio
    Xtr, ytr, Xva, yva = X[~va], y[~va], X[va], y[va]
    print(f"train {len(ytr)}  val {len(yva)}  classes {letters}")

    mean = Xtr.mean(axis=(0, 2)).tolist()
    std = Xtr.std(axis=(0, 2)).tolist()
    nz = lambda A: np.stack([normalize(x, mean, std) for x in A]).astype(np.float32)
    Xtr_n, Xva_n = nz(Xtr), nz(Xva)

    model = GestureCNN(len(letters), config.N_CH)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs)
    lossf = nn.CrossEntropyLoss(label_smoothing=0.05)
    tx, ty = torch.tensor(Xtr_n), torch.tensor(ytr)
    vx, vy = torch.tensor(Xva_n), torch.tensor(yva)

    best, best_state = -1, None
    for ep in range(a.epochs):
        model.train()
        perm = torch.randperm(len(ty))
        for i in range(0, len(perm), 32):
            idx = perm[i:i + 32]
            opt.zero_grad()
            loss = lossf(model(augment(tx[idx])), ty[idx])
            loss.backward(); opt.step()
        sched.step()
        model.eval()
        with torch.no_grad():
            acc = (model(vx).argmax(1) == vy).float().mean().item() if len(vy) else 0.0
        if acc >= best:
            best, best_state = acc, {k: v.clone() for k, v in model.state_dict().items()}
        if ep % 10 == 0 or ep == a.epochs - 1:
            print(f"epoch {ep:3d} loss {loss.item():.3f} val_acc {acc:.3f}")
    model.load_state_dict(best_state)
    model.eval()

    # 혼동행렬
    with torch.no_grad():
        pred = model(vx).argmax(1).numpy() if len(vy) else np.array([])
    cm = np.zeros((len(letters), len(letters)), dtype=int)
    for t, p in zip(yva, pred):
        cm[t, p] += 1
    config.LOG_DIR.mkdir(exist_ok=True)
    with open(config.LOG_DIR / "gesture_confusion.csv", "w") as f:
        f.write("true\\pred," + ",".join(letters) + "\n")
        for i, L in enumerate(letters):
            f.write(L + "," + ",".join(map(str, cm[i])) + "\n")
    print(f"best val acc {best:.3f}\n혼동행렬 (행=정답, 열=예측)")
    print("   " + " ".join(f"{L:>3}" for L in letters))
    for i, L in enumerate(letters):
        print(f"{L:>3}" + " ".join(f"{v:3d}" for v in cm[i]))

    # 저장 + ONNX
    config.MODEL_DIR.mkdir(exist_ok=True)
    torch.save(model.state_dict(), config.MODEL_DIR / "gesture.pt")
    meta = {"letters": letters, "seq_len": config.SEQ_LEN, "mean": mean, "std": std, "val_acc": best}
    config.GESTURE_META.write_text(json.dumps(meta, indent=2))
    np.save(config.MODEL_DIR / "calib.npy", Xtr_n[:min(200, len(Xtr_n))])
    dummy = torch.zeros(1, config.N_CH, config.SEQ_LEN)
    kw = dict(input_names=["imu"], output_names=["logits"], dynamic_axes={"imu": {0: "batch"}, "logits": {0: "batch"}},
              opset_version=17)
    try:   # torch>=2.5 는 기존(TorchScript) 내보내기를 명시
        torch.onnx.export(model, dummy, str(config.GESTURE_ONNX), dynamo=False, **kw)
    except TypeError:
        torch.onnx.export(model, dummy, str(config.GESTURE_ONNX), **kw)
    print("저장:", config.GESTURE_ONNX)


if __name__ == "__main__":
    main()
