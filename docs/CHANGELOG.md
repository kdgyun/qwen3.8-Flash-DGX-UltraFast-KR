<!-- SPDX-License-Identifier: Apache-2.0 -->
# Qwen3.8 Flash · DGX UltraFast — changelog

## KR edition (UltraFast-KR)

Fork changes on top of v16b. The `recipe/config/v16b-ko` launch serves a retrained MTP drafter, a 92,352-id draft vocabulary and `--prefix-match-unit 64`, and publishes the API on the loopback interface by default. The drafter's dense part was retrained on answers that the served model wrote to 10,634 prompts from thirteen public datasets; the weights ship as a release asset, and `recipe/build/model/build-ko.sh` puts them into a hardlinked copy of the pinned base and runs the T80 builder, tests and verification against pinned hashes. The draft vocabulary adds to the v16b 65,536 ids the 26,816 ids that ten public Korean datasets use most among those the v16b list lacks; `recipe/tools/build_draft_vocab_ko.sh` rebuilds it from dataset files pinned in `recipe/tools/ko_corpus.json`. The model build step runs its tests from a writable tmpfs (upstream issues #2 and #3), and the example agent workload gains task ids. The launch also serves a language mode, `ko` by default: `LANG_MODE` (`ko`, `zh`, `ja` or `en`) has `recipe/src/lang_bias.py`, a vLLM general plugin, lower by 5 the logits of the tokens of other scripts listed in `recipe/config/v16b-ko/lang-ids.txt.gz`, which `recipe/tools/build_lang_ids.py` rebuilds, and the mode can be switched while the server runs ([CONFIGURATION.md](CONFIGURATION.md#language-mode)). Results: [README.ko.md](../README.ko.md).

## Licensing change

The whole repository is now licensed under Apache-2.0, matching the upstream recipe. The earlier noncommercial terms on original scripts, docs, data and images no longer apply. Attribution is kept through the root [NOTICE](../NOTICE) file.

## v16b — promoted configuration

The v16b recipe combines the T80 dense-MTP drafter head, iteration-6d image, low-latency GEMM, verify-path top-k and retained draft blocks. Its candidate-window decode step measured **52.33 ms**. Three copy-heavy rounds at each stream count on one GB10 measured peak decode throughput of **74.1 / 110.0 / 132.9 / 155.5 / 175.8 / 191.5 / 205.8 / 212.2 tok/s at 1 / 2 / 3 / 4 / 5 / 6 / 7 / 8 streams**. The five-stream point was measured in two sessions: **174.87** and **175.78 tok/s** peak. The two evaluation seeds scored **459/492** and **458/492**.

This release includes the pinned public checkpoint downloads, T80 builder and reference report, complete iter6c-to-iter6d image inputs, source hash preflight and CPU tests.

## v15 — recipe progression

Fast PLE gather, 65,536-id draft vocabulary, fp8 drafter experts, 16 GB KV pool and short-convolution H2D backport. Candidate-window step: **55.65 ms**. One evaluation seed: **459/492**.

## v13 — recipe progression

Block rejection, probabilistic draft sampling and PLE gather tuning. Interleaved step: **67.167 ms**, alongside the original recipe at **68.276 ms**.
