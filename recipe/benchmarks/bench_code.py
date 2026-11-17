#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: decode speed on coding, function-calling and agent prompts, alone and at eight streams.

code-prompts.json (from fetch_code_prompts.sh) holds 48 prompts held out from the MTP drafter training: 14 coding, 12 coding with a
Korean answer, 8 function calling and 14 agent next turns, already rendered with the model's chat
template (system text, tools, earlier turns and the think level). Each prompt goes once to
/v1/completions with the server's default sampling (max_tokens 700 non-think, 1,000 with thinking).
Then eight workers keep sending one group's prompts back to back (code: coding and function calling,
agent: agent next turns) and the tokens generated in a 40-second window after an 8-second ramp give
the total throughput. Speculative-decoding counters come from /metrics deltas, so the server must be
otherwise idle. Standard library only.

    bash recipe/benchmarks/fetch_code_prompts.sh --run code-prompts.json
    python3 recipe/benchmarks/bench_code.py --label ultrafast-kr --out bench_code.json
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_lang import metrics  # noqa: E402

MAX_TOKENS = {"off": 700, "low": 1000, "xhigh": 1000}
GROUPS = {"code": ("code", "code_ko", "func"), "agent": ("agent",)}


def request(cfg, p, continuous=False):
    body = {"model": cfg.model, "prompt": p["prompt_text"], "max_tokens": MAX_TOKENS[p["effort"]], "stream": True,
            "stream_options": {"include_usage": True, "continuous_usage_stats": continuous}}
    return urllib.request.Request(cfg.base.rstrip("/") + "/v1/completions", data=json.dumps(body).encode(),
                                  headers={"Content-Type": "application/json", "Accept": "text/event-stream"})


def events(resp):
    for raw in resp:
        line = raw.decode().strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        yield json.loads(data)


def one(cfg, p) -> dict:
    m0 = metrics(cfg.base)
    t0 = time.perf_counter()
    first = last = None
    usage, text = {}, []
    with urllib.request.urlopen(request(cfg, p), timeout=cfg.request_timeout) as resp:
        for chunk in events(resp):
            usage = chunk.get("usage") or usage
            for ch in chunk.get("choices") or []:
                t = ch.get("text") or ""
                if t:
                    now = time.perf_counter() - t0
                    first = now if first is None else first
                    last = now
                    text.append(t)
    m1 = metrics(cfg.base)
    drafts = m1["num_drafts"] - m0["num_drafts"]
    accepted = m1["num_accepted_tokens"] - m0["num_accepted_tokens"]
    n = usage.get("completion_tokens", 0)
    return {"ttft_s": first, "completion_tokens": n, "prompt_tokens": usage.get("prompt_tokens"),
            "decode_tok_s": (n - 1) / (last - first) if n > 1 and first is not None and last > first else None,
            "tokens_per_step": 1.0 + accepted / drafts if drafts else None, "text": "".join(text)}


def worker(cfg, wid, plist, deadline, rec):
    i = wid
    while time.perf_counter() < deadline:
        p = plist[i % len(plist)]
        key = (wid, i)
        i += 1
        try:
            with urllib.request.urlopen(request(cfg, p, continuous=True), timeout=cfg.request_timeout) as resp:
                for chunk in events(resp):
                    u = chunk.get("usage")
                    if u:
                        rec.append((time.perf_counter(), key, u.get("completion_tokens", 0)))
                    if time.perf_counter() >= deadline:
                        break  # closing the stream aborts the request on the server
        except Exception as exc:  # noqa: BLE001
            rec.append((time.perf_counter(), key, -1))
            print(f"stream error: {exc}", flush=True)


def aggregate(cfg, prompts, group) -> dict:
    plist = [p for p in prompts if p["kind"] in GROUPS[group]]
    rec: list = []
    t0 = time.perf_counter()
    ta, tb = t0 + cfg.ramp, t0 + cfg.ramp + cfg.window
    threads = [threading.Thread(target=worker, args=(cfg, w, plist, tb, rec), daemon=True) for w in range(cfg.streams)]
    for t in threads:
        t.start()
    time.sleep(max(0.0, ta - time.perf_counter()))
    ma = metrics(cfg.base)
    time.sleep(max(0.0, tb - time.perf_counter()))
    mb = metrics(cfg.base)
    for t in threads:
        t.join(timeout=120)
    time.sleep(5)  # let the aborted requests drain
    seen: dict = {}
    for ts, key, n in sorted(rec):
        if n < 0:
            continue
        a, b = seen.get(key, (0, 0))
        seen[key] = (n if ts <= ta else a, n if ts <= tb else b)
    tokens = sum(b - a for a, b in seen.values())
    drafts = mb["num_drafts"] - ma["num_drafts"]
    accepted = mb["num_accepted_tokens"] - ma["num_accepted_tokens"]
    return {"group": group, "streams": cfg.streams, "window_s": cfg.window, "tokens": tokens, "tok_s": tokens / cfg.window,
            "tokens_per_step": 1.0 + accepted / drafts if drafts else None, "requests": len(seen),
            "errors": sum(1 for _, _, n in rec if n < 0)}


def summarize(sel) -> dict:
    sel = [x for x in sel if x["decode_tok_s"]]
    tps = [x["tokens_per_step"] for x in sel if x["tokens_per_step"]]
    return {"n": len(sel), "decode_mean": statistics.mean(x["decode_tok_s"] for x in sel) if sel else None,
            "tps_mean": statistics.mean(tps) if tps else None,
            "ttft_median_s": statistics.median(x["ttft_s"] for x in sel) if sel else None,
            "tokens": sum(x["completion_tokens"] for x in sel)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--prompts", type=Path, default=Path("code-prompts.json"), help="written by fetch_code_prompts.sh")
    ap.add_argument("--label", default="")
    ap.add_argument("--out", type=Path, default=Path("bench_code.json"))
    ap.add_argument("--limit", type=int, default=0, help="first N prompts of each kind only (0: all), for a quick check")
    ap.add_argument("--parallel", default="code,agent", help="group list for the parallel phase, empty to skip")
    ap.add_argument("--streams", type=int, default=8)
    ap.add_argument("--ramp", type=float, default=8.0)
    ap.add_argument("--window", type=float, default=40.0)
    ap.add_argument("--keep-text", action="store_true", help="keep the generated text in the output file")
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--model", default="qwen")
    ap.add_argument("--request-timeout", type=float, default=900.0)
    cfg = ap.parse_args()
    prompts = json.loads(cfg.prompts.read_text(encoding="utf-8"))
    if cfg.limit:
        prompts = [p for k in ("code", "code_ko", "func", "agent") for p in [q for q in prompts if q["kind"] == k][:cfg.limit]]
    one(cfg, {"prompt_text": "Reply with OK.", "effort": "off"})  # warmup
    rows = []
    for p in prompts:
        r = one(cfg, p)
        if not cfg.keep_text:
            r.pop("text")
        r.update({k: p[k] for k in ("id", "kind", "lang", "src", "effort")})
        rows.append(r)
        print(f"{p['id']} {p['kind']:7s} {p['effort']:5s} prompt {r['prompt_tokens']:5d} {r['decode_tok_s'] or 0:6.1f} tok/s  "
              f"tokens/step {r['tokens_per_step'] or 0:.2f}  tokens {r['completion_tokens']}", flush=True)
    parallel = []
    for group in [g for g in cfg.parallel.split(",") if g]:
        r = aggregate(cfg, prompts, group)
        parallel.append(r)
        print(f"{cfg.streams} streams {group:5s} {r['tok_s']:6.1f} tok/s  tokens/step {r['tokens_per_step'] or 0:.2f}  "
              f"requests {r['requests']}  errors {r['errors']}", flush=True)
    summary = {k: summarize([x for x in rows if x["kind"] == k]) for k in ("code", "code_ko", "func", "agent")}
    summary.update({g: summarize([x for x in rows if x["kind"] in ks]) for g, ks in GROUPS.items()})
    summary["all"] = summarize(rows)
    cfg.out.write_text(json.dumps({"label": cfg.label, "max_tokens": MAX_TOKENS, "summary": summary, "parallel": parallel,
                                   "rows": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for k, v in summary.items():
        print(f"{cfg.label} {k:7s} n={v['n']:2d} decode {v['decode_mean'] or 0:5.1f} tok/s, tokens/step {v['tps_mean'] or 0:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
