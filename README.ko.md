<!-- SPDX-License-Identifier: Apache-2.0 -->
# Qwen3.8 Flash · DGX UltraFast-KR

[English](README.md) · **한국어**

GB10(DGX Spark) 한 대에서 Qwen3.8-Flash-Next를 서빙하는 [dime-online/qwen3.8-Flash-DGX-UltraFast](https://github.com/dime-online/qwen3.8-Flash-DGX-UltraFast) v16b(이하 UltraFast)를 한국어와 코딩 에이전트 작업에 맞게 고친 포크입니다. 본 모델 가중치와 압축 방식은 그대로 두고 추측 디코딩의 초안 쪽과 prefix 캐시만 바꿨습니다. 그래서 답은 같고 속도만 달라집니다.

<p align="center"><img src="docs/assets/ko/ultrafast-kr.png" alt="UltraFast와 UltraFast-KR 비교: 단일 요청 생성 속도, 8개 병렬 요청 합계 처리량, 다음 차례 첫 토큰 시간" width="100%"></p>

| 작업 (GB10 1대) | UltraFast | UltraFast-KR | 변화 |
|---|---:|---:|---:|
| 한국어 답 · 단일 요청 | 35.5 tok/s | **57.4 tok/s** | **+61.5%** |
| 한국어 답 · 8개 병렬 요청 | 90 tok/s | **148 tok/s** | **+64.8%** |
| 코딩 에이전트 · 8개 병렬 요청 | 103 tok/s | **153 tok/s** | **+48.6%** |
| 코딩 에이전트 · 다음 차례 첫 토큰 | 0.74 s | **0.48 s** | **−35.6%** |
| 영어 답 · 단일 요청 (think xhigh) | 52.0 tok/s | 56.7 tok/s | +8.9% |
| 복사형 · 단일 요청 | 73.9 tok/s | 72.8 tok/s | −1.5% |

한국어 답 두 줄은 non-think 기준입니다. 전체 결과와 측정 방법은 [결과](#결과)에 있습니다.

## 바뀐 점

| 항목 | UltraFast | UltraFast-KR |
|---|---|---|
| MTP 초안 어휘 | 65,536개 (영어·코드 위주) | 92,352개: 원본 65,536개 + 공개 한국어 데이터셋 10개에서 자주 쓰는 토큰 26,816개 |
| MTP 초안 층 | 체크포인트 원본 | dense 부분을 다시 학습: 공개 데이터셋 13개의 질문 10,634개에 이 모델이 직접 쓴 답 |
| prefix 캐시 재사용 단위 | 어텐션 블록 1,600토큰 | 64토큰 (`--prefix-match-unit 64`) |
| API 공개 범위 | 모든 네트워크 인터페이스 | 루프백만 (다른 컴퓨터에서는 SSH 터널로 접속) |

- **초안 어휘.** MTP 초안은 정해진 목록 안의 토큰으로만 만들어집니다. 원본 목록에는 한글 토큰이 하나도 없어서 한국어 답에서는 초안이 거의 맞지 않았습니다.
- **초안 층.** 본 모델이 실제로 쓰는 한국어·영어·코딩·도구 호출 답에 맞춰 초안 층을 다시 학습했습니다. 그만큼 검증 한 번에 받아들여지는 토큰이 늘었습니다. 전문가 512개와 본 모델은 손대지 않았고 서버에서 쓰는 INT4 압축을 적용한 채 학습했습니다.
- **prefix 캐시.** 대화와 에이전트 작업은 앞 내용을 그대로 두고 뒤를 덧붙여 다시 보냅니다. 재사용 단위를 64토큰으로 줄이면 이미 계산한 앞부분을 더 많이 다시 씁니다. 첫 토큰이 빨리 나오고 여러 요청을 함께 처리할 때도 입력 처리에 드는 시간이 줄어듭니다.

**답의 품질은 같습니다.** 본 모델이 초안 토큰을 모두 검증(block rejection)한 뒤에 받아들이므로 초안 어휘나 초안 층을 바꿔도 출력 분포는 그대로입니다. prefix 캐시도 같은 입력에서 이미 계산한 결과를 다시 쓰는 단위만 바꿉니다. 본 모델 가중치, 압축, 샘플링 설정은 원본과 같습니다.

## 결과

GB10 한 대에서 두 구성을 쟀습니다. 둘은 위 표의 세 가지만 다르고 이미지(`qwen38-flash-dgx:iter6d-20260910`)와 나머지 서버 설정은 같습니다. 초안 깊이는 둘 다 3입니다. 같은 구성을 다시 재도 ±3.0%까지 흔들리므로 그 안의 차이는 같다고 보면 됩니다.

**단일 요청** (요청 하나만 보냈을 때의 생성 속도, tok/s)

| 작업 | UltraFast | UltraFast-KR | 변화 |
|---|---:|---:|---:|
| 한국어 · non-think | 35.5 | **57.4** | **+61.5%** |
| 한국어 · think xhigh | 40.4 | **54.3** | **+34.4%** |
| 영어 · non-think | 56.5 | 59.2 | +4.7% |
| 영어 · think xhigh | 52.0 | 56.7 | +8.9% |
| 코딩 (영어 답) | 56.3 | 61.9 | +9.9% |
| 코딩 (한국어 답) | 46.8 | **59.8** | **+27.8%** |
| 함수 호출 | 54.7 | **64.3** | **+17.4%** |
| 코딩 에이전트 다음 차례 | 59.4 | 62.9 | +5.9% |
| 복사형 | 73.9 | 72.8 | −1.5% |

**8개 병렬 요청** (요청 8개를 쉬지 않고 넣었을 때의 합계 처리량, tok/s)

| 작업 | UltraFast | UltraFast-KR | 변화 |
|---|---:|---:|---:|
| 한국어 · non-think | 90 | **148** | **+64.8%** |
| 한국어 · think xhigh | 100 | **144** | **+44.4%** |
| 영어 · non-think | 147 | 157 | +6.8% |
| 영어 · think xhigh | 130 | **145** | **+11.7%** |
| 코딩 · 함수 호출 | 140 | **162** | **+15.4%** |
| 코딩 에이전트 다음 차례 | 103 | **153** | **+48.6%** |

**첫 토큰 시간** (s)

| 상황 | UltraFast | UltraFast-KR | 변화 |
|---|---:|---:|---:|
| 코딩 에이전트 다음 차례 (35회 중앙값) | 0.742 | **0.478** | **−35.6%** |
| 한국어 대화 다음 차례 (7회 중앙값) | 0.689 | **0.513** | **−25.5%** |
| 처음 보내는 긴 입력 29.5K토큰 | 13.37 | 13.44 | +0.6% |
| 처음 보내는 긴 입력 59K토큰 | 27.29 | 27.61 | +1.2% |
| 처음 보내는 긴 입력 118K토큰 | 57.11 | 57.49 | +0.7% |

- 모델이 차지하는 메모리는 69.11GiB에서 69.18GiB로 조금 늘었습니다. 초안 출력층이 162.5MiB에서 229.0MiB로 커진 몫입니다. KV 캐시는 둘 다 515,786토큰입니다.
- 원자료(숫자만)와 요약은 [docs/results/ko](docs/results/ko/)에 있습니다. 그래프는 `recipe/tools/make_ko_charts.py`로 다시 그릴 수 있습니다.

<details>
<summary>측정 방법</summary>

- **대화형**: `recipe/benchmarks/bench_iq.py`. MT-Bench(영어)와 KoMT-Bench(한국어)의 8개 분류에서 첫 문항을 non-think(최대 700토큰)와 think xhigh(최대 1,000토큰)로 한 번씩 보냈습니다. 단일 요청 값은 질문 8개의 평균입니다. 8개 병렬 요청은 서버 최대치(`--max-num-seqs 8`)만큼 요청을 쉬지 않고 넣고 8초 뒤부터 40초 동안의 합계를 쟀습니다.
- **코딩형**: 초안 층 학습에 쓰지 않은 공개 질문 48개(코딩 14, 한국어로 답하는 코딩 12, 함수 호출 8, 에이전트 다음 차례 14)를 한 번씩 보내 종류별로 평균을 냈습니다. 8개 병렬 요청은 코딩·함수 호출 묶음과 에이전트 묶음으로 나눠 같은 방법으로 쟀습니다.
- **복사형**: 원본 레시피의 `recipe/benchmarks/bench_copy_streams.py --streams 1`로 잰 3회의 중앙값입니다.
- **다음 차례 첫 토큰**: 서버를 새로 띄우고 예열 요청 3개를 보낸 뒤, 에이전트 기록 14개를 차례마다 잘라 점점 길게 보냈습니다. 이어서 KoMT-Bench 질문 8개로 만든 한국어 대화를 앞 내용과 함께 한 턴씩 보냈습니다. 기록마다 첫 요청을 뺀 나머지(에이전트 35회, 한국어 대화 7회)의 중앙값입니다. 온도 0, 출력 16토큰입니다.
- **처음 보내는 긴 입력**: 무작위 영어 글(출력 최대 8토큰)을 보내 첫 토큰까지 걸린 시간을 길이마다 2회 재고 중앙값을 냈습니다. 이 항목만 같은 사양의 GB10 두 대에서 나눠 쟀습니다.
- 측정일은 2026년 11월 12~16일입니다.

</details>

## 설치

준비물은 원본과 같습니다. GB10 한 대(통합 메모리 약 121GB), ARM64 리눅스, Docker와 NVIDIA 컨테이너 런타임, Python 3, `jq`, GNU `sha256sum`이 필요합니다. 디스크는 체크포인트와 PLE 표에 약 130GB, UltraFast-KR 초안 폴더에 약 10.4GB가 들고 Docker 이미지 자리가 따로 필요합니다.

1. 레포를 받고 Hugging Face CLI를 설치합니다.

   ```bash
   git clone -b ko-edition https://github.com/kdgyun/qwen3.8-Flash-DGX-UltraFast-KR.git
   cd qwen3.8-Flash-DGX-UltraFast-KR
   python3 -m venv recipe/.venv && recipe/.venv/bin/pip install --upgrade huggingface_hub
   ```

2. 판 번호를 고정한 공개 체크포인트와 FP8 PLE 표(약 130GB)를 받습니다.

   ```bash
   mkdir -p "$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid" "$HOME/models/ple-table-fp8"
   recipe/.venv/bin/hf download Saren/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid \
     --revision 8b82f0b7abe3d1150a7827d298c75e86267636ae \
     --local-dir "$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid"
   recipe/.venv/bin/hf download Saren/Qwen3.8-Flash-Next-ple-table-fp8 \
     --revision 50511b0a41aa1d34b8beb7e5d4bb06a0b650dc14 \
     --local-dir "$HOME/models/ple-table-fp8"
   ```

3. 이미지를 빌드합니다. 원본과 같은 이미지입니다.

   ```bash
   bash recipe/build/image/build.sh --print
   bash recipe/build/image/build.sh --run
   ```

4. 재학습한 MTP 초안 층 파일(169.6MiB)을 받고 UltraFast-KR 초안 폴더를 만듭니다. `build-ko.sh`는 원본 체크포인트를 하드링크로 복사한 뒤 초안 층만 바꾸고 원본 `build.sh`와 같은 시험·변환·검증을 거칩니다. 받은 파일과 만든 결과의 sha256을 고정값과 대조하고 원본 체크포인트는 건드리지 않습니다.

   ```bash
   curl -fL -o "$HOME/models/mtp-dense-ko-v1.safetensors" \
     https://github.com/kdgyun/qwen3.8-Flash-DGX-UltraFast-KR/releases/download/mtp-ko-v1/mtp-dense-ko-v1.safetensors
   bash recipe/build/model/build-ko.sh --print
   bash recipe/build/model/build-ko.sh --run
   ```

   새로 쓰는 디스크는 약 10.4GB입니다. 끝나면 중간 폴더 `~/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid-ko`는 지워도 됩니다(5.2GB를 돌려받습니다).

5. 서버를 띄우고 시험 요청을 보냅니다.

   ```bash
   bash recipe/config/v16b-ko/launch.sh --print
   bash recipe/config/v16b-ko/launch.sh --run
   until curl -fsS http://localhost:8000/v1/models >/dev/null 2>&1; do sleep 10; done
   curl -fsS http://localhost:8000/v1/chat/completions \
     -H 'Content-Type: application/json' \
     -d '{"model":"qwen","messages":[{"role":"user","content":"한 문장으로 인사해 줘."}],"max_tokens":512}'
   ```

다른 컴퓨터에서는 `ssh -N -L 8000:localhost:8000 <GB10>`으로 터널을 연 뒤 `http://localhost:8000/v1`로 접속합니다. 모델 이름은 `qwen`입니다. 원본 설정으로 돌아가려면 `bash recipe/build/model/build.sh --run`으로 원본 초안 폴더를 만든 뒤 `bash recipe/config/v16b/launch.sh --run`을 실행합니다. 두 설정은 같은 컨테이너 이름(`qwen38-flash`)을 써서 한 번에 하나만 띄울 수 있습니다.

## 초안 어휘 다시 만들기

`recipe/config/v16b-ko/draft-vocab-ids-K92352.txt.gz`는 공개 파일만으로 다시 만들 수 있습니다. 데이터셋 10개(약 1.9GB)를 받아 답 부분의 토큰 빈도를 세고 원본 65,536개에 없는 토큰을 자주 쓰는 순서대로 더합니다.

```bash
python3 -m venv /tmp/ko-rank && /tmp/ko-rank/bin/pip install tokenizers pyarrow numpy
rm recipe/config/v16b-ko/draft-vocab-ids-K92352.txt.gz
PYTHON=/tmp/ko-rank/bin/python bash recipe/tools/build_draft_vocab_ko.sh --print
PYTHON=/tmp/ko-rank/bin/python bash recipe/tools/build_draft_vocab_ko.sh --run
```

입력이 같으면 같은 파일이 나오고 sha256은 `d044fc9452e0c99f365a19b7d3c2937e762d9a49a459cc5c08915880d82d3247`입니다. 데이터셋 판 번호와 sha256은 [recipe/tools/ko_corpus.json](recipe/tools/ko_corpus.json)에 고정해 두었습니다.

## 측정 다시 하기

서버에 다른 요청이 없을 때 돌립니다. 채택률을 `/metrics` 차이로 계산하기 때문입니다.

```bash
python3 recipe/benchmarks/bench_iq.py --fetch-prompts iq-prompts.json
python3 recipe/benchmarks/bench_iq.py --prompts iq-prompts.json --label ultrafast-kr --out bench_iq.json
python3 recipe/benchmarks/bench_copy_streams.py --streams 1 --out copy-streams-1.json
```

`--fetch-prompts`는 고정된 원본에서 MT-Bench(lm-sys/FastChat, Apache-2.0)와 KoMT-Bench(LGAI-EXAONE, LGPL-3.0) 질문을 받아 옵니다. 질문 글은 레포에 넣지 않았고 결과 파일에는 숫자만 남습니다. 코딩형과 다음 차례 측정은 질문 글 없이 숫자만 공개했고 측정 방법은 각 결과 파일의 `note`에 적었습니다.

## 알려진 점

- 다시 쓸 앞부분이 짧으면 prefix 캐시 때문에 첫 토큰이 오히려 늦어질 수 있습니다. 100~300토큰짜리 질문을 non-think로 보낸 직후 같은 질문을 think xhigh로 보냈을 때 첫 토큰 시간이 210ms에서 282ms로 늘었습니다. 앞부분이 수천 토큰이면 줄어드는 시간이 훨씬 큽니다(위 표).
- 복사형처럼 초안이 이미 거의 다 맞는 작업은 빨라지지 않습니다.
- 측정 질문은 대화형이 언어마다 8개, 코딩형이 48개입니다. 다른 종류의 글에서는 수치가 다를 수 있습니다.
- 원본 레포의 개인정보 검사(`recipe/ci/check_privacy.py`)는 git 기록 전체를 봅니다. 원본의 과거 커밋 `e301903`에 있는 예시 호스트 이름 때문에 원본과 이 포크 모두 이 검사에서 1건이 걸려 실패합니다. 이 포크가 더한 파일에서는 나오지 않습니다.

## 라이선스

레포는 원본과 같은 Apache-2.0입니다. 원본과 원작자 표기는 [NOTICE](NOTICE)에 그대로 두었고 이 포크가 바꾸거나 더한 파일도 NOTICE에 적었습니다.

재학습한 MTP 초안 층 파일은 Qwen3.8-Flash-Next의 MTP 가중치를 고친 것이라 **Qwen Community License 1.0**을 따릅니다. 라이선스 전문은 같은 릴리스에 올려 두었습니다. 학습 질문을 가져온 데이터셋 13개와 초안 어휘 순위를 매긴 데이터셋 10개, 각 라이선스는 NOTICE에 있습니다. 초안 어휘 파일에는 토큰 번호만 있고 데이터셋의 글은 없습니다.
