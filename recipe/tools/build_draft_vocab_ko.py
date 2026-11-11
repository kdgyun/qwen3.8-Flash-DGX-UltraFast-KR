#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build the KR-edition MTP draft vocabulary.

The v16b drafter scores only the 65,536 ids in
recipe/config/v16b/draft-vocab-ids-K65536.txt.gz, a set selected from English
prose and source code. It contains none of the tokenizer's Hangul-bearing
tokens, so the drafter can never propose a Korean token and Korean output gets
about one emitted token per target step.

This builder keeps every v16b id, adds every token whose text contains a Hangul
syllable or jamo, and pads the result up to the 64-id slice alignment with
punctuation that is common in Korean documents. It reads only the tokenizer of
the pinned public checkpoint, so the output is reproducible from public files.
Output quality does not depend on the list: the target model verifies every
drafted token (see docs/CONFIGURATION.md#draft-vocabulary).

Run it through recipe/tools/build_draft_vocab_ko.sh, which starts the helper
image offline; the image provides the ``tokenizers`` package.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "build" / "image" / "src"))
from draft_vocab_common import SLICE_ALIGN, parse_id_list, validate_slice_size  # noqa: E402

# Hangul Jamo, Compatibility Jamo, Jamo Extended-A, Syllables, Jamo Extended-B.
HANGUL = re.compile("[ᄀ-ᇿ㄰-㆏ꥠ-꥿가-힯ힰ-퟿]")
# Symbols that are frequent in Korean documents; used only to fill the 64-id alignment.
KO_TYPOGRAPHY = re.compile("[·•※←-↓…、。〈-』～〜]")


def load_ids(path: Path, vocab_size: int) -> list[int]:
    raw = path.read_bytes()
    text = gzip.decompress(raw).decode("utf-8") if path.suffix == ".gz" else raw.decode("utf-8")
    return parse_id_list(text, vocab_size)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tokenizer", type=Path, required=True, help="tokenizer.json of the checkpoint")
    ap.add_argument("--base", type=Path, required=True, help="v16b id list (.txt or .txt.gz)")
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    from tokenizers import Tokenizer  # provided by the helper image

    tok = Tokenizer.from_file(str(args.tokenizer))
    vocab_size = tok.get_vocab_size()
    base = load_ids(args.base, vocab_size)
    ids = set(base)
    text = {i: tok.decode([i], skip_special_tokens=False) for i in range(vocab_size)}

    hangul_all = [i for i in range(vocab_size) if HANGUL.search(text[i])]
    added = [i for i in hangul_all if i not in ids]
    ids.update(added)

    need = (-len(ids)) % SLICE_ALIGN
    pool = [i for i in range(vocab_size) if i not in ids and KO_TYPOGRAPHY.search(text[i])]
    pad = pool[:need]
    if len(pad) < need:  # fall back to the lowest unused ids, the earliest BPE merges
        used = ids | set(pad)
        pad += [i for i in range(vocab_size) if i not in used][: need - len(pad)]
    ids.update(pad)

    k = len(ids)
    validate_slice_size(k, vocab_size)
    base_sha = hashlib.sha256(args.base.read_bytes()).hexdigest()
    header = [
        "# KR edition MTP draft vocabulary (recipe/tools/build_draft_vocab_ko.py)",
        f"# base: {args.base.name} sha256 {base_sha}, {len(base)} ids",
        f"# added: {len(added)} Hangul-bearing tokens of {len(hangul_all)} in the tokenizer",
        f"# padding to a multiple of {SLICE_ALIGN}: {len(pad)} ids",
        f"# total: {k} of {vocab_size} ids",
    ]
    body = "\n".join(header + [str(i) for i in sorted(ids)]) + "\n"

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"draft-vocab-ids-K{k}.txt.gz"
    with open(out, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        gz.write(body.encode("utf-8"))  # mtime 0 and no file name keep the archive reproducible

    print(f"tokenizer vocab {vocab_size}, base {len(base)} ids")
    print(f"Hangul-bearing tokens {len(hangul_all)}, already in base {len(hangul_all) - len(added)}, added {len(added)}")
    print(f"padding {len(pad)}: {' '.join(repr(text[i]) for i in pad)}")
    print(f"wrote {out.name}: {k} ids")
    return 0


if __name__ == "__main__":
    sys.exit(main())
