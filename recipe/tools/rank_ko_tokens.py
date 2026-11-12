#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: rank token ids by frequency in ten public Korean datasets.

Reads recipe/tools/ko_corpus.json, downloads each pinned file into a cache
directory unless it is already there, and checks its sha256. In every file it
tokenizes the model-answer text with the tokenizer of the pinned checkpoint:
assistant turns of conversation datasets, the answer column of instruction
datasets and the body of encyclopedia, textbook and web datasets. Every tenth
row is held out, and the first 40 million characters of the remaining rows are
counted. Each dataset's counts are turned into frequencies, and the ten are
averaged with equal weight, so no single large dataset dominates the ranking.

The output lists every token id with a nonzero average frequency, highest
first, ties broken by the lower id. build_draft_vocab_ko.py turns the ranking
into the v16b-ko draft vocabulary.

Needs tokenizers, pyarrow and numpy, for example in a scratch venv:

    python3 -m venv /tmp/ko-rank && /tmp/ko-rank/bin/pip install tokenizers pyarrow numpy
    /tmp/ko-rank/bin/python recipe/tools/rank_ko_tokens.py \\
        --tokenizer <model dir>/tokenizer.json --cache ~/.cache/qwen38-ko-corpus \\
        --out ~/.cache/qwen38-ko-corpus/ko-token-rank.txt.gz

The pinned files total about 1.9 GB.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSISTANT_ROLES = {"assistant", "gpt", "model", "bot", "chatbot"}
ANSWER_COLUMNS = ["output", "response", "answer", "completion", "chosen", "assistant", "target"]
BODY_COLUMNS = ["text", "content", "document", "body"]
BATCH = 512  # texts per tokenizer call


def answer_texts(row: dict):
    """Yield the model-answer text of one row."""
    for key in ("messages", "conversations", "conversation", "dialog"):
        turns = row.get(key)
        if isinstance(turns, list) and turns and isinstance(turns[0], dict):
            for turn in turns:
                role = (turn.get("role") or turn.get("from") or "").lower()
                if role in ASSISTANT_ROLES:
                    text = turn.get("content") if turn.get("content") is not None else turn.get("value")
                    if isinstance(text, str) and text.strip():
                        yield text
            return
    for key in ANSWER_COLUMNS + BODY_COLUMNS:
        value = row.get(key)
        if isinstance(value, str) and "<bot>" in value:  # "<usr> question <bot> answer" layout
            for part in value.split("<bot>")[1:]:
                part = re.split(r"<usr>|<sys>", part)[0].strip()
                if part:
                    yield part
            return
        if isinstance(value, str) and value.strip():
            yield value
            return
        if isinstance(value, list) and value and isinstance(value[0], dict):
            yield from answer_texts({"messages": value})
            return


def record_batches(path: Path, pa, pq):
    if path.suffix == ".arrow":
        with pa.memory_map(str(path)) as source:
            try:
                yield from pa.ipc.open_stream(source)
            except pa.ArrowInvalid:
                reader = pa.ipc.open_file(source)
                for i in range(reader.num_record_batches):
                    yield reader.get_batch(i)
    else:
        yield from pq.ParquetFile(str(path)).iter_batches(batch_size=2000)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(source: dict, cache: Path) -> Path:
    dest = cache / source["repo"].replace("/", "--") / source["revision"] / source["path"]
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/datasets/{source['repo']}/resolve/{source['revision']}/{source['path']}"
        part = dest.with_name(dest.name + ".part")
        print(f"downloading {source['name']} ({source['bytes'] / 1e6:.0f} MB)", flush=True)
        with urllib.request.urlopen(url, timeout=300) as resp, open(part, "wb") as fh:
            shutil.copyfileobj(resp, fh, 1 << 20)
        part.rename(dest)
    got = sha256_of(dest)
    if got != source["sha256"]:
        raise SystemExit(f"sha256 mismatch for {dest}: {got}, expected {source['sha256']}")
    return dest


def count(path: Path, tok, vocab_size: int, cap: int, every: int, np, pa, pq):
    counts = np.zeros(vocab_size, np.int64)
    chars = rows = 0
    buf: list[str] = []

    def flush():
        nonlocal buf
        for enc in tok.encode_batch(buf, add_special_tokens=False):
            counts[:] += np.bincount(np.asarray(enc.ids, np.int64), minlength=vocab_size)
        buf = []

    for batch in record_batches(path, pa, pq):
        for row in batch.to_pylist():
            rows += 1
            if rows % every == 0 or chars >= cap:  # held-out row, or this dataset is done
                continue
            for text in answer_texts(row):
                buf.append(text)
                chars += len(text)
            if len(buf) >= BATCH:
                flush()
        if chars >= cap:
            break
    if buf:
        flush()
    return counts, rows, chars


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tokenizer", type=Path, required=True, help="tokenizer.json of the pinned checkpoint")
    ap.add_argument("--corpus", type=Path, default=HERE / "ko_corpus.json")
    ap.add_argument("--cache", type=Path, required=True, help="directory for the pinned dataset files")
    ap.add_argument("--out", type=Path, required=True, help="ranking to write (.txt.gz)")
    args = ap.parse_args()

    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq
    from tokenizers import Tokenizer

    corpus = json.loads(args.corpus.read_text())
    tok = Tokenizer.from_file(str(args.tokenizer))
    vocab_size = tok.get_vocab_size()
    cap, every = corpus["characters_per_source"], corpus["holdout_every"]
    freqs = []
    for source in sorted(corpus["sources"], key=lambda s: s["name"]):  # the average is taken in name order
        path = fetch(source, args.cache)
        counts, rows, chars = count(path, tok, vocab_size, cap, every, np, pa, pq)
        if counts.sum() == 0:
            raise SystemExit(f"no answer text found in {source['name']}")
        print(f"{source['name']:26s} rows {rows:>8,d}  characters {chars / 1e6:5.1f}M  tokens {counts.sum() / 1e6:5.1f}M  "
              f"distinct ids {(counts > 0).sum():,}", flush=True)
        weights = counts.astype(np.float64)
        freqs.append(weights / max(1, weights.sum()))
    average = np.mean(freqs, axis=0)
    order = np.lexsort((np.arange(vocab_size), -average))  # highest frequency first, then lower id
    order = order[average[order] > 0]

    header = [
        "# KR edition Korean token ranking (recipe/tools/rank_ko_tokens.py)",
        f"# corpus: {args.corpus.name} sha256 {hashlib.sha256(args.corpus.read_bytes()).hexdigest()}",
        f"# tokenizer: tokenizer.json sha256 {sha256_of(args.tokenizer)}",
        f"# vocab size: {vocab_size}",
        f"# {len(corpus['sources'])} datasets, {cap} characters each, every {every}th row held out, equal weights",
        "# columns: token id, average frequency",
    ]
    body = "\n".join(header + [f"{int(i)}\t{float(average[i])!r}" for i in order]) + "\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        gz.write(body.encode("utf-8"))
    print(f"wrote {args.out}: {len(order):,} ranked ids of {vocab_size:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
