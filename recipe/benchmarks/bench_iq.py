#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: decode speed on evaluation-style prompts, alone and at eight streams.

Uses the first question of each of the eight MT-Bench categories in English and
the same eight questions from KoMT-Bench in Korean. Each prompt runs once with
thinking off and once per listed reasoning effort. Speculative-decoding counters
come from /metrics deltas around each request, so the server must be otherwise
idle. After that, eight workers (the server's --max-num-seqs; --streams sets other
counts) keep sending requests back to back, and the tokens generated in a 40-second window after an
8-second ramp give the aggregate throughput for each language and effort.
Standard library only. The prompt texts are not part of this repository; fetch
them once from the pinned sources:

    python3 recipe/benchmarks/bench_iq.py --fetch-prompts iq-prompts.json
    python3 recipe/benchmarks/bench_iq.py --prompts iq-prompts.json --label v16b-ko --out bench_iq.json
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_lang import metrics  # noqa: E402

MT_BENCH = ("https://raw.githubusercontent.com/lm-sys/FastChat/b494d0c6b4e7935f1764f8439e75da3e66beccc7/"
            "fastchat/llm_judge/data/mt_bench/question.jsonl")
KOMT_BENCH = ("https://huggingface.co/datasets/LGAI-EXAONE/KoMT-Bench/resolve/"
              "e240c8154aee230b48d5e716e9c23759f4d72c64/raw/question_ko.jsonl")
HANGUL = re.compile("[가-힣]")


def fetch_prompts(out: Path) -> None:
    def lines(url):
        with urllib.request.urlopen(url, timeout=60) as resp:
            return [json.loads(x) for x in resp.read().decode("utf-8").splitlines() if x.strip()]
    en = {q["question_id"]: q for q in lines(MT_BENCH)}
    ko = {q["question_id"]: q for q in lines(KOMT_BENCH)}
    first = {}
    for qid in sorted(en):
        first.setdefault(en[qid]["category"], qid)
    prompts = []
    for category, qid in first.items():
        if ko[qid]["category"] != category:
            raise SystemExit(f"question {qid}: category {ko[qid]['category']} in KoMT-Bench, {category} in MT-Bench")
        prompts.append({"id": f"en-{qid}", "lang": "en", "category": category, "user": en[qid]["turns"][0]})
        prompts.append({"id": f"ko-{qid}", "lang": "ko", "category": category, "user": ko[qid]["turns"][0]})
    out.write_text(json.dumps(prompts, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out}: {len(prompts)} prompts")


def body(cfg, user: str, effort: str, max_tokens: int, usage_each_chunk: bool = False) -> bytes:
    options = {"include_usage": True}
    if usage_each_chunk:
        options["continuous_usage_stats"] = True
    kwargs = {"reasoning_effort": effort} if effort != "off" else {"enable_thinking": False}
    return json.dumps({"model": cfg.model, "messages": [{"role": "user", "content": user}], "max_tokens": max_tokens,
                       "stream": True, "stream_options": options, "chat_template_kwargs": kwargs}).encode()


def post(cfg, data: bytes):
    req = urllib.request.Request(cfg.base + "/v1/chat/completions", data=data,
                                 headers={"Content-Type": "application/json", "Accept": "text/event-stream"})
    return urllib.request.urlopen(req, timeout=cfg.request_timeout)


def chat(cfg, user: str, effort: str, max_tokens: int) -> dict:
    m0 = metrics(cfg.base)
    t0 = time.perf_counter()
    first = last = None
    usage, reasoning, content = {}, [], []
    with post(cfg, body(cfg, user, effort, max_tokens)) as resp:
        for raw in resp:
            line = raw.decode().strip()
            if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                continue
            chunk = json.loads(line[5:])
            usage = chunk.get("usage") or usage
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                r = delta.get("reasoning") or delta.get("reasoning_content") or ""
                c = delta.get("content") or ""
                if r or c:
                    now = time.perf_counter() - t0
                    first = now if first is None else first
                    last = now
                reasoning.append(r)
                content.append(c)
    m1 = metrics(cfg.base)
    drafts = m1["num_drafts"] - m0["num_drafts"]
    accepted = m1["num_accepted_tokens"] - m0["num_accepted_tokens"]
    n = usage.get("completion_tokens", 0)
    r, c = "".join(reasoning), "".join(content)
    return {"ttft_s": first, "completion_tokens": n,
            "decode_tok_s": (n - 1) / (last - first) if n > 1 and first is not None and last > first else None,
            "tokens_per_step": 1.0 + accepted / drafts if drafts else None,
            "reasoning_chars": len(r), "content_chars": len(c),
            "reasoning_hangul": bool(HANGUL.search(r)), "content_hangul": bool(HANGUL.search(c)),
            "reasoning": r, "content": c}


def worker(cfg, wid, prompts, effort, max_tokens, deadline, rec):
    """Send requests back to back; record (time, request, tokens so far) for every chunk."""
    i = wid
    while time.perf_counter() < deadline:
        p = prompts[i % len(prompts)]
        key = (wid, i)
        i += 1
        try:
            with post(cfg, body(cfg, p["user"], effort, max_tokens, usage_each_chunk=True)) as resp:
                for raw in resp:
                    line = raw.decode().strip()
                    if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                        continue
                    usage = json.loads(line[5:]).get("usage")
                    if usage:
                        rec.append((time.perf_counter(), key, usage.get("completion_tokens", 0)))
                    if time.perf_counter() >= deadline:
                        break  # closing the stream aborts the request on the server
        except Exception as exc:  # noqa: BLE001
            rec.append((time.perf_counter(), key, -1))
            print(f"stream error: {exc}", flush=True)


def aggregate(cfg, prompts, lang, effort, max_tokens) -> dict:
    subset = [p for p in prompts if p["lang"] == lang]
    rec: list = []
    t0 = time.perf_counter()
    ta, tb = t0 + cfg.ramp, t0 + cfg.ramp + cfg.window
    threads = [threading.Thread(target=worker, args=(cfg, w, subset, effort, max_tokens, tb, rec), daemon=True)
               for w in range(cfg.streams)]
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
    return {"lang": lang, "mode": effort, "streams": cfg.streams, "window_s": cfg.window, "tokens": tokens,
            "tok_s": tokens / cfg.window, "tokens_per_step": 1.0 + accepted / drafts if drafts else None,
            "requests": len(seen), "errors": sum(1 for _, _, n in rec if n < 0)}


def summarize(rows, lang, mode=None) -> dict:
    sel = [x for x in rows if x["lang"] == lang and (mode is None or x["mode"] == mode) and x["decode_tok_s"]]
    return {"n": len(sel), "decode_mean": statistics.mean(x["decode_tok_s"] for x in sel) if sel else None,
            "tps_mean": statistics.mean(x["tokens_per_step"] for x in sel if x["tokens_per_step"]) if sel else None,
            "tokens": sum(x["completion_tokens"] for x in sel)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fetch-prompts", type=Path, help="write the 16 prompts from the pinned sources and exit")
    ap.add_argument("--prompts", type=Path)
    ap.add_argument("--label", default="")
    ap.add_argument("--out", type=Path, default=Path("bench_iq.json"))
    ap.add_argument("--modes", default="off:700,xhigh:1000", help="effort:max_tokens list (off, low, medium, xhigh)")
    ap.add_argument("--parallel", default="ko-off,en-off,ko-xhigh,en-xhigh", help="lang-effort list, empty to skip")
    ap.add_argument("--streams", default="8", help="worker counts for the parallel phases, comma-separated (for example 1,2,4,8)")
    ap.add_argument("--no-single", action="store_true", help="skip the single-request pass")
    ap.add_argument("--ramp", type=float, default=8.0)
    ap.add_argument("--window", type=float, default=40.0)
    ap.add_argument("--keep-text", action="store_true", help="keep the generated text in the output file")
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--model", default="qwen")
    ap.add_argument("--request-timeout", type=float, default=900.0)
    cfg = ap.parse_args()
    if cfg.fetch_prompts:
        fetch_prompts(cfg.fetch_prompts)
        return 0
    if not cfg.prompts:
        ap.error("--prompts is required (create it with --fetch-prompts)")
    prompts = json.loads(cfg.prompts.read_text(encoding="utf-8"))
    modes = [(m.split(":")[0], int(m.split(":")[1])) for m in cfg.modes.split(",")]
    stream_counts = [int(x) for x in cfg.streams.split(",")]
    chat(cfg, "Reply with OK.", "off", 16)  # warmup
    rows = []
    for p in [] if cfg.no_single else prompts:
        for effort, max_tokens in modes:
            r = chat(cfg, p["user"], effort, max_tokens)
            if not cfg.keep_text:
                r.pop("reasoning"); r.pop("content")
            r.update({"id": p["id"], "lang": p["lang"], "category": p["category"], "mode": effort})
            rows.append(r)
            print(f"{p['id']:7s} {effort:6s} {r['decode_tok_s'] or 0:6.1f} tok/s  tokens/step {r['tokens_per_step'] or 0:.2f}  "
                  f"tokens {r['completion_tokens']}", flush=True)
    parallel = []
    for cfg.streams in stream_counts:
        for phase in [x for x in cfg.parallel.split(",") if x]:
            lang, effort = phase.split("-")
            r = aggregate(cfg, prompts, lang, effort, dict(modes).get(effort, 700))
            parallel.append(r)
            print(f"{cfg.streams} streams {lang}-{effort:6s} {r['tok_s']:6.1f} tok/s  tokens/step {r['tokens_per_step'] or 0:.2f}  "
                  f"requests {r['requests']}  errors {r['errors']}", flush=True)
    summary = {f"{lang}-{effort}": summarize(rows, lang, effort) for lang in ("en", "ko") for effort, _ in modes}
    summary.update({lang: summarize(rows, lang) for lang in ("en", "ko")})
    cfg.out.write_text(json.dumps({"label": cfg.label, "modes": modes, "summary": summary, "parallel": parallel, "rows": rows},
                                  ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for key, v in summary.items():
        print(f"{cfg.label} {key:9s} n={v['n']:2d} decode {v['decode_mean'] or 0:5.1f} tok/s, tokens/step {v['tps_mean'] or 0:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
