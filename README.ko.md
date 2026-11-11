<!-- SPDX-License-Identifier: Apache-2.0 -->
# Qwen3.8 Flash · DGX UltraFast — 한국어판

[dime-online/qwen3.8-Flash-DGX-UltraFast](https://github.com/dime-online/qwen3.8-Flash-DGX-UltraFast) v16b에 한국어 출력용 MTP 초안 어휘를 더하고, 설치하다 막히는 버그 두 개를 고친 포크입니다. 같은 GB10 1대, 같은 이미지와 체크포인트에서 한국어 생성이 1.2~1.9배 빨라졌고 영어는 거의 그대로입니다.

## 결과

GB10 1대, 동시 요청 1개. `recipe/benchmarks/bench_lang.py`로 각 작업을 2회씩 재서 중앙값을 적었습니다(생성 상한 1,000토큰, 생각은 low 또는 끔). 원자료는 [docs/results/ko](docs/results/ko/)에 있습니다.

| 작업 | 생각 | v16b (tok/s) | v16b-ko (tok/s) | 변화 | 검증 한 번에 받은 토큰 |
|---|---|---:|---:|---:|---|
| 한국어 개조식 보고서 | 끔 | 25.9 | **49.6** | +92% | 1.32 → 2.46 |
| 한국어 개조식 보고서 | low | 32.0 | **54.5** | +70% | 1.64 → 2.76 |
| 한국어 설명 | 끔 | 31.2 | **48.2** | +54% | 1.57 → 2.39 |
| 한국어 설명 | low | 40.7 | **48.9** | +20% | 2.05 → 2.45 |
| 영어 코드 | 끔 | 66.9 | 66.1 | −1% | 3.38 → 3.36 |
| 영어 코드 | low | 64.2 | 61.2 | −5% | 3.23 → 3.09 |
| 영어 복사형 (`bench_copy_streams.py --streams 1`, 3회) | low | 74.5 | 74.1 | −1% | 3.97 → 3.97 |

- 도구 호출 확인(`get_weather`)은 두 설정 모두 2/2 정확했습니다.
- 영어 쪽 1~5% 차이는 2회 측정으로는 실행마다 나는 차이와 구분되지 않습니다. 코드 생성은 매번 다른 글을 쓰기 때문입니다.
- 한국어는 원래 영어보다 초안이 맞히기 어려워서 영어만큼은 나오지 않습니다. 원본 레시피 문서도 어휘를 줄이지 않은 측정에서 중국어·광둥어 채택률이 영어보다 낮다고 적고 있습니다.

## 한국어가 느렸던 이유

- MTP 초안 예측기는 `recipe/config/v16b/draft-vocab-ids-K65536.txt.gz`에 있는 65,536개 토큰만 제안할 수 있습니다. 나머지 토큰의 초안 점수는 −inf입니다.
- 원본 목록은 영어 글과 코드에서 골라서, 토크나이저의 한글 토큰 6,807개가 하나도 들어 있지 않습니다.
- 그래서 한국어 답에서는 초안이 거의 맞지 않고, 검증 한 번에 1.3~1.6토큰만 받습니다. 초안을 만드는 비용만 들고 이득이 없습니다.
- 원본 문서의 [Draft vocabulary](docs/CONFIGURATION.md#draft-vocabulary) 절이 이 한계를 적고 있습니다.

## 한국어판이 바꾼 것

| 항목 | 원본 v16b | 한국어판 |
|---|---|---|
| 초안 어휘 | 65,536개 (영어·코드) | 72,384개 = 원본 65,536 + 한글 토큰 6,807 + 64의 배수로 맞추는 41 |
| 실행 설정 | `recipe/config/v16b` | `recipe/config/v16b-ko`. 64의 배수인 목록이면 크기와 상관없이 받고, `serve.sh`와 이미지는 v16b 것을 그대로 씀 |
| API 공개 범위 | 모든 인터페이스 (인증 없음) | 루프백만. 다른 컴퓨터는 SSH 터널로 접속. `env`의 `PORT='8000'`으로 바꾸면 원본처럼 열림 |
| 4단계 빌드 | 시험이 읽기 전용 폴더에 임시 파일을 쓰다가 실패 (원본 이슈 #2·#3) | 시험을 쓰기 가능한 tmpfs에서 실행. 레포는 계속 읽기 전용 |
| 에이전트형 측정 예시 | 작업 `id`가 없어 `bench_agent.py`가 바로 실패 | `id` 추가 |
| 언어별 측정 | 없음 | `recipe/benchmarks/bench_lang.py` |

## 품질

초안 어휘는 초안이 무엇을 제안하는지만 바꿉니다. 본 모델이 초안 토큰을 모두 검증(block rejection)한 뒤에 받아들이므로 출력 분포는 그대로이고, 바뀌는 건 속도뿐입니다. 원본 문서의 같은 절이 이 근거를 설명합니다. 목록에 한글 토큰을 더해도 모델이 생각하는 언어나 답의 내용은 바뀌지 않습니다.

## 비용

초안 출력층이 약 164MiB에서 179.5MiB로 커집니다. 179.5MiB와 전체 출력층 620.5MiB는 v16b-ko 서버 로그에 찍힌 값이고, 164MiB는 같은 비율로 계산한 원본 크기입니다. 초안 한 번에 약 16MiB를 더 읽는 셈이라 검증 한 단계(약 50ms)에서 1%도 안 되는 차이로 봅니다(추정). 메모리 사용량도 거의 같습니다.

## 설치

1. 원본 [AGENTS.md](AGENTS.md)의 1~4단계를 그대로 따릅니다. 이 포크의 4단계(`recipe/build/model/build.sh`)에는 버그 수정이 들어 있습니다.
2. 5단계에서 v16b 대신 v16b-ko를 띄웁니다.

   ```bash
   bash recipe/config/v16b-ko/launch.sh --print
   bash recipe/config/v16b-ko/launch.sh --run
   ```

3. 다른 컴퓨터에서는 `ssh -N -L 8000:localhost:8000 <GB10>`으로 터널을 연 뒤 `http://localhost:8000/v1`로 접속합니다. 모델 이름은 `qwen`입니다.

원본 설정으로 돌아가려면 `bash recipe/config/v16b/launch.sh --run`을 실행합니다. 두 설정은 같은 컨테이너 이름(`qwen38-flash`)을 써서 한 번에 하나만 돕니다.

## 초안 어휘 다시 만들기

`recipe/config/v16b-ko/draft-vocab-ids-K72384.txt.gz`는 공개 파일만으로 다시 만들 수 있습니다.

```bash
rm recipe/config/v16b-ko/draft-vocab-ids-K72384.txt.gz
bash recipe/tools/build_draft_vocab_ko.sh --print
bash recipe/tools/build_draft_vocab_ko.sh --run
```

- 고정된 체크포인트의 `tokenizer.json`과 원본 목록만 읽습니다. 헬퍼 이미지 안에서 네트워크 없이 돕니다.
- 같은 입력이면 같은 파일이 나옵니다. sha256은 `e33a0b42adbd4b144b23ccc5dc881f0ffa522394a5972b6ca935967410a3c743`입니다.
- 고르는 규칙은 세 가지입니다.
  1. 원본 id는 전부 남깁니다.
  2. 글자에 한글 음절이나 자모가 들어간 토큰은 전부 넣습니다.
  3. 64의 배수가 될 때까지 한국어 문서에 흔한 기호(`·`, `※`, `「」`, `《》`, `…` 등)가 든 토큰으로 채웁니다.

## 측정 다시 하기

서버에 다른 요청이 없을 때 돌립니다. `/metrics` 차이로 채택률을 계산하기 때문입니다.

```bash
python3 recipe/benchmarks/bench_lang.py --label v16b-ko --out bench_lang.json
python3 recipe/benchmarks/bench_copy_streams.py --streams 1 --out copy-streams-1.json
```

## 알려진 점

- 원본 레포의 개인정보 검사(`recipe/ci/check_privacy.py`)는 git 기록 전체를 봅니다. 원본의 과거 커밋 `e301903`에 있는 `AGENTS.md`의 예시 호스트 이름 때문에 원본과 이 포크 모두 1건으로 실패합니다. 이 포크가 더한 파일에서는 나오지 않습니다.
- 한국어 측정 질문은 두 가지뿐입니다. 다른 종류의 한국어 글에서는 수치가 다를 수 있습니다.
- 동시 요청이 많을 때(2명 이상)의 한국어 처리량은 아직 재지 않았습니다.

## 라이선스

Apache-2.0입니다. 원본과 원작자 표기는 [NOTICE](NOTICE)에 그대로 두었고, 이 포크가 바꾼 파일도 NOTICE에 적었습니다.
