<!-- SPDX-License-Identifier: Apache-2.0 -->
# Qwen3.8 Flash · DGX UltraFast — changelog

## KR edition

Fork changes on top of v16b. The v16b-ko variant serves a 92,352-id draft vocabulary: the v16b 65,536 ids plus the 26,816 ids that ten public Korean datasets use most among those the v16b list lacks. `recipe/tools/build_draft_vocab_ko.sh` rebuilds it from dataset files pinned by revision and sha256 in `recipe/tools/ko_corpus.json`. It was chosen from twelve measured lists of four sizes and three shares of the v16b ids. The first KR release served 72,384 ids (the v16b ids, the tokenizer's 6,807 Hangul-bearing tokens and 41 alignment ids); its results stay in `docs/results/ko`. The variant publishes the API on the loopback interface by default. The model build step runs its tests from a writable tmpfs (upstream issues #2 and #3), the example agent workload gains task ids, and `bench_lang.py` and `bench_iq.py` measure speed and acceptance by output language, alone and at eight streams. A draft depth sweep (2 to 5) on the 92,352-id list keeps depth 3 as the default: depth 4 and 5 only pay off on copy-heavy text and slow down eight streams; its numbers-only results are in `docs/results/ko/depth`. Method and results: [README.ko.md](../README.ko.md).

## Licensing change

The whole repository is now licensed under Apache-2.0, matching the upstream recipe. The earlier noncommercial terms on original scripts, docs, data and images no longer apply. Attribution is kept through the root [NOTICE](../NOTICE) file.

## v16b — promoted configuration

The v16b recipe combines the T80 dense-MTP drafter head, iteration-6d image, low-latency GEMM, verify-path top-k and retained draft blocks. Its candidate-window decode step measured **52.33 ms**. Three copy-heavy rounds at each stream count on one GB10 measured peak decode throughput of **74.1 / 110.0 / 132.9 / 155.5 / 175.8 / 191.5 / 205.8 / 212.2 tok/s at 1 / 2 / 3 / 4 / 5 / 6 / 7 / 8 streams**. The five-stream point was measured in two sessions: **174.87** and **175.78 tok/s** peak. The two evaluation seeds scored **459/492** and **458/492**.

This release includes the pinned public checkpoint downloads, T80 builder and reference report, complete iter6c-to-iter6d image inputs, source hash preflight and CPU tests.

## v15 — recipe progression

Fast PLE gather, 65,536-id draft vocabulary, fp8 drafter experts, 16 GB KV pool and short-convolution H2D backport. Candidate-window step: **55.65 ms**. One evaluation seed: **459/492**.

## v13 — recipe progression

Block rejection, probabilistic draft sampling and PLE gather tuning. Interleaved step: **67.167 ms**, alongside the original recipe at **68.276 ms**.
