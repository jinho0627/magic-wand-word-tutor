"""제스처 데이터 수집.

버튼1 을 누른 채 화면에 나온 글자를 그리고 떼면 한 샘플이 저장된다.
  python -m gesture.collect --person kim --reps 40
저장: data/gestures/<person>/<LETTER>_<번호>.npy  (shape (N, 6))
버튼2 를 누르면 직전 샘플 삭제(잘못 그렸을 때).
"""
import argparse
import random
import time

import numpy as np

import config
from hw.serial_link import NanoLink, UnoLink, autodetect_ports


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--person", required=True)
    ap.add_argument("--reps", type=int, default=40, help="글자당 반복 수")
    ap.add_argument("--uno", default=None)
    ap.add_argument("--nano", default=None)
    a = ap.parse_args()

    uno_p, nano_p = a.uno, a.nano
    if not (uno_p and nano_p):
        uno_p, nano_p = autodetect_ports(config.UNO_BAUD, config.NANO_BAUD)
    print("Uno:", uno_p, " Nano:", nano_p)
    uno, nano = UnoLink(uno_p, config.UNO_BAUD), NanoLink(nano_p, config.NANO_BAUD)

    out = config.DATA_DIR / "gestures" / a.person
    out.mkdir(parents=True, exist_ok=True)
    plan = [L for L in config.GESTURE_CLASSES for _ in range(a.reps)]   # 흔들기(DEL) 포함
    random.shuffle(plan)   # 순서를 섞어야 피로·습관 편향이 줄어든다

    i, last_file, t_down = 0, None, None
    def show():
        label = "SHAKE <->" if plan[i] == config.ERASE_GESTURE else plan[i]
        uno.send(f"LCD 0 Draw: {label}")
        uno.send(f"LCD 1 {i}/{len(plan)} {a.person}")
        what = "좌우로 흔들기 (지우기 제스처)" if plan[i] == config.ERASE_GESTURE else plan[i]
        print(f"[{i + 1}/{len(plan)}] 그릴 것: {what}  (버튼1 누른 채 그리기, 버튼2=직전 삭제)")
    show()
    while i < len(plan):
        name, val, t = uno.events.get()
        if name == "B1" and val == 1:
            t_down = t
            uno.send("WAND DRAW")
        elif name == "B1" and val == 0 and t_down is not None:
            time.sleep(0.05)   # 마지막 IMU 샘플 도착 대기
            seg = nano.slice(t_down, t)
            uno.send("WAND IDLE")
            t_down = None
            if len(seg) < config.MIN_SAMPLES:
                print("  너무 짧음, 다시")
                uno.send("BUZ BEEP")
                continue
            idx = len(list(out.glob(f"{plan[i]}_*.npy")))
            last_file = out / f"{plan[i]}_{idx:03d}.npy"
            np.save(last_file, np.asarray(seg, dtype=np.float32))
            print(f"  저장 {last_file.name}  ({len(seg)} samples, {len(seg) / 100:.2f}s)")
            uno.send("VIB 1 80")
            i += 1
            if i < len(plan):
                show()
        elif name == "B2" and val == 1 and last_file is not None:
            last_file.unlink(missing_ok=True)
            print("  삭제:", last_file.name)
            last_file = None
            i -= 1
            show()
    uno.send("LCD 0 Done! Thanks")
    print("수집 완료:", out)


if __name__ == "__main__":
    main()
