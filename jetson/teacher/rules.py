"""규칙 기반 선생님 (보완 기획안 3.3 판단 규칙).

쓰임 3가지
 1) 파인튜닝 데이터셋 정답 라벨 생성 (finetune/make_dataset.py)
 2) LLM 실패·잘못된 호출 시 대체 (config.LLM_FALLBACK_RULES)
 3) 튜닝 전/후 비교의 기준선
반환: (calls, reason_ko)   calls = [{"name":..., "arguments":{...}}, ...]
"""
import random

import config

PRAISE = ["Great job!", "Perfect!", "Well done!", "Awesome!", "Nice work!", "Super!", "Excellent!"]


def first_wrong(target, letters):
    for i, (t, l) in enumerate(zip(target, letters)):
        if t != l:
            return i
    return min(len(letters), len(target) - 1)


def want_feedback(light):
    return (60, "vibration") if light is not None and light < config.DARK_LIGHT else (255, "buzzer")


def feedback_differs(ctx):
    b, s = want_feedback(ctx["light"])
    fb = ctx["feedback"]
    return (fb["led_brightness"] >= 128) != (b >= 128) or fb["sound"] != s


def call(name, **args):
    return {"name": name, "arguments": args}


def decide(ctx, rng=random):
    ev = ctx["event"]
    if ev == "letter":
        return [], "글자 입력 중이라 판정 전이므로 함수를 부르지 않습니다."

    calls, why = [], []
    dark = ctx["light"] is not None and ctx["light"] < config.DARK_LIGHT
    if feedback_differs(ctx):
        b, s = want_feedback(ctx["light"])
        calls.append(call("set_feedback", led_brightness=b, sound=s))
        why.append(f"조도 {ctx['light'] if ctx['light'] is not None else '없음(밝음으로 간주)'}로 {'어두워 LED를 약하게 하고 진동' if dark else '밝아 LED를 밝게 하고 부저'}으로 바꿨습니다.")

    conf, level = ctx["letter_conf"], ctx["level"]
    if ctx["is_correct"]:
        low = [i for i, c in enumerate(conf) if c < config.LOW_CONF]
        if not low:
            calls.append(call("praise", message=rng.choice(PRAISE)))
            if ctx["streak"]["correct"] + 1 >= config.LEVEL_UP_STREAK and level < config.MAX_LEVEL:
                calls.append(call("set_difficulty", level=level + 1))
                why.append(f"연속 {config.LEVEL_UP_STREAK}번 정답이라 칭찬하고 레벨 {level + 1}로 올렸습니다.")
            else:
                calls.append(call("next_word"))
                why.append("정답이고 모든 글자 확신도가 높아 칭찬하고 다음 단어를 냈습니다.")
        else:
            i = min(low, key=lambda k: conf[k])
            calls.append(call("praise", message=rng.choice(PRAISE)))
            calls.append(call("request_redraw", letter_index=i, reason="low_confidence"))
            why.append(f"정답이지만 {i + 1}번째 글자 확신도가 {conf[i]:.2f}로 낮아 다시 그려 보게 했습니다.")
    else:
        i = first_wrong(ctx["target_word"], ctx["input_letters"])
        a = ctx["attempt"]
        if a <= 1:
            calls.append(call("request_redraw", letter_index=i, reason="wrong_letter"))
            why.append(f"{i + 1}번째 글자가 틀려 그 글자만 다시 그리게 했습니다.")
        elif a in (2, 3):
            style = "shape" if a == 2 else "reveal"
            calls.append(call("give_hint", letter_index=i, style=style))
            why.append(f"같은 단어를 {a}번째 틀려 {i + 1}번째 글자 {'모양' if style == 'shape' else '정답'} 힌트를 줬습니다.")
        else:
            if level > 1:
                calls.append(call("set_difficulty", level=level - 1))
                why.append(f"{a}번 틀려 레벨을 {level - 1}로 낮췄습니다.")
            else:
                calls.append(call("next_word"))
                why.append(f"{a}번 틀렸고 이미 레벨 1이라 다른 단어로 바꿨습니다.")
    return calls, " ".join(why)
