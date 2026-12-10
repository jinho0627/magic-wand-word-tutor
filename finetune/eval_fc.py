"""Jetson llama-server 로 튜닝 전/후 함수 호출 정확도 + 속도 측정 (같은 test.jsonl).

  # 1) 기본 모델 서버 띄우고
  python finetune/eval_fc.py --tag base  --url http://127.0.0.1:8080/v1/chat/completions
  # 2) 튜닝 모델 서버로 바꿔 띄우고
  python finetune/eval_fc.py --tag tuned
결과: finetune/results/<tag>.json (지표), <tag>_pred.jsonl (샘플별 예측)
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fc_metrics import parse_text_calls, summarize  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--url", default="http://127.0.0.1:8080/v1/chat/completions")
    ap.add_argument("--test", default=str(HERE / "data" / "test.jsonl"))
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.test, encoding="utf-8")]
    if a.limit:
        rows = rows[:a.limit]
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    pairs, lat, tps = [], [], []
    with open(out_dir / f"{a.tag}_pred.jsonl", "w", encoding="utf-8") as f:
        for i, r in enumerate(rows):
            body = {"messages": r["messages"][:2], "tools": r["tools"], "tool_choice": "auto", "temperature": 0,
                    "max_tokens": 256, "chat_template_kwargs": {"enable_thinking": False}}
            t0 = time.perf_counter()
            resp = requests.post(a.url, json=body, timeout=120).json()
            lat.append((time.perf_counter() - t0) * 1000)
            if (resp.get("timings") or {}).get("predicted_per_second"):
                tps.append(resp["timings"]["predicted_per_second"])
            msg = resp["choices"][0]["message"]
            pred = []
            for tc in msg.get("tool_calls") or []:
                args = tc["function"].get("arguments") or "{}"
                try:
                    args = json.loads(args) if isinstance(args, str) else args
                except json.JSONDecodeError:
                    args = {"__raw__": args}
                pred.append({"name": tc["function"]["name"], "arguments": args})
            if not pred:
                pred = parse_text_calls(msg.get("content"))
            pairs.append((pred, r["expected"]))
            f.write(json.dumps({"id": r["id"], "pred": pred, "expected": r["expected"]}, ensure_ascii=False) + "\n")
            print(f"\r{i + 1}/{len(rows)}", end="", flush=True)
    m = summarize(pairs)
    m.update(tag=a.tag, latency_ms_mean=statistics.mean(lat), latency_ms_p50=statistics.median(lat),
             tok_per_s=statistics.mean(tps) if tps else None)
    (out_dir / f"{a.tag}.json").write_text(json.dumps(m, indent=2))
    print("\n" + json.dumps(m, indent=2))


if __name__ == "__main__":
    main()
