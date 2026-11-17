<!-- SPDX-License-Identifier: Apache-2.0 -->
# Qwen3.8 Flash · DGX UltraFast-KR

**English** · [한국어](README.ko.md)

A Qwen3.8-Flash-Next serving recipe optimized for Korean and coding-agent workloads. It is optimized by changing the MTP draft vocabulary, the MTP drafter and the prefix cache. Compared with the original UltraFast, Korean generation is up to 2.5 times faster and coding-agent throughput is 48.6% higher.

<p align="center"><img src="docs/assets/ko/ultrafast-kr.png" alt="UltraFast and UltraFast-KR compared: single-request decode speed, total throughput of 8 parallel requests and time to first token on the next turn" width="100%"></p>

## Results

**Single request** decode speed (tok/s)

| Workload | UltraFast | UltraFast-KR | Change |
|---|---:|---:|---:|
| Korean, non-think | 35.5 | **57.4** | **+61.5%** |
| Korean, think xhigh | 40.4 | **54.3** | **+34.4%** |
| English, non-think | 56.5 | 59.2 | +4.7% |
| English, think xhigh | 52.0 | 56.7 | +8.9% |
| Coding, English answer | 56.3 | 61.9 | +9.9% |
| Coding, Korean answer | 46.8 | **59.8** | **+27.8%** |
| Function calling | 54.7 | **64.3** | **+17.4%** |
| Coding agent | 59.4 | 62.9 | +5.9% |

**8 parallel requests** total throughput (tok/s)

| Workload | UltraFast | UltraFast-KR | Change |
|---|---:|---:|---:|
| Korean, non-think | 90 | **148** | **+64.8%** |
| Korean, think xhigh | 100 | **144** | **+44.4%** |
| English, non-think | 147 | 157 | +6.8% |
| English, think xhigh | 130 | **145** | **+11.7%** |
| Coding and function calling | 140 | **162** | **+15.4%** |
| Coding agent | 103 | **153** | **+48.6%** |

**Time to first token on the next turn** (s, lower is better)

| Workload | UltraFast | UltraFast-KR | Change |
|---|---:|---:|---:|
| Coding agent | 0.742 | **0.478** | **−35.6%** |
| Korean chat | 0.689 | **0.513** | **−25.5%** |

**Chat throughput by concurrent streams** (requests sent back to back, total from 8 s to 48 s, tok/s)

<p align="center"><img src="docs/assets/ko/chat-streams.png" alt="English and Korean chat throughput of UltraFast and UltraFast-KR at one through eight concurrent streams, non-think and think xhigh" width="100%"></p>

| Streams | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| UltraFast, Korean, non-think | 24.6 | 44.6 | 61.5 | 73.7 | 76.7 | 83.8 | 86.9 | 95.3 |
| **UltraFast-KR, Korean, non-think** | **51.0** | **77.3** | **92.2** | **116.2** | **124.6** | **137.2** | **139.8** | **152.3** |
| UltraFast, English, non-think | 54.9 | 79.0 | 96.7 | 109.2 | 124.2 | 133.3 | 140.1 | 148.4 |
| UltraFast-KR, English, non-think | 54.7 | 85.1 | 99.6 | 120.7 | 127.6 | 138.8 | 150.6 | 156.2 |
| UltraFast, Korean, think xhigh | 27.8 | 53.4 | 53.8 | 80.5 | 92.2 | 94.2 | 102.3 | 94.0 |
| **UltraFast-KR, Korean, think xhigh** | **48.0** | **68.5** | **87.6** | **100.9** | **109.0** | **127.9** | **137.5** | **141.1** |
| UltraFast, English, think xhigh | 44.8 | 68.5 | 80.1 | 96.1 | 106.5 | 119.7 | 123.2 | 136.4 |
| UltraFast-KR, English, think xhigh | 49.2 | 73.2 | 89.0 | 104.9 | 121.1 | 125.3 | 139.6 | 146.6 |

Measured with the MT-Bench and KoMT-Bench questions (`bench_iq.py --streams 1,2,3,4,5,6,7,8`). At eight streams Korean is 50.1 to 59.8% faster and English 5.2 to 7.4% faster.

**Copy-heavy throughput by concurrent streams** (peak of three rounds per stream count, tok/s)

<p align="center"><img src="docs/assets/ko/streams.png" alt="English and Korean copy-heavy throughput of UltraFast and UltraFast-KR at one through eight concurrent streams" width="100%"></p>

| Streams | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| UltraFast, Korean | 29.8 | 45.7 | 57.5 | 67.0 | 78.1 | 83.8 | 91.8 | 97.2 |
| **UltraFast-KR, Korean** | **73.6** | **113.4** | **141.6** | **170.8** | **189.1** | **208.5** | **223.0** | **246.1** |
| UltraFast, English | 73.7 | 117.4 | 154.3 | 178.0 | 190.8 | 219.1 | 234.1 | 259.2 |
| UltraFast-KR, English | 72.9 | 120.0 | 140.1 | 167.5 | 196.6 | 230.7 | 227.5 | 261.9 |

This is the original Results measurement (`bench_copy_streams.py`); the Korean rows use a Korean copy workload of the same shape (`recipe/benchmarks/copy-prompts-ko.json`). Korean throughput grows 2.4 to 2.5 times and nearly matches English.

The raw measurements are in [docs/results/ko](docs/results/ko/).

## What was optimized

- **Korean draft vocabulary**: the MTP draft vocabulary gains the 26,816 tokens used most in public Korean datasets (65,536 → 92,352 ids). The original vocabulary has no Hangul token, so drafts almost never matched Korean answers.
- **Retrained MTP drafter**: the drafter was retrained on Korean, English, coding and tool-calling answers that this model wrote to prompts from thirteen public datasets. More tokens are accepted per verification step, so generation is faster.
- **64-token prefix cache**: for requests that resend earlier context, such as chats and agents, the server reuses the computed prefix in 64-token units instead of 1,600-token blocks. The first token arrives sooner and parallel throughput rises.

The target model verifies every drafted token before accepting it, so answer quality matches the original.

## Install

You need a DGX Spark (GB10), ARM64 Linux, Docker with the NVIDIA container runtime, Python 3 and `jq`. The model files take about 140 GB of disk and the Docker image about 31 GB.

1. Clone the repository.

   ```bash
   git clone -b ko-edition https://github.com/kdgyun/qwen3.8-Flash-DGX-UltraFast-KR.git
   cd qwen3.8-Flash-DGX-UltraFast-KR
   python3 -m venv recipe/.venv && recipe/.venv/bin/pip install --upgrade huggingface_hub
   ```

2. Download the model checkpoint and PLE table (about 130 GB).

   ```bash
   mkdir -p "$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid" "$HOME/models/ple-table-fp8"
   recipe/.venv/bin/hf download Saren/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid \
     --revision 8b82f0b7abe3d1150a7827d298c75e86267636ae \
     --local-dir "$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid"
   recipe/.venv/bin/hf download Saren/Qwen3.8-Flash-Next-ple-table-fp8 \
     --revision 50511b0a41aa1d34b8beb7e5d4bb06a0b650dc14 \
     --local-dir "$HOME/models/ple-table-fp8"
   ```

3. Build the image.

   ```bash
   bash recipe/build/image/build.sh --run
   ```

4. Download the retrained MTP drafter and build the drafter directory.

   ```bash
   curl -fL -o "$HOME/models/mtp-dense-ko-v1.safetensors" \
     https://github.com/kdgyun/qwen3.8-Flash-DGX-UltraFast-KR/releases/download/mtp-ko-v1/mtp-dense-ko-v1.safetensors
   bash recipe/build/model/build-ko.sh --run
   ```

5. Start the server and send a test request.

   ```bash
   bash recipe/config/v16b-ko/launch.sh --run
   until curl -fsS http://localhost:8000/v1/models >/dev/null 2>&1; do sleep 10; done
   curl -fsS http://localhost:8000/v1/chat/completions \
     -H 'Content-Type: application/json' \
     -d '{"model":"qwen","messages":[{"role":"user","content":"Say hello in one sentence."}],"max_tokens":512}'
   ```

The API is OpenAI-compatible and the model name is `qwen`. From another machine, open a tunnel with `ssh -N -L 8000:localhost:8000 <GB10>` and use `http://localhost:8000/v1`.

## Measuring again

One command reruns every measurement in this README. It starts the original UltraFast and UltraFast-KR in turn, measures both and redraws the charts and summary, in about 4 hours. Both drafter directories (the original `recipe/build/model/build.sh` and `recipe/build/model/build-ko.sh`) must exist.

```bash
bash recipe/benchmarks/compare.sh --print
bash recipe/benchmarks/compare.sh --run
```

To measure only the running server, use `bash recipe/benchmarks/run_all.sh --run <label> <results-dir>`. No prompt text is stored here: the first run rebuilds the 48 coding prompts exactly from pinned public datasets (about 850 MB to download), and the MT-Bench and KoMT-Bench questions are fetched from pinned sources at run time.

## License

Apache-2.0. The retrained MTP drafter modifies the weights of Qwen3.8-Flash-Next, so it follows the Qwen Community License 1.0. [NOTICE](NOTICE) lists the datasets used and their licenses.

## Based on

Based on [dime-online/qwen3.8-Flash-DGX-UltraFast](https://github.com/dime-online/qwen3.8-Flash-DGX-UltraFast) v16b (UltraFast).
