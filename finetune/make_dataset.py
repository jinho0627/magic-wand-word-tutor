"""LLM 파인튜닝 데이터셋 생성: 상황 JSON → 정답 함수 호출(+보고 문장).

  python finetune/make_dataset.py --n 1500 --seed 0
출력: finetune/data/train.jsonl, test.jsonl (8:2)
각 줄: {"id", "ctx", "expected": [calls], "messages": [...], "tools": [...]}
 - 정답 라벨은 jetson/teacher/rules.py (보완 기획안 3.3 규칙)로 만들고, 팀원이 전수 검토해 수정한다.
 - 호출 불필요 사례(글자 입력 중 letter 이벤트)와 조도센서 없음(light=null) 사례를 포함한다.
"""
import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "jetson"))
import config  # noqa: E402
from game.words import words_for  # noqa: E402
from teacher import rules  # noqa: E402
from teacher.prompt import SYSTEM_PROMPT, user_message  # noqa: E402
from teacher.tools import TOOLS  # noqa: E402


def rand_conf(rng, low_p):
    return round(rng.uniform(0.25, 0.59), 2) if rng.random() < low_p else round(rng.uniform(0.6, 0.99), 2)


def rand_light(rng):
    r = rng.random()
    if r < 0.4:    # 지금처럼 조도센서가 없는 경우 (null)
        return None
    r = rng.random()
    if r < 0.45:
        return rng.randint(20, config.DARK_LIGHT - 1)
    if r < 0.55:   # 경계 근처
        return rng.randint(config.DARK_LIGHT - 30, config.DARK_LIGHT + 30)
    return rng.randint(config.DARK_LIGHT, 1000)


def rand_feedback(rng, light):
    if rng.random() < 0.7:   # 대부분은 이미 맞는 설정 → set_feedback 불필요
        b, s = rules.want_feedback(light)
    else:
        b, s = rng.choice([(255, "buzzer"), (60, "vibration"), (200, "buzzer"), (40, "vibration")])
    return {"led_brightness": b, "sound": s}


def wrong_letters(rng, word):
    letters = list(word)
    kind = rng.random()
    if kind < 0.7:   # 한두 글자 틀림
        for i in rng.sample(range(len(word)), k=1 if rng.random() < 0.75 else 2):
            letters[i] = rng.choice([L for L in config.LETTERS if L != word[i]])
    elif kind < 0.85:   # 한 글자 빠짐 (판정을 일찍 누름)
        letters = letters[:-1]
    else:   # 순서 바뀜
        i = rng.randrange(len(word) - 1)
        letters[i], letters[i + 1] = letters[i + 1], letters[i]
        if letters == list(word):
            letters[i] = rng.choice([L for L in config.LETTERS if L != word[i]])
    return letters


def make_ctx(rng):
    level = rng.choice([1, 1, 2, 2, 3])
    word = rng.choice(words_for(level))
    light = rand_light(rng)
    event = "letter" if rng.random() < 0.15 else "submit"

    if event == "submit":
        correct = rng.random() < 0.5
        letters = list(word) if correct else wrong_letters(rng, word)
        attempt = 1 if correct and rng.random() < 0.6 else rng.choice([1, 1, 2, 2, 3, 3, 4, 5])
        low_p = rng.choice([0.0, 0.0, 0.15, 0.3])
    else:
        n = rng.randint(0, len(word) - 1)
        letters, correct = list(word[:n]) + [rng.choice(config.LETTERS)], None
        attempt = rng.choice([0, 0, 1, 2])
        low_p = 0.2
    confs = [rand_conf(rng, low_p) for _ in letters]
    sc = rng.choice([0, 0, 1, 1, 2, 2, 3]) if level < 3 else rng.choice([0, 1, 2, 3, 4])
    sw = 0 if sc else rng.choice([0, 1, 2, 3])
    return {
        "event": event, "target_word": word, "input_letters": letters, "letter_conf": confs,
        "is_correct": ("".join(letters) == word) if event == "submit" else None,
        "attempt": attempt, "streak": {"correct": sc, "wrong": sw}, "level": level,
        "light": light, "feedback": rand_feedback(rng, light),
    }


def fake_result(call, ctx, rng):
    n, a = call["name"], call["arguments"]
    if n in ("next_word", "set_difficulty"):
        lv = a.get("level", ctx["level"])
        return {"ok": True, **({"level": lv} if "level" in a else {}), "new_word": rng.choice(words_for(lv))}
    if n == "give_hint":
        return {"ok": True, "hint": f"#{a['letter_index'] + 1}"}
    if n == "request_redraw":
        return {"ok": True, "waiting_letter_index": a["letter_index"]}
    if n == "praise":
        return {"ok": True, "shown": a["message"]}
    return {"ok": True, **a}


def build(ctx, rng, idx):
    calls, reason = rules.decide(ctx, rng)
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_message(ctx)}]
    if calls:
        tcs = [{"type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}} for c in calls]
        msgs.append({"role": "assistant", "content": "", "tool_calls": tcs})
        for c in calls:
            msgs.append({"role": "tool", "content": json.dumps(fake_result(c, ctx, rng), ensure_ascii=False)})
        msgs.append({"role": "assistant", "content": reason})
    else:
        msgs.append({"role": "assistant", "content": reason})
    return {"id": idx, "ctx": ctx, "expected": calls, "messages": msgs, "tools": TOOLS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=str(ROOT / "finetune" / "data"))
    a = ap.parse_args()
    rng = random.Random(a.seed)
    seen, rows = set(), []
    while len(rows) < a.n:
        ctx = make_ctx(rng)
        key = json.dumps(ctx, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        rows.append(build(ctx, rng, len(rows)))
    rng.shuffle(rows)
    k = int(len(rows) * 0.8)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, part in (("train", rows[:k]), ("test", rows[k:])):
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in part:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # 검토용 요약 CSV (팀원 전수 검토 시 사용)
    with open(out / "review.csv", "w", encoding="utf-8-sig") as f:
        f.write("id,split,event,target,input,conf,correct,attempt,streak_c,level,light,fb,expected,ok(O/X),memo\n")
        for i, r in enumerate(rows):
            c = r["ctx"]
            exp = " ; ".join(f"{x['name']}({json.dumps(x['arguments'], ensure_ascii=False)})" for x in r["expected"]) or "(no call)"
            f.write(",".join(map(lambda v: '"' + str(v).replace('"', '""') + '"', [
                r["id"], "train" if i < k else "test", c["event"], c["target_word"], "".join(c["input_letters"]),
                " ".join(map(str, c["letter_conf"])), c["is_correct"], c["attempt"], c["streak"]["correct"], c["level"],
                "null" if c["light"] is None else c["light"], f"{c['feedback']['led_brightness']}/{c['feedback']['sound']}", exp, "", ""])) + "\n")
    cnt = Counter()
    for r in rows:
        names = [c["name"] for c in r["expected"]] or ["(no call)"]
        cnt.update(names)
    print(f"train {k}  test {len(rows) - k}  → {out}")
    for n, v in cnt.most_common():
        print(f"  {n:18} {v}")


if __name__ == "__main__":
    main()
