#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build the KR-edition MTP draft vocabulary.

The v16b drafter scores only the 65,536 ids in
recipe/config/v16b/draft-vocab-ids-K65536.txt.gz, a set selected from English
prose and source code. It contains none of the tokenizer's Hangul-bearing
tokens, so the drafter can never propose a Korean token and Korean output gets
few emitted tokens per target step.

This builder keeps every v16b id and adds the ids that the v16b list lacks, in
the order of a Korean ranking written by rank_ko_tokens.py, until the list has
--size ids (default 92,352, a multiple of the 64-id slice alignment). The
ranking comes from ten public Korean datasets (recipe/tools/ko_corpus.json), so
the added ids are the Hangul tokens plus the punctuation, digits, Hanja,
English terms and code pieces that Korean text uses but the v16b list lacks.
Output quality does not depend on the list: the target model verifies every
drafted token (see docs/CONFIGURATION.md#draft-vocabulary).

Standard library only. Run it through recipe/tools/build_draft_vocab_ko.sh.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "build" / "image" / "src"))
from draft_vocab_common import SLICE_ALIGN, parse_id_list, validate_slice_size  # noqa: E402

DEFAULT_SIZE = 92352


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    return gzip.decompress(raw).decode("utf-8") if path.suffix == ".gz" else raw.decode("utf-8")


def read_ranking(path: Path) -> tuple[dict, list[int]]:
    """Return the ranking's header fields (vocab size, corpus and tokenizer checksums) and its ids."""
    meta, ids = {}, []
    for line in read_text(path).splitlines():
        if line.startswith("# ") and ":" in line:
            key, value = line[2:].split(":", 1)
            meta[key.strip()] = value.strip()
        elif line and not line.startswith("#"):
            ids.append(int(line.split("\t", 1)[0]))
    if not ids or not {"vocab size", "corpus", "tokenizer"} <= meta.keys():
        raise SystemExit(f"{path} is not a ranking written by rank_ko_tokens.py")
    return meta, ids


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", type=Path, required=True, help="v16b id list (.txt or .txt.gz)")
    ap.add_argument("--rank", type=Path, required=True, help="ranking from rank_ko_tokens.py (.txt.gz)")
    ap.add_argument("--size", type=int, default=DEFAULT_SIZE, help=f"ids in the output list (default {DEFAULT_SIZE})")
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    meta, ranking = read_ranking(args.rank)
    vocab_size = int(meta["vocab size"])
    base = parse_id_list(read_text(args.base), vocab_size)
    if args.size % SLICE_ALIGN or args.size <= len(base):
        raise SystemExit(f"--size must be a multiple of {SLICE_ALIGN} larger than the base list ({len(base)} ids)")
    have = set(base)
    added = [i for i in ranking if i not in have][: args.size - len(base)]
    if len(added) < args.size - len(base):
        raise SystemExit(f"the ranking has only {len(added)} ids outside the base list, {args.size - len(base)} needed")
    ids = sorted(have.union(added))
    validate_slice_size(len(ids), vocab_size)

    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    header = [
        "# KR edition MTP draft vocabulary (recipe/tools/build_draft_vocab_ko.py)",
        f"# base: {args.base.name} sha256 {sha(args.base)}, {len(base)} ids, all kept",
        f"# added: {len(added)} ids outside the base, best first by frequency in ten public Korean datasets (rank_ko_tokens.py)",
        f"# corpus: {meta['corpus']}",  # the ranking's own checksum is left out: its float text can differ by platform
        f"# tokenizer: {meta['tokenizer']}",
        f"# total: {len(ids)} of {vocab_size} ids",
    ]
    body = "\n".join(header + [str(i) for i in ids]) + "\n"
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"draft-vocab-ids-K{len(ids)}.txt.gz"
    with open(out, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        gz.write(body.encode("utf-8"))  # mtime 0 and no file name keep the archive reproducible
    print(f"base {len(base)} ids, added {len(added)} from the ranking, wrote {out.name}: {len(ids)} ids")
    return 0


if __name__ == "__main__":
    sys.exit(main())
