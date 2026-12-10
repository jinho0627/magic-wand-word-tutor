"""llama-server(OpenAI 호환) Function Calling 클라이언트 + 검증 + 규칙 대체.

llama-server 는 --jinja 옵션으로 띄워야 tools / tool_calls 를 지원한다.
"""
import json
import re
import time

import requests

import config
from teacher import rules
from teacher.prompt import SYSTEM_PROMPT, user_message
from teacher.tools import TOOLS, validate

THINK_RE = re.compile(r"<think>.*?</think>", re.S)
TOOLCALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


def parse_tool_calls(msg):
    """OpenAI 형식 tool_calls, 실패 시 content 안의 <tool_call>{...}</tool_call> 도 파싱."""
    out = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function", {})
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args) if args.strip() else {}
            except json.JSONDecodeError:
                args = {"__raw__": args}
        out.append({"id": tc.get("id"), "name": fn.get("name"), "arguments": args})
    if not out:
        for m in TOOLCALL_RE.finditer(msg.get("content") or ""):
            try:
                d = json.loads(m.group(1))
                out.append({"id": None, "name": d.get("name"), "arguments": d.get("arguments", {})})
            except json.JSONDecodeError:
                pass
    return out


def clean_text(s):
    return TOOLCALL_RE.sub("", THINK_RE.sub("", s or "")).strip()


class LLMTeacher:
    def __init__(self, url=config.LLM_URL, use_rules_only=False):
        self.url, self.rules_only = url, use_rules_only

    def _post(self, messages, tools=True, max_tokens=256):
        body = {"model": config.LLM_MODEL, "messages": messages, "temperature": 0.0, "max_tokens": max_tokens,
                "chat_template_kwargs": {"enable_thinking": False}}   # Qwen3 생각 모드 끔 (지연 감소)
        if tools:
            body["tools"] = TOOLS
            body["tool_choice"] = "auto"
        r = requests.post(self.url, json=body, timeout=config.LLM_TIMEOUT)
        r.raise_for_status()
        return r.json()

    def plan(self, ctx):
        """1단계: 상황 → 함수 호출 목록. 반환 dict(calls, rejected, source, llm_ms, tok_s, raw)"""
        info = {"calls": [], "rejected": [], "source": "llm", "llm_ms": 0.0, "tok_s": None}
        if self.rules_only:
            calls, reason = rules.decide(ctx)
            info.update(calls=calls, source="rules", reason=reason)
            return info
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_message(ctx)}]
        t0 = time.perf_counter()
        try:
            resp = self._post(self.messages)
        except Exception as e:
            info["error"] = str(e)
            return self._fallback(ctx, info)
        info["llm_ms"] = (time.perf_counter() - t0) * 1000
        timings = resp.get("timings") or {}
        info["tok_s"] = timings.get("predicted_per_second")
        msg = resp["choices"][0]["message"]
        info["raw"] = msg
        for c in parse_tool_calls(msg):
            ok, res = validate(c, ctx)
            if ok:
                info["calls"].append({"id": c["id"], "name": c["name"], "arguments": res})
            else:
                info["rejected"].append({"call": c, "why": res})
        self.assistant_msg = msg
        if info["rejected"] and not info["calls"] and config.LLM_FALLBACK_RULES:
            return self._fallback(ctx, info)
        # 판정(submit)인데 아무것도 안 부르면 학습이 멈추므로 규칙으로 보완
        if ctx["event"] == "submit" and not info["calls"] and config.LLM_FALLBACK_RULES:
            return self._fallback(ctx, info)
        return info

    def _fallback(self, ctx, info):
        calls, reason = rules.decide(ctx)
        info.update(calls=calls, source="rules-fallback", reason=reason)
        return info

    def report(self, ctx, info, results):
        """2단계(④ 보고): 함수 실행 결과를 돌려주고 한 문장 설명을 받는다."""
        if info["source"] != "llm" or not config.LLM_REPORT_ROUND:
            return info.get("reason") or rules.decide(ctx)[1]
        msgs = list(self.messages)
        tcs = []
        for i, c in enumerate(info["calls"]):
            tcs.append({"id": c.get("id") or f"call_{i}", "type": "function",
                        "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}})
        msgs.append({"role": "assistant", "content": "", "tool_calls": tcs})
        for tc, res in zip(tcs, results):
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(res, ensure_ascii=False)})
        try:
            resp = self._post(msgs, tools=False, max_tokens=80)
            return clean_text(resp["choices"][0]["message"].get("content")) or "(보고 없음)"
        except Exception as e:
            return f"(보고 실패: {e})"
