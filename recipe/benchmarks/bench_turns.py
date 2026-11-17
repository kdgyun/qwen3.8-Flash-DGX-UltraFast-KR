#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: time to first token on the next turn of agent and chat sessions.

Run it right after the server starts. After three warmup requests it replays the 14 agent transcripts
of code-prompts.json (from fetch_code_prompts.sh), cut at every assistant turn and sent in order as growing prompts to
/v1/completions, then one Korean chat of the eight KoMT-Bench questions of the bench_iq.py prompt
file, sent turn by turn with its history to /v1/chat/completions. The chat answers are the fixed ones
in ko-session-answers.json, so every configuration replays the same chat. Temperature 0, 16 output
tokens. Standard library only.

    python3 recipe/benchmarks/bench_iq.py --fetch-prompts iq-prompts.json
    bash recipe/benchmarks/fetch_code_prompts.sh --run code-prompts.json
    python3 recipe/benchmarks/bench_turns.py --iq-prompts iq-prompts.json --label ultrafast-kr --out next-turn.json
"""

from __future__ import annotations

import argparse
import http.client
import json
import sys
import time
import urllib.parse
from pathlib import Path

WARMUP = ["Explain how a hash map handles collisions, with an example.", "운영체제에서 프로세스와 스레드의 차이를 설명해 줘.",
          "Write a Python function that merges two sorted lists."]
ASSISTANT = "<|im_start|>assistant\n"


def post(cfg, path: str, body: dict) -> dict:
    u = urllib.parse.urlsplit(cfg.base)
    c = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=cfg.request_timeout)
    t0 = time.perf_counter()
    c.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
    r = c.getresponse()
    ttft, text, usage = None, [], None
    while True:
        line = r.readline()
        if not line:
            break
        line = line.strip()
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            break
        d = json.loads(data)
        if d.get("usage"):
            usage = d["usage"]
        for ch in d.get("choices", []):
            delta = ch.get("delta") or {}
            piece = ch.get("text") or delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning") or ""
            if piece:
                if ttft is None:
                    ttft = time.perf_counter() - t0
                text.append(piece)
    total = time.perf_counter() - t0
    c.close()
    u = usage or {}
    return {"ttft_s": ttft, "total_s": total, "text": "".join(text), "prompt_tokens": u.get("prompt_tokens"),
            "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"), "completion_tokens": u.get("completion_tokens")}


def chat(cfg, messages: list, max_tokens: int, usage: bool = True) -> dict:
    body = {"model": cfg.model, "messages": messages, "max_tokens": max_tokens, "temperature": 0, "stream": True,
            "chat_template_kwargs": {"enable_thinking": False}}
    if usage:
        body["stream_options"] = {"include_usage": True}
    return post(cfg, "/v1/chat/completions", body)


def main() -> int:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--code-prompts", type=Path, default=Path("code-prompts.json"), help="written by fetch_code_prompts.sh")
    ap.add_argument("--iq-prompts", type=Path, default=Path("iq-prompts.json"), help="written by bench_iq.py --fetch-prompts")
    ap.add_argument("--ko-answers", type=Path, default=here / "ko-session-answers.json")
    ap.add_argument("--label", default="")
    ap.add_argument("--out", type=Path, default=Path("next-turn.json"))
    ap.add_argument("--sessions", type=int, default=0, help="first N agent transcripts only (0: all), for a quick check")
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--model", default="qwen")
    ap.add_argument("--request-timeout", type=float, default=900.0)
    cfg = ap.parse_args()
    for w in WARMUP:
        chat(cfg, [{"role": "user", "content": w}], 64, usage=False)
    questions = {q["id"]: q["user"] for q in json.loads(cfg.iq_prompts.read_text(encoding="utf-8"))}
    turns = [(questions[t["id"]], t["a"]) for t in json.loads(cfg.ko_answers.read_text(encoding="utf-8"))["turns"]]
    rows = []
    agents = [p for p in json.loads(cfg.code_prompts.read_text(encoding="utf-8")) if p["kind"] == "agent"]
    for p in agents[:cfg.sessions or None]:
        t = p["prompt_text"]
        tail = t[t.rfind(ASSISTANT) + len(ASSISTANT):]
        starts = [i for i in range(len(t)) if t.startswith(ASSISTANT, i)]
        for turn, i in enumerate(starts):
            r = post(cfg, "/v1/completions", {"model": cfg.model, "prompt": t[:i] + ASSISTANT + tail, "max_tokens": 16,
                                              "temperature": 0, "stream": True, "stream_options": {"include_usage": True}})
            r.pop("text")
            rows.append(dict(r, session=p["id"], kind="agent", turn=turn))
            print(f"{p['id']} turn {turn}: prompt {r['prompt_tokens']} cached {r['cached_tokens']} ttft {r['ttft_s'] or -1:.3f}s", flush=True)
    messages = []
    for turn, (question, answer) in enumerate(turns):
        messages.append({"role": "user", "content": question})
        r = chat(cfg, messages, 16)
        r.pop("text")
        rows.append(dict(r, session="ko-chat", kind="chat", turn=turn))
        print(f"ko-chat turn {turn}: prompt {r['prompt_tokens']} cached {r['cached_tokens']} ttft {r['ttft_s'] or -1:.3f}s", flush=True)
        messages.append({"role": "assistant", "content": answer})
    cfg.out.write_text(json.dumps({"label": cfg.label, "rows": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
