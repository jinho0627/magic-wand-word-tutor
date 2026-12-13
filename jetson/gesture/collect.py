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
from gesture.motion import is_real_motion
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
    # 이미 모은 샘플은 건너뛰고 모자란 만큼만 (중간에 끊기거나 정리 도구로 지운 뒤 다시 실행해도 이어서)
    have = {L: len(list(out.glob(f"{L}_*.npy"))) for L in config.GESTURE_CLASSES}
    plan = [L for L in config.GESTURE_CLASSES for _ in range(max(0, a.reps - have[L]))]   # 흔들기(DEL) 포함
    random.shuffle(plan)   # 순서를 섞어야 피로·습관 편향이 줄어든다
    print("이미 있는 샘플:", have)
    if not plan:
        print("이미 다 모았습니다.")
        return

    i, last_file, t_down, t_start = 0, None, None, None
    t_last = -1e9      # 마지막으로 버튼1 을 뗀 시각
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
            if t - t_last < config.B1_REFRACTORY_SEC:   # 방금 뗀 직후의 튐은 무시
                continue
            t_down = t_start = t
            uno.send("WAND DRAW")
        elif name == "B1" and val == 0 and t_down is not None:
            t_last = t
            time.sleep(0.05)   # 마지막 IMU 샘플 도착 대기
            seg = nano.slice(t_down, t)
            uno.send("WAND IDLE")
            t_down = None
            held = t - t_start
            if held < config.COLLECT_MIN_SEC or len(seg) < config.MIN_SAMPLES:
                print(f"  너무 짧음 ({held:.2f}초), 저장 안 함")
                continue
            if held > config.COLLECT_MAX_SEC:
                print(f"  너무 김 ({held:.1f}초), 저장 안 함")
                continue
            moved, gpk, astd = is_real_motion(seg)
            if not moved:   # 유령 눌림: 버튼만 눌리고 마법봉은 가만히 있음
                print(f"  움직임 없음 (각속도 최대 {gpk:.0f}도/초, 가속도 변화 {astd:.3f}g) → 버튼 잡음으로 보고 저장 안 함")
                continue
            idx = 0
            while (out / f"{plan[i]}_{idx:03d}.npy").exists():
                idx += 1
            last_file = out / f"{plan[i]}_{idx:03d}.npy"
            np.save(last_file, np.asarray(seg, dtype=np.float32))
            print(f"  저장 {last_file.name}  ({len(seg)} samples, {held:.2f}s, 각속도 최대 {gpk:.0f}도/초)")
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
