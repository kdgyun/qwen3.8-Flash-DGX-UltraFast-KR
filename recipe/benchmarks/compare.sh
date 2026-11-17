#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# KR edition: measure UltraFast (recipe/config/v16b) and UltraFast-KR (recipe/config/v16b-ko) one
# after the other with run_all.sh, then redraw the README charts and summary from the new results.
# Both drafter directories must exist (recipe/build/model/build.sh and build-ko.sh). It replaces the
# running qwen38-flash container and leaves the server on UltraFast-KR. About 4 h. Results go to
# RESULTS (default ~/ultrafast-kr-bench); QUICK=1 is passed on to run_all.sh.
set -euo pipefail

mode="${1:---print}"
case "$mode" in --print|--run) ;; *) echo 'use --print or --run' >&2; exit 64 ;; esac
[ "$#" -le 1 ] || { echo 'too many arguments' >&2; exit 64; }
here="$(cd "$(dirname "$0")" && pwd)"
recipe="$(cd "$here/.." && pwd)"
out="$(realpath -m "${RESULTS:-$HOME/ultrafast-kr-bench}")"
pairs=("v16b:ultrafast" "v16b-ko:ultrafast-kr")
chart=(uv run --with matplotlib --with SciencePlots python "$recipe/tools/make_ko_charts.py" --results "$out" --assets "$out")

if [ "$mode" = --print ]; then
  for pair in "${pairs[@]}"; do
    echo "bash $recipe/config/${pair%%:*}/launch.sh --run   # then wait until http://localhost:8000/v1/models answers"
    bash "$here/run_all.sh" --print "${pair##*:}" "$out"
  done
  printf '%q ' "${chart[@]}"; printf '\n'
  exit 0
fi

mkdir -p "$out"
for pair in "${pairs[@]}"; do
  config="${pair%%:*}"; label="${pair##*:}"
  echo "$(date '+%F %T') launch $config"
  bash "$recipe/config/$config/launch.sh" --run
  for _ in $(seq 1 90); do
    curl -fsS -m 5 http://localhost:8000/v1/models >/dev/null 2>&1 && break
    sleep 20
  done
  curl -fsS -m 5 http://localhost:8000/v1/models >/dev/null || { docker logs --tail 50 qwen38-flash >&2; echo "$config did not start" >&2; exit 1; }
  bash "$here/run_all.sh" --run "$label" "$out"
done
if [ "${QUICK:-0}" = 1 ]; then
  echo 'QUICK=1: results are partial, charts skipped'
elif command -v uv >/dev/null; then
  "${chart[@]}"
else
  echo 'charts: install uv, or run make_ko_charts.py with matplotlib and SciencePlots:' >&2
  printf '%q ' "${chart[@]}" >&2; printf '\n' >&2
fi
echo "$(date '+%F %T') done: $out"
