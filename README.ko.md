<!-- SPDX-License-Identifier: Apache-2.0 -->
<p align="center"><img src="docs/assets/ko/banner.png" alt="UltraFast-KR: 터미널 옆을 달리는 픽셀 토끼와 한국어 초안 어휘, 재학습한 MTP 초안 층, 64토큰 prefix 캐시" width="100%"></p>

<h1 align="center">Qwen3.8 Flash · DGX UltraFast-KR</h1>

<p align="center">
  <img src="https://img.shields.io/badge/DGX%20Spark-GB10-76B900?logo=nvidia&logoColor=white" alt="DGX Spark GB10">
  <img src="https://img.shields.io/badge/vLLM-MTP%20speculative%20decoding-3C5488" alt="vLLM MTP speculative decoding">
  <img src="https://img.shields.io/badge/Korean-up%20to%202.5%C3%97%20faster-E64B35" alt="한국어 최대 2.5배">
  <img src="https://img.shields.io/badge/coding%20agent-%2B48.6%25-00A087" alt="코딩 에이전트 +48.6%">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-4DBBD5" alt="라이선스 Apache-2.0"></a>
</p>

<p align="center"><a href="README.md">English</a> · <b>한국어</b></p>

한국어와 코딩 에이전트 작업에 최적화한 Qwen3.8-Flash-Next 서빙 레포입니다. MTP 초안 어휘와 초안 층, prefix 캐시를 바꿔 최적화했습니다.

## ✨ 핵심 성능

<table>
  <tr>
    <td align="center" width="240"><h2>최대 2.5배</h2>🇰🇷 한국어 생성 속도<br><sub>복사형 작업</sub></td>
    <td align="center" width="240"><h2>+48.6%</h2>🤖 코딩 에이전트 처리량<br><sub>8개 병렬 요청</sub></td>
    <td align="center" width="240"><h2>−35.6%</h2>⚡ 첫 토큰 시간<br><sub>코딩 에이전트 다음 차례</sub></td>
  </tr>
</table>

## 📊 벤치마크

<p align="center"><img src="docs/assets/ko/ultrafast-kr.png" alt="UltraFast와 UltraFast-KR 비교: 단일 요청 생성 속도, 8개 병렬 요청 합계 처리량, 다음 차례 첫 토큰 시간" width="100%"></p>

<details>
<summary><b>수치 보기</b>: 단일 요청, 8개 병렬 요청, 다음 차례</summary>

**단일 요청** 생성 속도 (tok/s)

| 작업 | UltraFast | UltraFast-KR | 변화 |
|---|---:|---:|---:|
| 한국어 · non-think | 35.5 | **57.4** | **+61.5%** |
| 한국어 · think xhigh | 40.4 | **54.3** | **+34.4%** |
| 영어 · non-think | 56.5 | 59.2 | +4.7% |
| 영어 · think xhigh | 52.0 | 56.7 | +8.9% |
| 코딩 (영어 답) | 56.3 | 61.9 | +9.9% |
| 코딩 (한국어 답) | 46.8 | **59.8** | **+27.8%** |
| 함수 호출 | 54.7 | **64.3** | **+17.4%** |
| 코딩 에이전트 | 59.4 | 62.9 | +5.9% |

**8개 병렬 요청** 합계 처리량 (tok/s)

| 작업 | UltraFast | UltraFast-KR | 변화 |
|---|---:|---:|---:|
| 한국어 · non-think | 90 | **148** | **+64.8%** |
| 한국어 · think xhigh | 100 | **144** | **+44.4%** |
| 영어 · non-think | 147 | 157 | +6.8% |
| 영어 · think xhigh | 130 | **145** | **+11.7%** |
| 코딩 · 함수 호출 | 140 | **162** | **+15.4%** |
| 코딩 에이전트 | 103 | **153** | **+48.6%** |

**다음 차례 첫 토큰 시간** (s, 짧을수록 좋음)

| 작업 | UltraFast | UltraFast-KR | 변화 |
|---|---:|---:|---:|
| 코딩 에이전트 | 0.742 | **0.478** | **−35.6%** |
| 한국어 대화 | 0.689 | **0.513** | **−25.5%** |

</details>

### 대화형 동시 요청 수별 처리량

<p align="center"><img src="docs/assets/ko/chat-streams.png" alt="동시 요청 1~8개에서 UltraFast와 UltraFast-KR의 영어·한국어 대화형 처리량, non-think와 think xhigh" width="100%"></p>

MT-Bench·KoMT-Bench 질문을 쉬지 않고 넣고 8초 뒤부터 40초 동안의 합계를 셌습니다. 동시 요청 8개에서 한국어는 50.1\~59.8%, 영어는 5.2\~7.4% 빨라졌습니다.

<details>
<summary><b>수치 보기</b> (tok/s)</summary>

| 동시 요청 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| UltraFast · 한국어 · non-think | 24.6 | 44.6 | 61.5 | 73.7 | 76.7 | 83.8 | 86.9 | 95.3 |
| **UltraFast-KR · 한국어 · non-think** | **51.0** | **77.3** | **92.2** | **116.2** | **124.6** | **137.2** | **139.8** | **152.3** |
| UltraFast · 영어 · non-think | 54.9 | 79.0 | 96.7 | 109.2 | 124.2 | 133.3 | 140.1 | 148.4 |
| UltraFast-KR · 영어 · non-think | 54.7 | 85.1 | 99.6 | 120.7 | 127.6 | 138.8 | 150.6 | 156.2 |
| UltraFast · 한국어 · think xhigh | 27.8 | 53.4 | 53.8 | 80.5 | 92.2 | 94.2 | 102.3 | 94.0 |
| **UltraFast-KR · 한국어 · think xhigh** | **48.0** | **68.5** | **87.6** | **100.9** | **109.0** | **127.9** | **137.5** | **141.1** |
| UltraFast · 영어 · think xhigh | 44.8 | 68.5 | 80.1 | 96.1 | 106.5 | 119.7 | 123.2 | 136.4 |
| UltraFast-KR · 영어 · think xhigh | 49.2 | 73.2 | 89.0 | 104.9 | 121.1 | 125.3 | 139.6 | 146.6 |

</details>

### 복사형 동시 요청 수별 처리량

<p align="center"><img src="docs/assets/ko/streams.png" alt="동시 요청 1~8개에서 UltraFast와 UltraFast-KR의 영어·한국어 복사형 처리량" width="100%"></p>

원본 Results와 같은 측정(`bench_copy_streams.py`)이고, 한국어는 같은 구조의 한국어 복사 작업(`recipe/benchmarks/copy-prompts-ko.json`)으로 쟀습니다. 한국어 처리량이 2.4\~2.5배로 늘어 영어와 거의 같아졌습니다.

<details>
<summary><b>수치 보기</b> (요청 수마다 3회 중 가장 빠른 값, tok/s)</summary>

| 동시 요청 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| UltraFast · 한국어 | 29.8 | 45.7 | 57.5 | 67.0 | 78.1 | 83.8 | 91.8 | 97.2 |
| **UltraFast-KR · 한국어** | **73.6** | **113.4** | **141.6** | **170.8** | **189.1** | **208.5** | **223.0** | **246.1** |
| UltraFast · 영어 | 73.7 | 117.4 | 154.3 | 178.0 | 190.8 | 219.1 | 234.1 | 259.2 |
| UltraFast-KR · 영어 | 72.9 | 120.0 | 140.1 | 167.5 | 196.6 | 230.7 | 227.5 | 261.9 |

</details>

측정 원자료는 [docs/results/ko](docs/results/ko/)에 있습니다.

## 🧩 최적화 내용

```mermaid
flowchart LR
    R(["요청"]) --> C["♻️ prefix 캐시<br/>64토큰 단위"]
    C --> S
    subgraph S["MTP 추측 디코딩"]
        direction LR
        D["🧠 재학습한 MTP 초안 층<br/>초안 어휘 92,352개"] -->|초안 토큰| M["Qwen3.8-Flash-Next<br/>초안 토큰을 모두 검증"]
    end
    S --> A(["답"])
    classDef kr fill:#FDECEA,stroke:#E64B35,color:#1F2328
    classDef base fill:#EEF1F8,stroke:#3C5488,color:#1F2328
    class C,D kr
    class M base
    style S fill:#FFFFFF,stroke:#8491B4,stroke-dasharray:4 3,color:#1F2328
```

| | 바꾼 것 | 효과 |
|:---:|---|---|
| 🇰🇷 | **한국어 초안 어휘**<br>공개 한국어 데이터셋에서 자주 쓰는 토큰 26,816개를 더했습니다(65,536개 → 92,352개). | 원본 어휘에는 한글 토큰이 없어 한국어 답에서는 초안이 거의 맞지 않았는데, 이제 맞습니다. |
| 🧠 | **MTP 초안 층 재학습**<br>공개 데이터셋 13개의 질문에 이 모델이 직접 쓴 한국어·영어·코딩·도구 호출 답으로 다시 학습했습니다. | 검증 한 번에 받아들이는 토큰이 늘어 생성이 빨라졌습니다. |
| ♻️ | **prefix 캐시 64토큰 단위**<br>계산해 둔 앞부분을 1,600토큰 블록 대신 64토큰 단위로 다시 씁니다. | 앞 내용을 이어 보내는 대화와 에이전트에서 첫 토큰이 빨리 나오고 병렬 처리량이 늘었습니다. |
| 🔤 | **언어 모드**<br>`ko`·`zh`·`ja`·`en` 중 고른 언어가 아닌 문자의 토큰 점수(logit)를 5 낮춥니다. | 한국어 답에 중국어·일본어 단어가 섞이는 일 없이 고른 언어로 답합니다. |

> [!NOTE]
> 초안 토큰은 본 모델이 모두 검증한 뒤에 받아들이므로 답의 품질은 원본과 같습니다. 답이 달라지는 곳은 다른 문자 토큰을 드물게 만드는 언어 모드 하나입니다.

## 🚀 설치

DGX Spark(GB10), ARM64 리눅스, Docker와 NVIDIA 컨테이너 런타임, Python 3, `jq`가 필요합니다. 디스크는 모델 파일에 약 140GB, Docker 이미지에 약 31GB가 듭니다.

1. 레포를 받습니다.

   ```bash
   git clone -b ko-edition https://github.com/kdgyun/qwen3.8-Flash-DGX-UltraFast-KR.git
   cd qwen3.8-Flash-DGX-UltraFast-KR
   python3 -m venv recipe/.venv && recipe/.venv/bin/pip install --upgrade huggingface_hub
   ```

2. 모델 체크포인트와 PLE 표(약 130GB)를 받습니다.

   ```bash
   mkdir -p "$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid" "$HOME/models/ple-table-fp8"
   recipe/.venv/bin/hf download Saren/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid \
     --revision 8b82f0b7abe3d1150a7827d298c75e86267636ae \
     --local-dir "$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid"
   recipe/.venv/bin/hf download Saren/Qwen3.8-Flash-Next-ple-table-fp8 \
     --revision 50511b0a41aa1d34b8beb7e5d4bb06a0b650dc14 \
     --local-dir "$HOME/models/ple-table-fp8"
   ```

3. 이미지를 빌드합니다.

   ```bash
   bash recipe/build/image/build.sh --run
   ```

4. 재학습한 MTP 초안 층을 받아 초안 폴더를 만듭니다.

   ```bash
   curl -fL -o "$HOME/models/mtp-dense-ko-v1.safetensors" \
     https://github.com/kdgyun/qwen3.8-Flash-DGX-UltraFast-KR/releases/download/mtp-ko-v1/mtp-dense-ko-v1.safetensors
   bash recipe/build/model/build-ko.sh --run
   ```

5. 서버를 띄우고 시험 요청을 보냅니다.

   ```bash
   bash recipe/config/v16b-ko/launch.sh --run
   until curl -fsS http://localhost:8000/v1/models >/dev/null 2>&1; do sleep 10; done
   curl -fsS http://localhost:8000/v1/chat/completions \
     -H 'Content-Type: application/json' \
     -d '{"model":"qwen","messages":[{"role":"user","content":"한 문장으로 인사해 줘."}],"max_tokens":512}'
   ```

> [!TIP]
> API는 OpenAI 호환이고 모델 이름은 `qwen`입니다. 다른 컴퓨터에서는 `ssh -N -L 8000:localhost:8000 <GB10>`으로 터널을 열고 `http://localhost:8000/v1`에 접속합니다.

## 🔤 언어 모드

다른 문자의 토큰 점수(logit)를 5 낮춰 답이 한 언어로 나오게 합니다. 기본은 `ko`입니다.

| 모드 | 낮추는 것 |
|---|---|
| `ko` | 한자, 일본어 가나 |
| `zh` | 한글, 일본어 가나, 일본에서만 쓰는 한자 |
| `ja` | 한글, 일본어에서 쓰지 않는 한자 |
| `en` | 한글, 한자, 일본어 가나 |

`recipe/config/v16b-ko/env`의 `LANG_MODE`로 정하거나(비우면 꺼짐), 서버를 켠 채로 바꿀 수 있습니다. 바꾸면 다음 답부터 바로 적용됩니다.

```bash
echo ja > ~/.cache/qwen38-v16b-ko/lang-bias/mode
```

모드는 서버의 모든 요청에 똑같이 적용됩니다. 문자별 기준은 [CONFIGURATION.md](docs/CONFIGURATION.md#language-mode)에 있습니다.

## 🔁 측정 다시 하기

README의 모든 측정을 명령 하나로 다시 돌릴 수 있습니다. 원본 UltraFast와 UltraFast-KR을 차례로 띄워 측정하고 그래프와 요약까지 다시 만들며, 약 4시간 걸립니다. 두 초안 폴더(원본 `recipe/build/model/build.sh`, `recipe/build/model/build-ko.sh`)가 있어야 합니다.

```bash
bash recipe/benchmarks/compare.sh --print
bash recipe/benchmarks/compare.sh --run
```

지금 떠 있는 서버 하나만 재려면 `bash recipe/benchmarks/run_all.sh --run <이름> <결과 폴더>`를 씁니다. 질문 글은 레포에 넣지 않았습니다. 코딩형 48문항은 처음 실행할 때 고정된 공개 데이터셋(약 850MB)을 받아 원래와 똑같이 다시 만들고, MT-Bench·KoMT-Bench 질문도 실행할 때 고정된 원본에서 받아 옵니다.

## 📄 라이선스

Apache-2.0입니다. 재학습한 MTP 초안 층 파일은 Qwen3.8-Flash-Next의 가중치를 고친 것이라 Qwen Community License 1.0을 따릅니다. 사용한 데이터셋과 각 라이선스는 [NOTICE](NOTICE)에 있습니다.

## 🙏 기반

[dime-online/qwen3.8-Flash-DGX-UltraFast](https://github.com/dime-online/qwen3.8-Flash-DGX-UltraFast) v16b(UltraFast)에 기반을 두어 작업했습니다.
