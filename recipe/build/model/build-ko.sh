#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# KR edition: build the UltraFast-KR drafter directory. It copies the pinned public base as
# hardlinks, puts the retrained MTP drafter (mtp-dense-ko-v1.safetensors) into the copy's
# extra-tensor file, then runs the same T80 dense-MTP g32 tests, builder and verification as
# build.sh. The base checkpoint and the build.sh output are left as they are.
set -euo pipefail

mode="${1:---print}"
case "$mode" in --print|--run) ;; *) echo 'use --print or --run' >&2; exit 64 ;; esac
[ "$#" -le 1 ] || { echo 'too many arguments' >&2; exit 64; }

here="$(cd "$(dirname "$0")" && pwd)"
models_root="$(realpath "${MODELS_ROOT:-$HOME/models}")"
model_dir="$(realpath "${MODEL_DIR:-$models_root/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid}")"
mtp_file="$(realpath -m "${MTP_FILE:-$models_root/mtp-dense-ko-v1.safetensors}")"
src_dir="$models_root/$(basename "$model_dir")-ko"
out_dir="$(realpath -m "${OUT_DIR:-$models_root/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid-mtpdense-g32-ko}")"
image="${IMAGE:-qwen38-flash-dgx:iter6d-20260910}"

[ -d "$model_dir" ] || { echo "missing base checkpoint: $model_dir" >&2; exit 66; }
[ "$(dirname "$model_dir")" = "$models_root" ] || { echo 'MODEL_DIR must be a direct child of MODELS_ROOT' >&2; exit 64; }
[ "$(dirname "$out_dir")" = "$models_root" ] || { echo 'OUT_DIR must be a direct child of MODELS_ROOT' >&2; exit 64; }
[ "$src_dir" != "$out_dir" ] || { echo 'source and output must differ' >&2; exit 64; }

base="$(basename "$model_dir")"
src="$(basename "$src_dir")"
output="$(basename "$out_dir")"
docker_common=(docker run --rm --network none --memory 8g --ipc=host
  --user "$(id -u):$(id -g)" -e PYTHONDONTWRITEBYTECODE=1
  --tmpfs /tmp -v "$here:/work:ro" -v "$models_root:/models" -w /tmp
  --entrypoint python3 "$image")
merge_common=(docker run --rm --network none --memory 8g --ipc=host
  --user "$(id -u):$(id -g)" -e PYTHONDONTWRITEBYTECODE=1
  --tmpfs /tmp -v "$here:/work:ro" -v "$models_root:/models"
  -v "$mtp_file:/mtp/mtp-dense-ko-v1.safetensors:ro" -w /tmp
  --entrypoint python3 "$image")
merge_args=(/work/merge_mtp_ko.py --base "/models/$base/model_extra_tensors.safetensors"
  --mtp /mtp/mtp-dense-ko-v1.safetensors --out "/models/$src/model_extra_tensors.safetensors")
build_args=(/work/build_int4side_model_dir.py --tier drafter-dense --group-size 32
  --model-dir "/models/$src" --out-dir "/models/$output")
verify_args=(/work/build_int4side_model_dir.py --tier drafter-dense --group-size 32
  --verify-only --model-dir "/models/$src" --out-dir "/models/$output")

if [ "$mode" = --print ]; then
  printf 'Copy: cp -al %q %q\n' "$model_dir" "$src_dir"
  printf 'Merge: '; printf '%q ' "${merge_common[@]}" "${merge_args[@]}"; printf '\n'
  printf 'Build: '; printf '%q ' "${docker_common[@]}" "${build_args[@]}"; printf '\n'
  printf 'Verify: '; printf '%q ' "${docker_common[@]}" "${verify_args[@]}"; printf '\n'
  exit 0
fi

[ ! -e "$src_dir" ] || { echo "already exists: $src_dir" >&2; exit 66; }
[ ! -e "$out_dir" ] || { echo "output already exists: $out_dir" >&2; exit 66; }
docker image inspect "$image" >/dev/null || { echo "missing helper image: $image" >&2; exit 66; }
[ -f "$model_dir/config.json" ] && [ -f "$model_dir/model.safetensors.index.json" ] && \
  [ -f "$model_dir/model_extra_tensors.safetensors" ] || {
  echo 'the base checkpoint is incomplete' >&2; exit 66;
}
[ -f "$mtp_file" ] || { echo "missing retrained MTP drafter: $mtp_file (see README.md)" >&2; exit 66; }
printf '%s  %s\n' \
  '4da5d411d90f4b2d89d4e13fdf201516f6f877cb70a06aec3c1d4fd61509571f' \
  "$model_dir/model.safetensors.index.json" \
  'e9e4786a8ef584c9cb112b0a2ce7063cb72db8e002694888d2a36d440edad83d' \
  "$model_dir/model_extra_tensors.safetensors" \
  '62455aab19d9e94753ff6f4a70b5899a9e01283edbb59f694fc8d2c000e38477' \
  "$mtp_file" | sha256sum --check --status || {
  echo 'the base checkpoint or the retrained MTP drafter does not match the pinned files' >&2; exit 65;
}

cp -al "$model_dir" "$src_dir"
rm "$src_dir/model_extra_tensors.safetensors"
"${merge_common[@]}" "${merge_args[@]}"
printf '%s  %s\n' '8fef8d09946fede71a8629b611fe9636ebe65573446ac66836565331326af42d' "$src_dir/model_extra_tensors.safetensors" | sha256sum --check --status || {
  echo 'the merged extra-tensor file does not match the pinned result' >&2; exit 65;
}

"${docker_common[@]}" /work/test_rtn_int4_gptq.py
"${docker_common[@]}" /work/test_build_int4side.py
"${docker_common[@]}" /work/test_build_mtpdense.py
"${docker_common[@]}" "${build_args[@]}"
"${docker_common[@]}" "${verify_args[@]}"

if find "$out_dir" -maxdepth 1 -type l -print -quit | grep -q .; then
  echo 'output has symlinks; the serving bind mount requires hardlinks' >&2
  exit 1
fi
python3 - "$out_dir/dense-mtp-build-report.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
assert r['tier'] == 'drafter-dense' and r['int4_tier'] == ''
assert r['mtp_tier'] == 'drafter-dense' and r['group_size'] == 32
assert len(r['mtp_modules']) == 9 and not r['modules']
assert r['mtp_totals']['degenerate_groups'] == 0
print('Dense-MTP report: nine drafter modules at g32; zero target modules')
PY
printf '%s  %s\n' 'a922fea63fb1dba879349eb4c01d24a54397ec25ee614414af300f6a35ba4411' "$out_dir/model_extra_tensors.safetensors" | sha256sum --check --status || {
  echo 'the built drafter does not match the measured UltraFast-KR drafter' >&2; exit 65;
}
echo "Verified UltraFast-KR drafter directory: $out_dir"
echo "$src_dir was only needed for the build and verification; it can be deleted."
