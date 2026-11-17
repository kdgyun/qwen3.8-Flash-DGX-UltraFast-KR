#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: rebuild code-prompts.json, the 48 coding prompts of bench_code.py, from pinned public datasets.

The prompts were drawn, with a fixed seed, from the coding, function-calling and agent prompts made
for the MTP drafter training, and held out from it. This replays that draw exactly: it downloads the
dataset files pinned in code-prompts.lock.json (about 850 MB, checked by sha256 and kept in --cache),
rebuilds every record in the same order with the same random draws, renders the 48 listed prompts
with the model's chat template and checks each against the lock (settings, token count, sha256).
Run it in the serving image, which has the pinned transformers; pyarrow is the only extra package
(recipe/benchmarks/fetch_code_prompts.sh does both). The dataset text is not stored in this
repository.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import urllib.request
from pathlib import Path

CODE_SYS = [
    "You are a coding assistant. Solve the user's request carefully and explain the result briefly.",
    "You are an expert software engineer. Write correct, idiomatic code and explain the key decisions concisely.",
    "You are a helpful programming assistant.",
    "You are a senior developer reviewing and writing production code. Be precise and include tests when useful.",
]
KO_SYS = [
    "당신은 숙련된 소프트웨어 엔지니어입니다. 요청을 정확히 해결하고 핵심만 간단히 설명하세요.",
    "You are a coding assistant. Solve the user's request carefully and explain the result briefly.",
    "너는 코딩을 도와주는 어시스턴트야. 코드는 정확하게 쓰고, 설명은 한국어로 짧게 해.",
]
AGENT_TOOLS = [
    {"type": "function", "function": {"name": "Bash", "description": "Run a shell command in the repository and return stdout and stderr.",
        "parameters": {"type": "object", "properties": {"command": {"type": "string", "description": "The command to run"},
                                                        "timeout": {"type": "integer", "description": "Timeout in seconds"}}, "required": ["command"]}}},
    {"type": "function", "function": {"name": "Read", "description": "Read a file from the repository with line numbers.",
        "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}},
                       "required": ["file_path"]}}},
    {"type": "function", "function": {"name": "Edit", "description": "Replace an exact string in a file with a new string.",
        "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}},
                       "required": ["file_path", "old_string", "new_string"]}}},
    {"type": "function", "function": {"name": "Grep", "description": "Search file contents with a regular expression.",
        "parameters": {"type": "object", "properties": {"pattern": {"type": "string"}, "path": {"type": "string"}, "glob": {"type": "string"}},
                       "required": ["pattern"]}}},
]
MAX_PROMPT_TOKENS = 6000


def fetch(name: str, src: dict, cache: Path) -> Path:
    """Download one pinned dataset file into the cache, or reuse it, and check its sha256."""
    dst = cache / (name + Path(src["path"]).suffix)
    if not dst.exists():
        url = f"https://huggingface.co/datasets/{src['repo']}/resolve/{src['revision']}/{src['path']}"
        tmp = dst.with_suffix(dst.suffix + ".tmp")
        with urllib.request.urlopen(url, timeout=600) as r, open(tmp, "wb") as f:
            while True:
                b = r.read(1 << 22)
                if not b:
                    break
                f.write(b)
        tmp.replace(dst)
    h = hashlib.sha256()
    with open(dst, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    if h.hexdigest() != src["sha256"]:
        raise SystemExit(f"{dst}: sha256 does not match the lock; delete it and run again")
    print(f"{name}: {src['repo']}@{src['revision'][:10]} ok", flush=True)
    return dst


def jsonl(path: Path) -> list:
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def json_objects(text: str) -> list:
    dec, i, out = json.JSONDecoder(), 0, []
    while True:
        j = text.find("{", i)
        if j < 0:
            return out
        try:
            obj, k = dec.raw_decode(text, j)
            out.append(obj)
            i = k
        except json.JSONDecodeError:
            i = j + 1


def records(lock: dict, cache: Path) -> tuple[list, random.Random]:
    """Rebuild the training prompt records in their original order, with the original random draws."""
    import pyarrow.parquet as pq

    src = {k: fetch(k, v, cache) for k, v in lock["sources"].items()}
    rnd = random.Random(lock["seed"])

    def pick(xs, n):
        xs = list(xs)
        rnd.shuffle(xs)
        return xs[:n]

    recs = []
    oss = [r["problem"] for r in jsonl(src["magic_oss"]) if 100 <= len(r.get("problem", "")) <= 6000]
    evo = [r["instruction"] for r in jsonl(src["magic_evol"]) if 60 <= len(r.get("instruction", "")) <= 6000]
    o, e = pick(oss, 1200), pick(evo, 1200)
    for i, q in enumerate(o[:800] + e[:800]):
        tools = AGENT_TOOLS if rnd.random() < 0.3 else None
        recs.append({"kind": "code", "lang": "en", "src": "magic_oss" if i < 800 else "magic_evol",
                     "messages": [{"role": "system", "content": rnd.choice(CODE_SYS)}, {"role": "user", "content": q}], "tools": tools})
    for i, q in enumerate(o[800:1200] + e[800:1200]):
        tools = AGENT_TOOLS if rnd.random() < 0.3 else None
        recs.append({"kind": "code_ko", "lang": "ko", "src": "magic_oss" if i < 400 else "magic_evol",
                     "messages": [{"role": "system", "content": rnd.choice(KO_SYS)},
                                  {"role": "user", "content": q + "\n\n한국어로 답해 줘."}], "tools": tools})
    gl = []
    for r in json.load(open(src["glaive"], encoding="utf-8")):
        sysm, chat = r.get("system", ""), r.get("chat", "")
        if "Use them if required" not in sysm or "USER:" not in chat:
            continue
        fns = [f for f in json_objects(sysm.split("Use them if required", 1)[1]) if isinstance(f, dict) and "name" in f]
        user = chat.split("ASSISTANT:")[0].replace("USER:", "", 1).strip()
        if fns and 10 <= len(user) <= 2000:
            gl.append((user, [{"type": "function", "function": f} for f in fns]))
    for user, tools in pick(gl, 300):
        recs.append({"kind": "func", "lang": "en", "src": "glaive", "messages": [{"role": "user", "content": user}], "tools": tools})
    he = []
    for r in json.load(open(src["hermes"], encoding="utf-8")):
        conv = r.get("conversations") or []
        if len(conv) < 2 or "<tools>" not in conv[0].get("value", ""):
            continue
        body = conv[0]["value"].split("<tools>", 1)[1].split("</tools>", 1)[0]
        tools = []
        for t in json_objects(body):
            if isinstance(t, dict) and "function" in t:
                tools.append({"type": "function", "function": t["function"]})
            elif isinstance(t, dict) and "name" in t:
                tools.append({"type": "function", "function": t})
        user = conv[1].get("value", "")
        if tools and 10 <= len(user) <= 3000:
            he.append((user, tools))
    for user, tools in pick(he, 300):
        recs.append({"kind": "func", "lang": "en", "src": "hermes", "messages": [{"role": "user", "content": user}], "tools": tools})

    def cut_conv(msgs, max_turns=40):
        idx = [i for i, m in enumerate(msgs) if m["role"] == "assistant" and i >= 2]
        if not idx:
            return None
        i = rnd.choice(idx)
        hist = msgs[:i]
        if len(hist) > max_turns:
            hist = hist[:2] + hist[-(max_turns - 2):]
            if hist[2]["role"] == "user" and hist[1]["role"] == "user":
                hist = hist[:2] + hist[3:]
        return hist

    sw = []
    for row in pq.read_table(src["swe_agent"], columns=["trajectory"]).column("trajectory").to_pylist():
        msgs = []
        for x in row:
            if x["role"] == "system":
                msgs.append({"role": "system", "content": x.get("system_prompt") or ""})
            elif x.get("text"):
                msgs.append({"role": "assistant" if x["role"] == "ai" else "user", "content": x["text"]})
        h = cut_conv(msgs)
        if h:
            sw.append(h)
    for h in pick(sw, 500):
        recs.append({"kind": "agent", "lang": "en", "src": "swe_agent", "messages": h, "tools": None})
    ca = []
    for conv in pq.read_table(src["code_act"], columns=["conversations"]).column("conversations").to_pylist():
        msgs = [{"role": m["role"], "content": m["content"]} for m in conv if m.get("content")]
        h = cut_conv(msgs)
        if h:
            ca.append(h)
    for h in pick(ca, 200):
        recs.append({"kind": "agent", "lang": "en", "src": "code_act", "messages": h, "tools": None})
    for r in recs:  # think level: xhigh 50%, low 25%, non-think 25%
        u = rnd.random()
        r["effort"] = "xhigh" if u < 0.5 else ("low" if u < 0.75 else "off")
    return recs, rnd


def render(tok, r: dict) -> tuple[str, int]:
    kw = {"reasoning_effort": r["effort"]} if r["effort"] != "off" else {"enable_thinking": False}
    msgs = r["messages"]
    while True:
        text = tok.apply_chat_template(msgs, tools=r["tools"], tokenize=False, add_generation_prompt=True, **kw)
        n = len(tok(text, add_special_tokens=False)["input_ids"])
        if n <= MAX_PROMPT_TOKENS or len(msgs) <= 3:
            return text, n
        msgs = msgs[:2] + msgs[4:]  # drop the oldest pair of turns


def main() -> None:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lock", type=Path, default=here / "code-prompts.lock.json")
    ap.add_argument("--model", type=Path, required=True, help="model directory with the tokenizer and chat template")
    ap.add_argument("--cache", type=Path, required=True, help="directory for the downloaded dataset files")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    from transformers import AutoTokenizer

    lock = json.loads(a.lock.read_text(encoding="utf-8"))
    a.cache.mkdir(parents=True, exist_ok=True)
    recs, _ = records(lock, a.cache)
    tok = AutoTokenizer.from_pretrained(str(a.model))
    out = []
    for want in lock["prompts"]:
        r = recs[int(want["id"].split("-")[1])]
        got = {k: r[k] for k in ("kind", "lang", "src", "effort")}
        if got != {k: want[k] for k in got}:
            raise SystemExit(f"{want['id']}: rebuilt settings {got} differ from the lock")
        text, n = render(tok, r)
        if n != want["prompt_tokens"] or hashlib.sha256(text.encode()).hexdigest() != want["sha256"]:
            raise SystemExit(f"{want['id']}: rebuilt prompt differs from the lock ({n} tokens)")
        out.append({"id": want["id"], "kind": r["kind"], "lang": r["lang"], "src": r["src"], "effort": r["effort"],
                    "prompt_tokens": n, "prompt_text": text})
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {a.out}: {len(out)} prompts, all match the lock")


if __name__ == "__main__":
    main()
