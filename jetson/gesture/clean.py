"""수집한 제스처 샘플 중 '움직임 없는 빈 샘플'(유령 눌림으로 저장된 것)을 찾아 지운다.

  python3 -m gesture.clean --person jinho            # 무엇이 지워질지 보기만 함
  python3 -m gesture.clean --person jinho --delete   # 실제로 지움 (trash 폴더로 옮김)
지운 뒤 collect 를 같은 --person 으로 다시 실행하면 모자란 개수만 이어서 모은다.
"""
import argparse
import shutil

import numpy as np

import config
from gesture.motion import is_real_motion


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--person", required=True)
    ap.add_argument("--delete", action="store_true", help="실제로 지우기 (없으면 목록만 출력)")
    a = ap.parse_args()
    d = config.DATA_DIR / "gestures" / a.person
    files = sorted(d.glob("*.npy"))
    if not files:
        raise SystemExit(f"샘플이 없습니다: {d}")
    trash = d / "trash"
    bad, good = [], {}
    for f in files:
        seg = np.load(f)
        held = len(seg) / 100
        moved, gpk, astd = is_real_motion(seg)
        letter = f.stem.split("_")[0]
        if not moved or held < config.COLLECT_MIN_SEC or held > config.COLLECT_MAX_SEC:
            bad.append(f)
            print(f"  빈 샘플  {f.name:12s} {held:.2f}s  각속도 최대 {gpk:5.0f}도/초  가속도 변화 {astd:.3f}g")
        else:
            good[letter] = good.get(letter, 0) + 1
    print(f"\n전체 {len(files)}개 중 빈 샘플 {len(bad)}개")
    print("남는 샘플 (글자별):", {L: good.get(L, 0) for L in config.GESTURE_CLASSES})
    if a.delete and bad:
        trash.mkdir(exist_ok=True)
        for f in bad:
            shutil.move(str(f), trash / f.name)
        print(f"{len(bad)}개를 {trash} 로 옮겼습니다. (확인 후 필요 없으면 trash 폴더를 지우세요)")
    elif bad:
        print("지우려면 --delete 를 붙여 다시 실행하세요.")


if __name__ == "__main__":
    main()
