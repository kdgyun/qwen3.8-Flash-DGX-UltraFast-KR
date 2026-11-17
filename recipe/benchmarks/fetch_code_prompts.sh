#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# KR edition: rebuild the 48 coding prompts of bench_code.py and bench_turns.py the way they were
# first made, in the serving image (its transformers renders the chat template) with pyarrow added
# to the container's tmpfs. The pinned dataset files (about 850 MB) are downloaded into CACHE and
# kept; every rebuilt prompt is checked against recipe/benchmarks/code-prompts.lock.json.
set -euo pipefail

usage='use: fetch_code_prompts.sh --print|--run <out.json>'
mode="${1:---print}"
case "$mode" in --print|--run) ;; *) echo "$usage" >&2; exit 64 ;; esac
[ "$#" -eq 2 ] || { echo "$usage" >&2; exit 64; }
here="$(cd "$(dirname "$0")" && pwd)"
out="$(realpath -m "$2")"
model_dir="$(realpath -m "${MODEL_DIR:-$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid}")"
cache="$(realpath -m "${CACHE:-$HOME/.cache/qwen38-code-prompts}")"
image="${IMAGE:-qwen38-flash-dgx:iter6d-20260910}"
cmd=(docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 --tmpfs /tmp:exec
  -v "$here:/work:ro" -v "$model_dir:/model:ro" -v "$cache:/cache" -v "$(dirname "$out"):/out"
  --entrypoint bash "$image" -c
  "pip install -q --disable-pip-version-check --target /tmp/py pyarrow && PYTHONPATH=/tmp/py python3 /work/make_code_prompts.py --model /model --cache /cache --out /out/$(basename "$out")")

if [ "$mode" = --print ]; then
  printf '%q ' "${cmd[@]}"; printf '\n'
  exit 0
fi
[ -f "$model_dir/tokenizer_config.json" ] || { echo "missing model directory: $model_dir" >&2; exit 66; }
docker image inspect "$image" >/dev/null || { echo "missing image: $image" >&2; exit 66; }
mkdir -p "$cache" "$(dirname "$out")"
"${cmd[@]}"
