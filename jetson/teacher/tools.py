"""LLM 함수(도구) 정의와 실행 전 검증 (보완 기획안 3.2 + 안전장치).
팀이 함수 목록을 확정하면 여기와 rules.py 만 고치면 데이터셋·런타임이 같이 바뀐다."""
import config

def _fn(name, desc, props=None, required=None):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props or {}, "required": required or []}}}

TOOLS = [
    _fn("give_hint", "Show a hint for one letter on the LCD. Use after repeated wrong answers on the same word.",
        {"letter_index": {"type": "integer", "description": "0-based position in target_word"},
         "style": {"type": "string", "enum": ["shape", "reveal"], "description": "shape: describe the stroke, reveal: show the letter"}},
        ["letter_index", "style"]),
    _fn("praise", "Praise the learner on the LCD with the green success LEDs. Only when is_correct is true.",
        {"message": {"type": "string", "description": "short English praise, max 16 chars"}},
        ["message"]),
    _fn("request_redraw", "Ask the learner to draw one letter again (LCD + LED/vibration).",
        {"letter_index": {"type": "integer", "description": "0-based position in target_word"},
         "reason": {"type": "string", "enum": ["wrong_letter", "low_confidence"]}},
        ["letter_index", "reason"]),
    _fn("set_difficulty", "Change level (1-3) and show a new word of that level.",
        {"level": {"type": "integer", "minimum": 1, "maximum": config.MAX_LEVEL}}, ["level"]),
    _fn("set_feedback", "Choose LED brightness and sound device for the current lighting.",
        {"led_brightness": {"type": "integer", "minimum": 0, "maximum": 255},
         "sound": {"type": "string", "enum": ["buzzer", "vibration"]}},
        ["led_brightness", "sound"]),
    _fn("next_word", "Show the next word at the current level."),
]

SPEC = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}


def validate(call, ctx):
    """(ok, 정리된 args 또는 오류 메시지). 존재하는 함수인지, 인자 타입·범위·상황이 맞는지 확인."""
    name, args = call.get("name"), call.get("arguments") or {}
    if name not in SPEC:
        return False, f"unknown function {name}"
    if not isinstance(args, dict):
        return False, "arguments not an object"
    spec = SPEC[name]
    clean = {}
    for key in spec["required"]:
        if key not in args:
            return False, f"missing {key}"
    for key, val in args.items():
        if key not in spec["properties"]:
            continue  # 모르는 인자는 버림
        p = spec["properties"][key]
        if p["type"] == "integer":
            if isinstance(val, str) and val.lstrip("-").isdigit():
                val = int(val)
            if not isinstance(val, int) or isinstance(val, bool):
                return False, f"{key} must be integer"
            if "minimum" in p and not (p["minimum"] <= val <= p["maximum"]):
                return False, f"{key}={val} out of range"
        if p["type"] == "string":
            if not isinstance(val, str):
                return False, f"{key} must be string"
            if "enum" in p and val not in p["enum"]:
                return False, f"{key}={val} not in {p['enum']}"
        clean[key] = val
    # 상황 검증
    if "letter_index" in clean and not (0 <= clean["letter_index"] < len(ctx["target_word"])):
        return False, f"letter_index {clean['letter_index']} out of word"
    if name == "praise":
        if not ctx.get("is_correct"):
            return False, "praise on wrong answer"
        clean["message"] = "".join(ch for ch in clean["message"] if 32 <= ord(ch) < 127).strip()[:16] or "Great job!"
    if ctx["event"] == "letter":
        return False, "no call allowed during letter input"
    return True, clean
