<!-- SPDX-License-Identifier: Apache-2.0 -->
# Qwen3.8 Flash · DGX UltraFast-KR

**English** · [한국어](README.ko.md)

A fork of [dime-online/qwen3.8-Flash-DGX-UltraFast](https://github.com/dime-online/qwen3.8-Flash-DGX-UltraFast) v16b (UltraFast below), the vLLM recipe that serves Qwen3.8-Flash-Next on one GB10 (DGX Spark), tuned for Korean output and coding-agent work. The target weights and their quantization are unchanged; only the draft side of speculative decoding and the prefix cache differ. The answers stay the same and only the speed changes.

<p align="center"><img src="docs/assets/ko/ultrafast-kr.png" alt="UltraFast and UltraFast-KR compared: single-request decode speed, total throughput of 8 parallel requests and time to first token on the next turn" width="100%"></p>

| Workload (one GB10) | UltraFast | UltraFast-KR | Change |
|---|---:|---:|---:|
| Korean answers, single request | 35.5 tok/s | **57.4 tok/s** | **+61.5%** |
| Korean answers, 8 parallel requests | 90 tok/s | **148 tok/s** | **+64.8%** |
| Coding agent, 8 parallel requests | 103 tok/s | **153 tok/s** | **+48.6%** |
| Coding agent, time to first token on the next turn | 0.74 s | **0.48 s** | **−35.6%** |
| English answers, single request (think xhigh) | 52.0 tok/s | 56.7 tok/s | +8.9% |
| Copy-heavy, single request | 73.9 tok/s | 72.8 tok/s | −1.5% |

Both Korean rows are non-think. Full results and the method are under [Results](#results).

## What changes

| Item | UltraFast | UltraFast-KR |
|---|---|---|
| MTP draft vocabulary | 65,536 ids, mostly English and code | 92,352 ids: the 65,536 plus the 26,816 tokens that ten public Korean datasets use most |
| MTP drafter | as in the checkpoint | dense part retrained on answers this model wrote to 10,634 prompts from thirteen public datasets |
| Prefix-cache reuse unit | 1,600-token attention block | 64 tokens (`--prefix-match-unit 64`) |
| API exposure | every network interface | loopback only (reach it from another machine through an SSH tunnel) |

- **Draft vocabulary.** MTP drafts come only from tokens in a fixed list. The original list holds no Hangul token at all, so drafts almost never matched Korean answers.
- **Drafter.** The drafter was retrained on the Korean, English, coding and tool-calling answers the target model actually writes, so more tokens are accepted per verification step. The 512 routed experts and the target model are untouched, and training ran with the server's INT4 quantization applied.
- **Prefix cache.** Chats and agents resend the same history with new text appended. Reusing in 64-token units lets the server reuse more of the prefix it has already computed, so the first token comes sooner and parallel requests spend less time on prompt processing.

**Answer quality is unchanged.** The target model verifies every drafted token with block rejection before accepting it, so a different draft vocabulary or drafter does not change the output distribution. The prefix cache change only sets the unit in which results already computed for the same input are reused. Target weights, quantization and sampling settings match the original.

## Results

Both configurations were measured on one GB10. They differ only in the three items above; the image (`qwen38-flash-dgx:iter6d-20260910`) and every other server setting are the same, with MTP depth 3. Repeat runs of one configuration vary by up to ±3.0%, so differences inside that band are ties.

**Single request** (decode speed with one request in flight, tok/s)

| Workload | UltraFast | UltraFast-KR | Change |
|---|---:|---:|---:|
| Korean, non-think | 35.5 | **57.4** | **+61.5%** |
| Korean, think xhigh | 40.4 | **54.3** | **+34.4%** |
| English, non-think | 56.5 | 59.2 | +4.7% |
| English, think xhigh | 52.0 | 56.7 | +8.9% |
| Coding, English answer | 56.3 | 61.9 | +9.9% |
| Coding, Korean answer | 46.8 | **59.8** | **+27.8%** |
| Function calling | 54.7 | **64.3** | **+17.4%** |
| Coding agent, next turn | 59.4 | 62.9 | +5.9% |
| Copy-heavy | 73.9 | 72.8 | −1.5% |

**8 parallel requests** (total throughput with eight requests kept in flight, tok/s)

| Workload | UltraFast | UltraFast-KR | Change |
|---|---:|---:|---:|
| Korean, non-think | 90 | **148** | **+64.8%** |
| Korean, think xhigh | 100 | **144** | **+44.4%** |
| English, non-think | 147 | 157 | +6.8% |
| English, think xhigh | 130 | **145** | **+11.7%** |
| Coding and function calling | 140 | **162** | **+15.4%** |
| Coding agent, next turn | 103 | **153** | **+48.6%** |

**Time to first token** (s)

| Case | UltraFast | UltraFast-KR | Change |
|---|---:|---:|---:|
| Coding agent, next turn (median of 35) | 0.742 | **0.478** | **−35.6%** |
| Korean chat, next turn (median of 7) | 0.689 | **0.513** | **−25.5%** |
| Cold long input, 29.5K tokens | 13.37 | 13.44 | +0.6% |
| Cold long input, 59K tokens | 27.29 | 27.61 | +1.2% |
| Cold long input, 118K tokens | 57.11 | 57.49 | +0.7% |

- Model memory grows from 69.11 GiB to 69.18 GiB because the draft output head grows from 162.5 MiB to 229.0 MiB. Both configurations hold 515,786 KV-cache tokens.
- The numbers-only raw data and a summary are in [docs/results/ko](docs/results/ko/). `recipe/tools/make_ko_charts.py` redraws the chart.

<details>
<summary>Method</summary>

- **Chat**: `recipe/benchmarks/bench_iq.py`. The first question of each of the eight MT-Bench (English) and KoMT-Bench (Korean) categories, sent once in non-think (up to 700 tokens) and once in think xhigh (up to 1,000 tokens). Single-request values are the mean of the eight questions. For 8 parallel requests the server's maximum (`--max-num-seqs 8`) is kept full, and the total is counted from 8 s to 48 s.
- **Coding**: 48 public prompts held out from drafter training (14 coding, 12 coding with a Korean answer, 8 function calling, 14 agent next turns), each sent once and averaged by kind. Eight parallel requests were measured the same way for a coding and function-calling group and an agent group.
- **Copy-heavy**: the original recipe's `recipe/benchmarks/bench_copy_streams.py --streams 1`, median of three rounds.
- **Next-turn time to first token**: after a fresh server start and three warm-up requests, 14 agent transcripts were cut at every assistant turn and sent in order as growing prompts, then a Korean chat built from eight KoMT-Bench questions was sent turn by turn with its history. The value is the median over all requests except the first of each transcript (35 agent turns, 7 chat turns), at temperature 0 with 16 output tokens.
- **Cold long input**: random English text with up to 8 output tokens; time to first token, median of two runs per length. Only this item was split across two GB10 units of the same model.
- Measured from 12 to 16 November 2026.

</details>

## Install

The requirements match the original: one GB10 with about 121 GB of unified memory, ARM64 Linux, Docker with the NVIDIA container runtime, Python 3, `jq` and GNU `sha256sum`. Disk use is about 130 GB for the checkpoint and PLE table and about 10.4 GB for the UltraFast-KR drafter directory, plus room for the Docker image.

1. Clone the repository and install the Hugging Face CLI.

   ```bash
   git clone -b ko-edition https://github.com/kdgyun/qwen3.8-Flash-DGX-UltraFast-KR.git
   cd qwen3.8-Flash-DGX-UltraFast-KR
   python3 -m venv recipe/.venv && recipe/.venv/bin/pip install --upgrade huggingface_hub
   ```

2. Download the pinned public checkpoint and FP8 PLE table (about 130 GB).

   ```bash
   mkdir -p "$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid" "$HOME/models/ple-table-fp8"
   recipe/.venv/bin/hf download Saren/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid \
     --revision 8b82f0b7abe3d1150a7827d298c75e86267636ae \
     --local-dir "$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid"
   recipe/.venv/bin/hf download Saren/Qwen3.8-Flash-Next-ple-table-fp8 \
     --revision 50511b0a41aa1d34b8beb7e5d4bb06a0b650dc14 \
     --local-dir "$HOME/models/ple-table-fp8"
   ```

3. Build the image, the same one the original uses.

   ```bash
   bash recipe/build/image/build.sh --print
   bash recipe/build/image/build.sh --run
   ```

4. Download the retrained MTP drafter (169.6 MiB) and build the UltraFast-KR drafter directory. `build-ko.sh` copies the original checkpoint as hardlinks, replaces only the drafter, and runs the same tests, conversion and verification as the original `build.sh`. It checks the downloaded file and the results against pinned sha256 values and leaves the original checkpoint untouched.

   ```bash
   curl -fL -o "$HOME/models/mtp-dense-ko-v1.safetensors" \
     https://github.com/kdgyun/qwen3.8-Flash-DGX-UltraFast-KR/releases/download/mtp-ko-v1/mtp-dense-ko-v1.safetensors
   bash recipe/build/model/build-ko.sh --print
   bash recipe/build/model/build-ko.sh --run
   ```

   It writes about 10.4 GB. Afterwards the intermediate directory `~/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid-ko` can be deleted to get 5.2 GB back.

5. Start the server and send a test request.

   ```bash
   bash recipe/config/v16b-ko/launch.sh --print
   bash recipe/config/v16b-ko/launch.sh --run
   until curl -fsS http://localhost:8000/v1/models >/dev/null 2>&1; do sleep 10; done
   curl -fsS http://localhost:8000/v1/chat/completions \
     -H 'Content-Type: application/json' \
     -d '{"model":"qwen","messages":[{"role":"user","content":"Say hello in one sentence."}],"max_tokens":512}'
   ```

From another machine, open a tunnel with `ssh -N -L 8000:localhost:8000 <GB10>` and use `http://localhost:8000/v1`. The model name is `qwen`. To return to the original configuration, build its drafter directory with `bash recipe/build/model/build.sh --run` and run `bash recipe/config/v16b/launch.sh --run`. Both configurations use the container name `qwen38-flash`, so only one runs at a time.

## Rebuilding the draft vocabulary

`recipe/config/v16b-ko/draft-vocab-ids-K92352.txt.gz` can be rebuilt from public files alone. The tool downloads ten datasets (about 1.9 GB), counts tokens in their answer text and adds the tokens missing from the original 65,536, most frequent first.

```bash
python3 -m venv /tmp/ko-rank && /tmp/ko-rank/bin/pip install tokenizers pyarrow numpy
rm recipe/config/v16b-ko/draft-vocab-ids-K92352.txt.gz
PYTHON=/tmp/ko-rank/bin/python bash recipe/tools/build_draft_vocab_ko.sh --print
PYTHON=/tmp/ko-rank/bin/python bash recipe/tools/build_draft_vocab_ko.sh --run
```

The same inputs give the same file, with sha256 `d044fc9452e0c99f365a19b7d3c2937e762d9a49a459cc5c08915880d82d3247`. Dataset revisions and checksums are pinned in [recipe/tools/ko_corpus.json](recipe/tools/ko_corpus.json).

## Measuring again

Run these while the server has no other requests, because acceptance comes from `/metrics` differences.

```bash
python3 recipe/benchmarks/bench_iq.py --fetch-prompts iq-prompts.json
python3 recipe/benchmarks/bench_iq.py --prompts iq-prompts.json --label ultrafast-kr --out bench_iq.json
python3 recipe/benchmarks/bench_copy_streams.py --streams 1 --out copy-streams-1.json
```

`--fetch-prompts` downloads the MT-Bench (lm-sys/FastChat, Apache-2.0) and KoMT-Bench (LGAI-EXAONE, LGPL-3.0) questions from pinned sources. The question texts are not stored here, and result files keep numbers only. The coding and next-turn results are published as numbers only, without prompt texts; the `note` field of each result file describes the method.

## Known limitations

- When the prefix to reuse is short, the prefix cache can delay the first token instead. Sending a 100 to 300-token question in non-think and then the same question in think xhigh raised the time to first token from 210 ms to 282 ms. With a prefix of thousands of tokens the saving is much larger (see the table above).
- Workloads where drafts already almost always match, such as copy-heavy text, do not get faster.
- The chat benchmark uses eight questions per language and the coding benchmark 48 prompts. Other kinds of text can give different numbers.
- The original repository's privacy check (`recipe/ci/check_privacy.py`) scans the whole Git history. An example host name in `AGENTS.md` at the original's past commit `e301903` makes it report one finding, in the original and in this fork alike. No finding comes from files this fork adds.

## License

The repository is Apache-2.0, like the original. [NOTICE](NOTICE) keeps the original and its authors' credits and lists the files this fork changes or adds.

The retrained MTP drafter modifies the MTP weights of Qwen3.8-Flash-Next, so it follows the **Qwen Community License 1.0**; the full license text is attached to the same release. NOTICE lists the thirteen datasets that supplied the training prompts and the ten that ranked the draft vocabulary, with their licenses. The draft vocabulary file holds token ids only and no text from the datasets.
