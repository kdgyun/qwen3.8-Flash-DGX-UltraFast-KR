#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# KR edition: run every README measurement against the server on localhost:8000 and write the
# results for one configuration label into one directory, in the order the README numbers were
# measured: next-turn replay, chat (single request and eight streams), coding, copy-heavy at one to
# eight streams in English and Korean, then chat at one to eight streams. Start the server just
# before, because the next-turn replay must see a fresh prefix cache. About 1 h 45 min.
# QUICK=1 runs every step in a few minutes with fewer prompts and shorter windows, to check the
# setup; its results are partial, so they are not comparable with the README and make no charts.
set -euo pipefail

usage='use: run_all.sh --print|--run <label> <results-dir>'
mode="${1:---print}"
case "$mode" in --print|--run) ;; *) echo "$usage" >&2; exit 64 ;; esac
[ "$#" -eq 3 ] || { echo "$usage" >&2; exit 64; }
label="$2"
out="$(realpath -m "$3")"
here="$(cd "$(dirname "$0")" && pwd)"
iq="$out/iq-prompts.json"
code="$out/code-prompts.json"

if [ "${QUICK:-0}" = 1 ]; then
  turns_x=(--sessions 1)
  iq_x=(--modes off:64 --parallel en-off --ramp 1 --window 5)
  code_x=(--limit 1 --parallel agent --ramp 1 --window 5)
  copy_x=(--streams 1 2 --max-tokens 64)
  chat_x=(--streams "1,2" --parallel "en-off,ko-off" --ramp 1 --window 5)
else
  turns_x=()
  iq_x=()
  code_x=()
  copy_x=()
  chat_x=(--streams "1,2,3,4,5,6,7,8" --parallel "en-off,ko-off,en-xhigh,ko-xhigh")
fi
names=("next-turn-$label" "bench_iq-$label" "bench_code-$label" "copy-streams-$label-en" "copy-streams-$label-ko" "chat-streams-$label")

step() {  # sets cmd to the command line of step $1
  case "$1" in
    0) cmd=(python3 "$here/bench_turns.py" --iq-prompts "$iq" --code-prompts "$code" --label "$label" --out "$out/${names[0]}.json" "${turns_x[@]+"${turns_x[@]}"}") ;;
    1) cmd=(python3 "$here/bench_iq.py" --prompts "$iq" --label "$label" --out "$out/${names[1]}.json" "${iq_x[@]+"${iq_x[@]}"}") ;;
    2) cmd=(python3 "$here/bench_code.py" --prompts "$code" --label "$label" --out "$out/${names[2]}.json" "${code_x[@]+"${code_x[@]}"}") ;;
    3) cmd=(python3 "$here/bench_copy_streams.py" --out "$out/${names[3]}.json" "${copy_x[@]+"${copy_x[@]}"}") ;;
    4) cmd=(python3 "$here/bench_copy_streams.py" --prompts "$here/copy-prompts-ko.json" --out "$out/${names[4]}.json"
            "${copy_x[@]+"${copy_x[@]}"}") ;;
    5) cmd=(python3 "$here/bench_iq.py" --prompts "$iq" --label "$label" --no-single --out "$out/${names[5]}.json" "${chat_x[@]}") ;;
  esac
}

if [ "$mode" = --print ]; then
  [ -s "$iq" ] || { printf '%q ' python3 "$here/bench_iq.py" --fetch-prompts "$iq"; printf '\n'; }
  [ -s "$code" ] || bash "$here/fetch_code_prompts.sh" --print "$code"
  for i in 0 1 2 3 4 5; do step "$i"; printf '%q ' "${cmd[@]}"; printf '\n'; done
  exit 0
fi

mkdir -p "$out"
curl -fsS -m 5 http://localhost:8000/v1/models >/dev/null || { echo 'no server answers on localhost:8000' >&2; exit 66; }
[ -s "$iq" ] || python3 "$here/bench_iq.py" --fetch-prompts "$iq"
[ -s "$code" ] || bash "$here/fetch_code_prompts.sh" --run "$code"
for i in 0 1 2 3 4 5; do
  step "$i"
  echo "$(date '+%F %T') ${names[$i]}"
  "${cmd[@]}" > "$out/${names[$i]}.log" 2>&1 || { echo "failed: ${names[$i]} (see $out/${names[$i]}.log)" >&2; exit 1; }
done
echo "$(date '+%F %T') done: $out"
