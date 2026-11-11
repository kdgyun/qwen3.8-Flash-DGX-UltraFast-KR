#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: single-stream decode speed and MTP acceptance by output language.

Runs English code, a Korean explanation and a Korean bullet-style report, each with
thinking at low effort and with thinking off, plus one tool-call check. Each case
runs --runs times after one warmup; the report gives medians. Speculative-decoding
counters come from /metrics deltas around each request, as in bench_agent.py, so
the server must be otherwise idle. Standard library only.

    python3 recipe/benchmarks/bench_lang.py --label v16b-ko --out bench_lang.json
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
import urllib.request

SPEC = ("num_drafts", "num_draft_tokens", "num_accepted_tokens")

EN_CODE = ("Write a complete Python module implementing an LRU cache class with type hints, "
           "docstrings, and a set of unittest tests.")
KO_EXPLAIN = ("한국어로 답해 주세요. 데이터베이스 쿼리가 갑자기 느려졌을 때 원인을 찾는 순서와 "
              "해결 방법을 실무자 입장에서 자세히 설명해 주세요.")
KO_REPORT = ("다음 내용을 한국어 개조식(음슴체) 보고서로 정리해 주세요. 제목, 현상, 원인, 조치, 남은 일 순서로 씁니다. "
             "내용: 지난주 배포 뒤 일부 사용자의 로그인 세션이 30분마다 끊겼습니다. 원인은 세션 저장소의 만료 시간 "
             "설정이 1시간에서 30분으로 바뀐 것이었습니다. 설정을 되돌리고 만료 경보를 추가했습니다. 다른 서비스에 "
             "같은 설정이 있는지 점검해야 합니다.")
SYS_CODE = "You are a coding assistant. Solve the user's request carefully and explain the result briefly."
TOOLS = [{"type": "function", "function": {
    "name": "get_weather", "description": "도시의 현재 날씨를 조회한다",
    "parameters": {"type": "object", "properties": {"city": {"type": "string", "description": "도시 이름"}},
                   "required": ["city"]}}}]

CASES = [
    ("en_code", "English code", [{"role": "system", "content": SYS_CODE}, {"role": "user", "content": EN_CODE}]),
    ("ko_explain", "Korean explanation", [{"role": "user", "content": KO_EXPLAIN}]),
    ("ko_report", "Korean bullet report", [{"role": "user", "content": KO_REPORT}]),
]


def metrics(base: str) -> dict:
    with urllib.request.urlopen(base + "/metrics", timeout=30) as resp:
        text = resp.read().decode()
    out = {}
    for key in SPEC:
        vals = re.findall(r"^vllm:spec_decode_%s_total(?:\{[^}]*\})? ([0-9.e+]+)$" % key, text, re.M)
        out[key] = sum(float(v) for v in vals)
    return out


def chat(cfg, messages, think: bool, tools=None) -> dict:
    body = {"model": cfg.model, "messages": messages, "max_tokens": cfg.max_tokens, "stream": True,
            "stream_options": {"include_usage": True},
            "chat_template_kwargs": {"reasoning_effort": cfg.effort} if think else {"enable_thinking": False}}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(cfg.base + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Accept": "text/event-stream"})
    m0 = metrics(cfg.base)
    t0 = time.perf_counter()
    first = last = None
    usage, content, calls = {}, [], {}
    with urllib.request.urlopen(req, timeout=cfg.request_timeout) as resp:
        for raw in resp:
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            chunk = json.loads(data)
            usage = chunk.get("usage") or usage
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                piece = (delta.get("reasoning") or delta.get("reasoning_content") or "") + (delta.get("content") or "")
                if piece or delta.get("tool_calls"):
                    now = time.perf_counter() - t0
                    first = now if first is None else first
                    last = now
                content.append(delta.get("content") or "")
                for call in delta.get("tool_calls") or []:
                    entry = calls.setdefault(call.get("index", 0), {"name": "", "arguments": ""})
                    fn = call.get("function") or {}
                    entry["name"] += fn.get("name") or ""
                    entry["arguments"] += fn.get("arguments") or ""
    total = time.perf_counter() - t0
    m1 = metrics(cfg.base)
    drafts = m1["num_drafts"] - m0["num_drafts"]
    accepted = m1["num_accepted_tokens"] - m0["num_accepted_tokens"]
    n = usage.get("completion_tokens", 0)
    rate = (n - 1) / (last - first) if n > 1 and first is not None and last > first else None
    return {"ttft_s": first, "total_s": total, "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": n, "decode_tok_s": rate,
            "tokens_per_step": 1.0 + accepted / drafts if drafts else None,
            "acceptance": accepted / (m1["num_draft_tokens"] - m0["num_draft_tokens"])
            if m1["num_draft_tokens"] > m0["num_draft_tokens"] else None,
            "content_head": "".join(content)[:400], "tool_calls": list(calls.values())}


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def main() -> int:
    ap = argparse.ArgumentParser(description="decode speed and MTP acceptance by output language")
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--model", default="qwen")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=1000)
    ap.add_argument("--effort", default="low")
    ap.add_argument("--request-timeout", type=float, default=900.0)
    ap.add_argument("--label", default="")
    ap.add_argument("--out", default="bench_lang.json")
    cfg = ap.parse_args()

    chat(cfg, [{"role": "user", "content": "Reply with OK."}], think=False)  # warmup
    rows, samples = [], {}
    print(f"bench_lang {cfg.label}: {cfg.runs} runs per case, max_tokens {cfg.max_tokens}", flush=True)
    for key, name, messages in CASES:
        for think in (True, False):
            tag = f"{key}_{'think' if think else 'nothink'}"
            runs = [chat(cfg, messages, think) for _ in range(cfg.runs)]
            samples[tag] = runs
            row = {"case": tag, "name": name, "thinking": cfg.effort if think else "off",
                   "decode_tok_s": median([r["decode_tok_s"] for r in runs]),
                   "tokens_per_step": median([r["tokens_per_step"] for r in runs]),
                   "acceptance": median([r["acceptance"] for r in runs]),
                   "ttft_s": median([r["ttft_s"] for r in runs]),
                   "completion_tokens": median([r["completion_tokens"] for r in runs])}
            rows.append(row)
            print(f"  {tag:20s} {row['decode_tok_s']:6.1f} tok/s  tokens/step {row['tokens_per_step']:.2f}  "
                  f"ttft {row['ttft_s']:.2f}s  tokens {row['completion_tokens']:.0f}", flush=True)
    tool_runs = [chat(cfg, [{"role": "user", "content": "서울 날씨 알려줘."}], think=True, tools=TOOLS)
                 for _ in range(cfg.runs)]
    samples["tool_call"] = tool_runs
    ok = sum(1 for r in tool_runs if r["tool_calls"] and r["tool_calls"][0]["name"] == "get_weather"
             and re.search("서울|Seoul", r["tool_calls"][0]["arguments"]))
    print(f"  tool_call            {ok}/{len(tool_runs)} correct, median {median([r['total_s'] for r in tool_runs]):.2f}s",
          flush=True)
    with open(cfg.out, "w", encoding="utf-8") as fh:
        json.dump({"label": cfg.label, "model": cfg.model, "runs": cfg.runs, "max_tokens": cfg.max_tokens,
                   "effort": cfg.effort, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                   "summary": rows, "tool_call_ok": ok, "tool_call_runs": len(tool_runs), "samples": samples},
                  fh, ensure_ascii=False, indent=1)
    print(f"wrote {cfg.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
