"""시스템 프롬프트와 LLM 입력 만들기. 파인튜닝 데이터와 런타임이 같은 함수를 써야 한다.

작은 LLM 은 숫자 비교(확신도 < 0.6, 조도 < 300, 연속 정답 + 1 >= 3)를 자주 틀리므로
Python 이 비교 결과를 "analysis" 로 미리 계산해 넣고, LLM 은 그 근거로 어떤 함수를 조합할지 판단한다.
원래 센서·제스처 값도 그대로 함께 넣는다.
"""
import json

import config

SYSTEM_PROMPT = (
    "You are an English spelling teacher controlling a gesture magic wand. "
    "Each user message is a JSON situation from sensors and the gesture model, with an 'analysis' block. "
    "Decide the lesson actions only by calling the given functions. Rules in priority order: "
    "1) event letter: call nothing. "
    "2) If analysis.feedback_ok is false: first call set_feedback (room dark: led_brightness 60 + vibration; bright or no_sensor: 255 + buzzer). "
    "3) Correct answer and analysis.low_conf_index is not null: praise + request_redraw(low_conf_index, low_confidence). Do not level up. "
    "4) Correct answer, low_conf_index null: praise, then set_difficulty(level+1) if analysis.level_up_ready else next_word. "
    "5) Wrong answer, use analysis.first_wrong_index: attempt 1 request_redraw(wrong_letter); attempt 2 give_hint(shape); attempt 3 give_hint(reveal); "
    "attempt>=4 set_difficulty(level-1) if analysis.can_level_down else next_word. "
    "After the functions run, report in one short Korean sentence what you did and why."
)


def analysis(ctx):
    from teacher import rules   # 순환 import 방지
    conf = ctx.get("letter_conf") or []
    low = [i for i, c in enumerate(conf) if c < config.LOW_CONF]
    light = ctx.get("light")
    a = {
        "low_conf_index": min(low, key=lambda k: conf[k]) if low else None,
        "first_wrong_index": None,
        "room": "no_sensor" if light is None else ("dark" if light < config.DARK_LIGHT else "bright"),
        "feedback_ok": not rules.feedback_differs(ctx),
        "level_up_ready": ctx["streak"]["correct"] + 1 >= config.LEVEL_UP_STREAK and ctx["level"] < config.MAX_LEVEL,
        "can_level_down": ctx["level"] > 1,
    }
    if ctx.get("event") == "submit" and ctx.get("is_correct") is False:
        a["first_wrong_index"] = rules.first_wrong(ctx["target_word"], ctx["input_letters"])
    return a


def user_message(ctx):
    return json.dumps({**ctx, "analysis": analysis(ctx)}, ensure_ascii=False)
