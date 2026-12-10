"""함수 호출 정확도 채점 (튜닝 전/후 같은 기준). Colab 노트북과 eval_fc.py 가 같이 쓴다.

지표
 - name_acc   : 호출한 함수 이름 목록(순서 무관)이 정답과 같은 비율
 - args_acc   : 이름이 맞은 샘플 중 인자까지 모두 맞은 비율
                (praise.message 는 자유 문장이라 제외, led_brightness 는 128 기준 밝음/어두움 구간으로 비교)
 - full_acc   : 이름+인자 모두 정답인 비율 (전체 기준)
 - nocall_acc : 정답이 '호출 없음'인 샘플에서 실제로 부르지 않은 비율
 - call_recall: 정답이 '호출 있음'인 샘플에서 무엇이든 부른 비율
"""
import json
import re

TOOLCALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


def parse_text_calls(text):
    out = []
    for m in TOOLCALL_RE.finditer(text or ""):
        try:
            d = json.loads(m.group(1))
            args = d.get("arguments", {})
            if isinstance(args, str):
                args = json.loads(args)
            out.append({"name": d.get("name"), "arguments": args})
        except Exception:
            out.append({"name": "__invalid_json__", "arguments": {}})
    return out


def _norm_args(name, args):
    a = dict(args or {})
    if name == "praise":
        a.pop("message", None)
    if "led_brightness" in a:
        try:
            a["led_brightness"] = "high" if int(a["led_brightness"]) >= 128 else "low"
        except Exception:
            pass
    return json.dumps(a, sort_keys=True)


def score_one(pred, exp):
    pn = sorted(c["name"] for c in pred)
    en = sorted(c["name"] for c in exp)
    name_ok = pn == en
    args_ok = name_ok and sorted(_norm_args(c["name"], c["arguments"]) + c["name"] for c in pred) == \
        sorted(_norm_args(c["name"], c["arguments"]) + c["name"] for c in exp)
    return name_ok, args_ok


def summarize(pairs):
    """pairs: [(pred_calls, expected_calls), ...]"""
    n = len(pairs)
    name = args = nocall_n = nocall_ok = call_n = call_ok = 0
    for pred, exp in pairs:
        a, b = score_one(pred, exp)
        name += a; args += b
        if not exp:
            nocall_n += 1; nocall_ok += (not pred)
        else:
            call_n += 1; call_ok += bool(pred)
    return {"n": n, "name_acc": name / n, "args_acc": args / max(name, 1), "full_acc": args / n,
            "nocall_acc": nocall_ok / max(nocall_n, 1), "call_recall": call_ok / max(call_n, 1)}
