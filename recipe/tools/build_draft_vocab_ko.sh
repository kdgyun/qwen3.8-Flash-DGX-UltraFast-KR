#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# KR edition: rebuild recipe/config/v16b-ko/draft-vocab-ids-K<N>.txt.gz from public files only.
# Step 1 ranks token ids by frequency in the ten pinned Korean datasets of ko_corpus.json. It
# downloads about 1.9 GB into the cache and needs a Python with tokenizers, pyarrow and numpy
# (set PYTHON). It is skipped when the ranking already exists. Step 2 adds the best-ranked ids
# that the v16b list lacks to the v16b list, with the standard library only.
set -euo pipefail

mode="${1:---print}"
case "$mode" in --print|--run) ;; *) echo 'use --print or --run' >&2; exit 64 ;; esac
[ "$#" -le 1 ] || { echo 'too many arguments' >&2; exit 64; }

here="$(cd "$(dirname "$0")" && pwd)"
recipe="$(cd "$here/.." && pwd)"
model_dir="$(realpath -m "${MODEL_DIR:-$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid}")"
python="${PYTHON:-python3}"
cache="${KO_CORPUS_CACHE:-$HOME/.cache/qwen38-ko-corpus}"
rank="$cache/ko-token-rank.txt.gz"
size="${SIZE:-92352}"
out_dir="$recipe/config/v16b-ko"

step1=("$python" "$here/rank_ko_tokens.py" --tokenizer "$model_dir/tokenizer.json"
  --corpus "$here/ko_corpus.json" --cache "$cache" --out "$rank")
step2=(python3 "$here/build_draft_vocab_ko.py" --base "$recipe/config/v16b/draft-vocab-ids-K65536.txt.gz"
  --rank "$rank" --size "$size" --out-dir "$out_dir")

if [ "$mode" = --print ]; then
  printf '%q ' "${step1[@]}"; printf '\n'
  printf '%q ' "${step2[@]}"; printf '\n'
  exit 0
fi

shopt -s nullglob
old=("$out_dir"/draft-vocab-ids-K*.txt.gz)
[ "${#old[@]}" -eq 0 ] || { echo "remove the existing list first: ${old[*]}" >&2; exit 66; }
if [ ! -f "$rank" ]; then
  [ -f "$model_dir/tokenizer.json" ] || { echo "missing tokenizer: $model_dir/tokenizer.json" >&2; exit 66; }
  "$python" -c 'import numpy, pyarrow, tokenizers' 2>/dev/null \
    || { echo "PYTHON=$python lacks tokenizers, pyarrow or numpy; see recipe/tools/rank_ko_tokens.py" >&2; exit 66; }
  "${step1[@]}"
fi
"${step2[@]}"
