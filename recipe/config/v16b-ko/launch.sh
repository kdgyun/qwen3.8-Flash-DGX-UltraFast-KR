#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# KR edition launcher. Same as recipe/config/v16b/launch.sh, except that it serves the one
# draft-vocab-ids-K<N>.txt.gz in this directory, of any size that is a multiple of 64, and
# checks that the file holds exactly N ids. It runs ../v16b/serve.sh with the v16b image tag,
# so the serving command is the measured v16b one apart from the env file in this directory and
# the language-mode plugin: it stages recipe/src/lang_bias.py, its entry point, lang-ids.txt.gz
# and a mode file holding the env's LANG_MODE and LANG_BIAS in ~/.cache/qwen38-v16b-ko/lang-bias
# and passes that folder as LANG_BIAS_DIR.
set -euo pipefail
cd "$(dirname "$0")"
case "${1:---print}" in
  --print) mode=--print ;;
  --run) mode=--run ;;
  *) echo 'use --print or --run' >&2; exit 64 ;;
esac
[ "$#" -le 1 ] || { echo 'too many arguments' >&2; exit 64; }
[ -r env ] && [ -r ../v16b/image ] && [ -r ../v16b/serve.sh ] && [ -r lang-ids.txt.gz ] && [ -r ../../src/lang_bias.py ] || exit 65
shopt -s nullglob
lists=(draft-vocab-ids-K*.txt.gz)
[ "${#lists[@]}" -eq 1 ] || {
  echo 'expected exactly one draft-vocab-ids-K<N>.txt.gz here; see recipe/tools/build_draft_vocab_ko.sh' >&2
  exit 65
}
k="${lists[0]#draft-vocab-ids-K}"; k="${k%.txt.gz}"
case "$k" in ''|*[!0-9]*) echo "bad draft vocabulary file name: ${lists[0]}" >&2; exit 65 ;; esac
[ $((k % 64)) -eq 0 ] || { echo "draft vocabulary size $k is not a multiple of 64" >&2; exit 65; }
image="$(tr -d '[:space:]' < ../v16b/image)"
case "$image" in *:latest|latest|*:|'') echo 'a fixed image tag is required' >&2; exit 66 ;; *:*) ;; *) exit 66 ;; esac
vocab="${HOME}/.cache/qwen38-v16b-ko/draft-vocab-ids-K${k}.txt"
lang="${HOME}/.cache/qwen38-v16b-ko/lang-bias"
if [ "$mode" = --run ]; then
  docker image inspect "$image" >/dev/null || { echo 'the measured image is unavailable; see repository docs/BUILD.md' >&2; exit 66; }
  mkdir -p "$(dirname "$vocab")"
  temp="$(mktemp "${vocab}.XXXXXX")"
  trap 'rm -f "$temp"' EXIT
  gzip -dc "${lists[0]}" > "$temp"
  n="$(grep -cvE '^[[:space:]]*(#|$)' "$temp")"
  [ "$n" -eq "$k" ] || { echo "draft vocabulary holds $n ids, expected $k" >&2; exit 65; }
  mv "$temp" "$vocab"
  trap - EXIT
  setting="$(env -i HOME="$HOME" PATH="$PATH" bash -c 'set -a; . ./env; printf "%s %s" "${LANG_MODE:-off}" "${LANG_BIAS:--5}"')"
  case "${setting% *}" in off|ko|zh|ja|en) ;; *) echo "LANG_MODE must be ko, zh, ja, en or empty: ${setting% *}" >&2; exit 65 ;; esac
  case "${setting#* }" in ''|*[!0-9.-]*) echo "LANG_BIAS is not a number: ${setting#* }" >&2; exit 65 ;; esac
  stage="$(mktemp -d "${lang}.XXXXXX")"
  trap 'rm -rf "$stage"' EXIT
  mkdir "$stage/lang_bias-0.1.dist-info"
  cp ../../src/lang_bias.py lang-ids.txt.gz "$stage/"
  printf 'Metadata-Version: 2.1\nName: lang-bias\nVersion: 0.1\n' > "$stage/lang_bias-0.1.dist-info/METADATA"
  printf '[vllm.general_plugins]\nlang_bias = lang_bias:register\n' > "$stage/lang_bias-0.1.dist-info/entry_points.txt"
  printf '%s\n' "$setting" > "$stage/mode"
  rm -rf "$lang"
  mv "$stage" "$lang"
  trap - EXIT
fi
if [ "$mode" = --run ]; then set --; else set -- --print; fi
exec env -i HOME="$HOME" PATH="$PATH" IMAGE="$image" MTP_DRAFT_VOCAB="$vocab" LANG_BIAS_DIR="$lang" bash -c '
  set -euo pipefail
  set -a; . ./env; set +a
  exec bash ../v16b/serve.sh "$@"
' launch.sh "$@"
