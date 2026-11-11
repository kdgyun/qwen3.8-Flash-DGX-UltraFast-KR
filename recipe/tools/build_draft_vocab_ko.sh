#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# KR edition: rebuild recipe/config/v16b-ko/draft-vocab-ids-K<N>.txt.gz from public files only,
# the v16b id list and the tokenizer of the pinned checkpoint. Runs offline in the helper image.
set -euo pipefail

mode="${1:---print}"
case "$mode" in --print|--run) ;; *) echo 'use --print or --run' >&2; exit 64 ;; esac
[ "$#" -le 1 ] || { echo 'too many arguments' >&2; exit 64; }

here="$(cd "$(dirname "$0")" && pwd)"
recipe="$(cd "$here/.." && pwd)"
model_dir="$(realpath -m "${MODEL_DIR:-$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid}")"
image="${IMAGE:-$(tr -d '[:space:]' < "$recipe/config/v16b/image")}"
out_dir="$recipe/config/v16b-ko"

cmd=(docker run --rm --network none --memory 4g --user "$(id -u):$(id -g)"
  -e PYTHONDONTWRITEBYTECODE=1 --tmpfs /tmp -w /tmp
  -v "$recipe:/recipe:ro" -v "$model_dir:/model:ro" -v "$out_dir:/out"
  --entrypoint python3 "$image" /recipe/tools/build_draft_vocab_ko.py
  --tokenizer /model/tokenizer.json
  --base /recipe/config/v16b/draft-vocab-ids-K65536.txt.gz --out-dir /out)

if [ "$mode" = --print ]; then
  printf '%q ' "${cmd[@]}"; printf '\n'
  exit 0
fi

[ -f "$model_dir/tokenizer.json" ] || { echo "missing tokenizer: $model_dir/tokenizer.json" >&2; exit 66; }
docker image inspect "$image" >/dev/null || { echo "missing helper image: $image" >&2; exit 66; }
shopt -s nullglob
old=("$out_dir"/draft-vocab-ids-K*.txt.gz)
[ "${#old[@]}" -eq 0 ] || { echo "remove the existing list first: ${old[*]}" >&2; exit 66; }
"${cmd[@]}"
