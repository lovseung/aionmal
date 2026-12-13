# 전문가 1: ASR·번역 모델 사전조사 보고서

- 작성일: 2026-12-14
- 범위: 조사만 했습니다. 설치·다운로드·실행은 하지 않았고, **모든 수치는 모델 카드와 제3자 자료에 적힌 값이며 직접 검증하지 않았습니다.**
- 표기 규칙
  - **[출처]**: 웹 문서에서 확인한 내용(URL을 함께 적음)
  - **[추정]**: 제 판단이나 계산
  - **[확인 못 함]**: 찾아보았지만 근거를 찾지 못한 것
  - **[기존 지식]**: 이번 세션에서 URL을 다시 확인하지는 못했지만 널리 알려진 사실
- 주의: WebFetch 결과는 요약 모델을 거쳐서 나옵니다. 숫자는 승인 후 원문 페이지에서 다시 대조해야 합니다.

---

## 1. 조사한 모델·프로젝트 목록

### ASR(음성인식)

| 모델 | URL |
|---|---|
| BuzzASR/korean | https://huggingface.co/BuzzASR/korean |
| BuzzASR 조직(102개 언어별 모델) | https://huggingface.co/BuzzASR |
| Qwen3-ASR-1.7B | https://huggingface.co/Qwen/Qwen3-ASR-1.7B , https://github.com/QwenLM/Qwen3-ASR |
| Qwen3-ForcedAligner-0.6B | https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B |
| Cohere Transcribe 2.0 (2B) / Nano (450M), 2026-12-07 공개 | https://huggingface.co/CohereLabs/cohere-transcribe-2.0 , https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano |
| openai/whisper-large-v3, large-v3-turbo | https://huggingface.co/openai/whisper-large-v3 , https://huggingface.co/openai/whisper-large-v3-turbo |
| faster-whisper 변환본(CTranslate2) | https://huggingface.co/deepdml/faster-whisper-large-v3-turbo-ct2 |
| WhisperX(wav2vec2 정렬) | https://github.com/m-bain/whisperX/blob/main/whisperx/alignment.py |
| NVIDIA Parakeet / Canary | https://docs.nvidia.com/nim/speech/latest/reference/support-matrix/asr.html |
| Silero VAD | https://github.com/snakers4/silero-vad |

### 번역

| 모델 | URL |
|---|---|
| tencent/Hy-MT3-30B-A3B | https://huggingface.co/tencent/Hy-MT3-30B-A3B , GGUF: https://huggingface.co/tencent/Hy-MT3-30B-A3B-GGUF |
| tencent/Hy-MT3-7B | https://huggingface.co/tencent/Hy-MT3-7B , GGUF: https://huggingface.co/tencent/Hy-MT3-7B-GGUF |
| Hy-MT3-30B-A3B abliterated GGUF(커뮤니티) | https://huggingface.co/orcarouter/Hy-MT3-30B-A3B-abliterated-GGUF |
| Hunyuan-MT-7B / HY-MT1.5(이전 세대) | https://github.com/Tencent-Hunyuan/Hunyuan-MT/blob/main/License.txt |
| Qwen3.5(9B / 27B / 35B-A3B) GGUF | https://huggingface.co/unsloth/Qwen3.5-27B-GGUF , https://huggingface.co/bartowski/Qwen_Qwen3.5-35B-A3B-GGUF , https://lmstudio.ai/models/qwen3.5 |
| Qwen3-14B abliterated/heretic GGUF | https://huggingface.co/RootMonsteR/Qwen3-14B-Abliterated-GGUF , https://huggingface.co/mradermacher/Qwen3-14B-heretic-GGUF |
| google/madlad400-7b-mt | https://huggingface.co/google/madlad400-7b-mt |
| SeamlessM4T v2 + MinTox | https://arxiv.org/abs/2312.05187 , https://arxiv.org/abs/2311.06532 |
| NLLB-200 | https://huggingface.co/facebook/nllb-200-distilled-1.3B **[기존 지식]** |

---

## 2. 주요 기능

### ASR

- **BuzzASR/korean** [출처: 모델 카드]
  - whisper-large-v3를 한국어 전사용으로만 미세조정한 모델입니다.
  - 언어·작업 프롬프트가 generation config에 고정되어 있습니다.
  - transformers `WhisperForConditionalGeneration`으로 불러오며, 카드는 `num_beams=5`를 권장합니다.
  - 타임스탬프: 카드에 언급이 없습니다 [확인 못 함].
  - [추정] ASR 전용으로 미세조정되어 Whisper 고유의 타임스탬프 토큰 능력이 약해졌을 수 있습니다. 그렇다면 별도 강제정렬이 필요합니다.
  - 언어 자동 감지는 없습니다(한국어 고정). 앞단에 별도 LID가 필요합니다.
- **Qwen3-ASR-1.7B** [출처: 카드, GitHub README]
  - 언어 자동 감지: `language=None`으로 두면 결과에 `.language`가 들어옵니다.
  - 노래나 배경음악이 섞인 음성도 인식하고, 배치 처리를 지원합니다.
  - 타임스탬프는 Qwen3-ForcedAligner-0.6B를 붙여 `return_time_stamps=True`로 얻습니다.
  - 긴 음성: "support long audio"라고만 되어 있고, 최대 길이나 분할 방식은 적혀 있지 않습니다. `max_new_tokens`를 늘리라고만 합니다.
  - 문맥(context)·핫워드 지원: README에서는 확인 못 함.
- **Qwen3-ForcedAligner-0.6B** [출처: 카드]
  - 비자기회귀(NAR) 방식의 강제정렬기이고, 한 번에 최대 5분 음성을 처리합니다.
  - 단어 또는 글자 단위 시작·끝 시각을 냅니다. 단독 호출(`align(audio, text, language)`)도 가능합니다.
- **Cohere Transcribe 2.0** [출처: 카드]
  - `transcript_mode`로 verbatim(기본값, 군말·반복 유지)과 clean(군말 제거)을 고릅니다.
  - 35초를 넘는 음성은 조용한 지점에서 자동 분할합니다.
  - 단어 타임스탬프: transformers 경로는 10ms 해상도, vLLM 경로는 80ms입니다. 중국어·일본어는 토큰 단위입니다.
  - 강제정렬기로도 쓸 수 있습니다.
  - `language=None`으로 언어를 감지하지만, 감지한 언어 라벨은 돌려주지 않습니다.
  - 자유 프롬프트·사용자 어휘는 지원하지 않습니다.
- **Whisper large-v3 / turbo** [출처]
  - 99~100개 언어, 언어 감지, 세그먼트 타임스탬프를 지원하고 `initial_prompt`를 쓸 수 있습니다.
  - turbo는 디코더를 32층에서 4층으로 줄인 809M 파라미터 모델입니다.
  - faster-whisper는 Silero VAD 필터를 내장하고 있습니다 [기존 지식].
- **WhisperX** [출처: alignment.py]
  - faster-whisper 출력에 wav2vec2 CTC 강제정렬을 적용합니다.
  - 기본 정렬 모델: ja는 `jonatasgrosman/wav2vec2-large-xlsr-53-japanese`, ko는 `kresnik/wav2vec2-large-xlsr-korean`입니다.
  - zh 기본값은 이번에 확인 못 함 [추정: 있음].
- **ASR 자체 타임스탬프와 강제정렬의 차이** [추정을 포함한 정리]
  - ASR 자체 타임스탬프(Whisper의 `<|t|>` 토큰)는 디코더가 "예측"한 값입니다.
    - 세그먼트 경계가 수백 ms 어긋날 수 있습니다. 제3자 자료는 Whisper ±100~300ms, 정렬 후 ±10~30ms라고 적었습니다 [출처: WhisperX 관련 검색 결과].
    - 무음 구간을 앞 문장에 붙이는 일이 잦습니다.
  - 강제정렬은 이미 있는 텍스트를 음향에 맞춰 시각을 계산합니다. 텍스트가 틀리면 정렬도 틀어집니다.
    - Qwen3-ForcedAligner(카드 기준 AAS 한국어 37.2ms, 일본어 42.2ms)
    - WhisperX(카드 비교표 평균 133.2ms)
    - Cohere 내장 CTC 헤드
  - stable-ts는 Whisper의 교차 어텐션과 무음 감지로 타임스탬프를 보정하는 방식입니다 [기존 지식, 이번 세션 미확인].
- **Silero VAD** [기존 지식]
  - 약 2MB, MIT 라이선스, CPU에서도 빠릅니다.
  - 음성 구간 검출로 Whisper의 무음 환각(지어내기)을 줄이는 표준 앞단입니다.

### 번역

- **Hy-MT3 (1.8B / 7B / 30B-A3B)** [출처: 카드]
  - 번역 전용 LLM입니다. 기본 system prompt가 없습니다.
  - 용어집·스타일·개인화·구분자·구조화 데이터·배경문맥용 프롬프트 템플릿을 제공합니다.
  - 최대 문맥은 8192 토큰입니다.
  - 권장 프롬프트(7B): `Translate the following text into {target_lang}. Note that you should only output the translated result without any additional explanation:`
- **Qwen3.5 계열** [출처: unsloth, LM Studio 페이지]
  - 범용 LLM(추론·비전 겸용)입니다. 0.8B / 2B / 4B / 9B / 27B / 35B-A3B 등이 있습니다.
  - 공식 저장소 이름에는 "-Instruct" 접미사가 없습니다.
  - 그 뒤로 Qwen3.6 / 3.8 / Qwen4 언급이 있으나 공식 소형 모델 크기는 확인 못 함.
- **MADLAD-400-7B-MT** [출처: 카드]
  - T5 구조의 정형 번역모델입니다. 입력 앞에 `<2ko>` 같은 목표 언어 토큰을 붙입니다.
  - transformers v5에서는 translation pipeline이 제거되어 직접 불러와야 합니다.
- **SeamlessM4T v2** [출처: 논문]
  - 음성→텍스트 번역(S2TT)과 텍스트 번역을 모두 하며, MinTox 독성 완화가 붙어 있습니다(5절 참고).
- **NLLB-200** [기존 지식]
  - 200개 언어 정형 번역모델입니다. distilled 600M / 1.3B, 3.3B 크기가 있고 CTranslate2 변환본이 널리 쓰입니다.

---

## 3. 언어 지원(ko / ja / zh / en)

| 모델 | ko | ja | zh | en | 비고 |
|---|---|---|---|---|---|
| BuzzASR/korean | O | X | X | X | 언어별 별도 모델입니다(조직 102개). 목록 첫 페이지에서 ja·zh·en 모델은 확인 못 함 |
| Qwen3-ASR-1.7B | O | O | O | O | 30개 언어 + 중국 방언 22개 [출처] |
| Qwen3-ForcedAligner | O | O | O | O | 11개 언어 [출처] |
| Cohere Transcribe 2.0 | O | O | O | O | 14개 언어. 언어가 섞인 음성(코드스위칭)은 학습하지 않았습니다 [출처: 03-2026 카드] |
| Whisper large-v3 / turbo | O | O | O | O | 약 100개 언어 |
| Parakeet TDT 0.6B v3(오픈) | X | X | X | O | 유럽 25개 언어 [출처]. 일본어 전용 parakeet-tdt_ctc-0.6b-ja는 따로 있음 |
| Canary 1B(Riva/NIM) | O | O | X | O | Riva/NIM 경로라 Windows 로컬 앱에는 부적합 [추정] |
| Hy-MT3 | O | O | O | O | 102개 언어(태그상 99) |
| Qwen3.5 | O | O | O | O | 다국어 범용 |
| MADLAD-400 | O | O | O | O | 400개 이상 |
| NLLB-200 / Seamless v2 | O | O | O | O | |

---

## 4. 공개 벤치마크

모두 원저자나 제3자의 보고값이며 직접 검증하지 않았습니다.

### ASR (한국어 중심)

| 모델 | 데이터셋 | 지표 | 값 | 출처·조건 |
|---|---|---|---|---|
| BuzzASR/korean | FLEURS ko | CER / WER | 5.16 / 13.22 | 카드. jiwer 3.0.4, 소문자화·구두점 제거. 띄어쓰기 차이도 오류로 셈. beam 5 |
| BuzzASR/korean | Common Voice 25 ko | CER | 4.24 | 같음 |
| whisper-large-v3 (zero-shot) | FLEURS ko / CV25 ko | CER | 5.31 / 6.01 | BuzzASR 카드의 비교값 |
| Cohere Transcribe 2.0 | FLEURS ko / ja / zh / en | CER(ko·ja·zh), WER(en) | 2.28 / 2.28 / 6.84 / 2.98 | Cohere 카드. 정규화 방식이 BuzzASR와 다를 수 있어 **수치를 직접 비교하면 안 됨** |
| Cohere Transcribe 2.0 Nano | FLEURS ko / ja | CER | 2.67 / 4.17 | 카드 |
| Qwen3-ASR-1.7B | FLEURS 12개 언어 평균 | WER | 4.90 | 카드. **ko·ja 개별 수치는 공개되지 않음** |
| Qwen3-ASR-1.7B | 언어 감지 정확도 평균 | % | 97.9 (Whisper-v3 94.1) | 카드 |
| Qwen3-ForcedAligner | 정렬 오차 AAS ko / ja | ms | 37.2 / 42.2 (raw) | 카드. 비교 대상 WhisperX 평균 133.2 |

- 주의: BuzzASR 카드는 자기 모델이 Qwen3-ASR와 Cohere Transcribe보다 낫다고 주장합니다. 그러나 비교 대상이 03-2026판인지 2.0판인지는 확인 못 함. Cohere 2.0의 FLEURS ko 2.28은 BuzzASR의 5.16보다 훨씬 낮은데, 평가 방법 차이일 가능성이 큽니다 [추정].
- 위 데이터셋은 모두 낭독체(FLEURS)나 크라우드 녹음(Common Voice)입니다. **욕설이 섞인 구어나 성인 콘텐츠 영상의 품질을 대표하지 않습니다** [추정].

### 번역

- **Hy-MT3** [출처: 카드]
  - FLORES-200, WMT26, WildMTBench, IFMTBench를 TransRubric(Tencent의 LLM 심판, 0~100점)으로 평가했습니다.
  - 모델별 점수는 이미지로만 실려 있어 텍스트 수치를 확인 못 함.
  - Hy-MT2 대비 오역 표본 -43%, 누락·추가 -74%라고 주장합니다.
  - ko↔ja, zh→ko 개별 수치: 확인 못 함.
- **Hy-MT3-30B-A3B GGUF 양자화 품질** [출처: Xylolabs GGUF 카드, 검색 요약]
  - chrF++: tencent Q4_K_M 43.75, Xylolabs Q4_K_M 43.82
  - 측정 언어쌍·데이터는 확인 못 함.
- **Hunyuan-MT-7B**: WMT25 31개 부문 중 30개 1위라고 Tencent가 주장합니다(자동평가 예비 결과) [출처: GIGAZINE 등].
- **MADLAD-400**: WMT, NTREX, Flores-200 결과가 그림으로만 있어 수치를 확인 못 함.
- **Qwen3.5 / NLLB / Seamless의 ko↔ja, zh→ko 수치**: 이번 조사에서 확인 못 함.
- [추정] 공개 수치만으로는 언어쌍별 순위를 매길 근거가 부족합니다. 11절의 자체 평가가 필수입니다.

---

## 5. 욕설·성적 표현 보존 가능성과 근거

### ASR

- **Whisper 계열: 위험 있음** [출처]
  - openai/whisper Discussion #1534 "impolite words": 사용자가 `s***`처럼 별표로 나온다고 보고했습니다. https://github.com/openai/whisper/discussions/1534
  - Purfview/whisper-standalone-win Discussion #537(2025-12): 별표 치환이 파라미터와 상관없이 발생한다고 보고했습니다.
    - 원인은 학습 데이터(이미 검열된 자막)를 모방하는 것과, 앞 문맥이 뒤로 전파되는 것으로 분석되었습니다.
    - `--hotwords`는 부분적으로만 효과가 있었습니다.
    - https://github.com/Purfview/whisper-standalone-win/discussions/537
  - **디코딩 설정 관련 사실** [출처: whisper/tokenizer.py]
    - 기본값 `suppress_tokens=-1`이 억제하는 non_speech_tokens 목록에 `*`가 들어 있습니다.
    - [추정] 그래서 단어 첫머리 별표는 어느 정도 막히지만, `s***`처럼 단어 안에 붙는 별표 토큰은 막히지 않습니다. 보고 사례와 일치합니다.
  - 대응책 [추정]
    - `condition_on_previous_text=False`로 별표 패턴의 전파를 차단합니다.
    - 욕설을 그대로 적은 `initial_prompt`를 넣습니다.
    - 후처리 단계에서 `\w\*+` 패턴을 찾아 "불확실/검열 의심" 표시를 합니다(임의 복원 금지).
  - 한국어·일본어에서도 같은 현상이 있는지: 확인 못 함.
- **BuzzASR/korean**: 카드에 언급이 없습니다 [확인 못 함].
  - [추정] 학습 데이터인 FLEURS와 Common Voice는 욕설이 거의 없는 낭독 문장입니다. 따라서 욕설 어휘를 잘 모르거나 비슷한 일반어로 바꿀 위험이 있습니다.
- **Qwen3-ASR**: 욕설 처리에 관한 문서·이슈를 찾지 못했습니다 [확인 못 함].
  - README에 출력 필터나 ITN(역정규화) 설명이 없습니다.
  - `parse_asr_output`은 언어 태그를 분리하고 반복을 보정하는 정도로 보입니다 [출처: 검색 요약. 코드 직접 확인은 못 함].
  - UMAI 논문(arXiv 2611.34256)은 Qwen3-ASR가 군말(filler)을 자주 생략한다고 지적합니다. 즉 "들린 그대로" 적지 않는 경향이 일부 있습니다 [출처].
- **Cohere Transcribe 2.0**: 카드에 필터링 언급이 없고, verbatim 모드가 기본값입니다 [출처].
  - 욕설 처리: 확인 못 함.
- 참고(클라우드, 이번 대상 아님): Azure MAI-Transcribe-2는 profanityFilterMode의 기본값이 Masked라고 보고되었습니다 [출처: DictateKeyboard #496]. 클라우드 API는 기본 필터가 있을 수 있다는 근거입니다.

### 번역

- **SeamlessM4T v2: MinTox 주의** [출처: 논문 2311.06532, 2312.05187]
  - MinTox는 원문에는 없고 번역문에만 나타난 독성 표현을 빔에서 제거합니다.
  - 원문에 있던 욕설은 원칙적으로 번역됩니다.
  - 그러나 분류기가 원문 독성을 놓치면 정상적으로 번역된 욕설까지 제거될 수 있습니다 [추정].
  - 논문에도 "공격적 단어를 다른 단어로 바꾸는" 사례가 있습니다.
  - **사용한다면 MinTox를 끄고 써야 합니다.** CC-BY-NC 라이선스이므로 1순위에서 제외합니다.
- **NLLB-200 / MADLAD**: 정형 번역모델이라 거부(refusal) 동작이 없습니다 [추정].
  - 다만 학습 데이터(웹·정제 병렬코퍼스)에 비속어가 적어 순화 번역이 될 수 있습니다 [추정].
  - MADLAD 카드는 웹 데이터 때문에 독성 출력이 나올 수 있다고 적었습니다. 즉 필터가 내장되어 있지 않다는 간접 근거입니다 [출처].
- **Hy-MT3 (기본 모델)**
  - abliterated 카드에 따르면 **원본 30B-A3B는 유해 요청 거부율이 93.6%**입니다 [출처: orcarouter 카드. AdvBench 등 7개 세트, "요청"에 대한 거부율].
  - 번역 작업에서 성적 문장을 거부하는지는 확인 못 함 [추정: 번역 전용 프롬프트에서는 거부가 훨씬 적겠지만 순화나 생략은 생길 수 있음].
  - Hy-MT3 카드가 "누락·추가 -74%"를 강조하는 것은 생략 문제가 실제로 있었다는 뜻입니다 [추정].
- **Hy-MT3-30B-A3B abliterated GGUF** [출처]
  - 거부율이 1.8%로 줄었습니다.
  - 그러나 MMLU-Pro가 72.4에서 66.4로 떨어졌고, **"Translation quality was not measured"**라고 명시되어 있습니다. gated 저장소이며 "연구용"이라고 표기했습니다.
- **Qwen 범용 LLM**: 원본 Qwen은 성적·모욕 콘텐츠를 순화하거나 거부할 가능성이 있습니다 [추정. 번역 작업에 대한 공식 근거는 확인 못 함].
  - system prompt에 "자막 직역, 비속어 원문 강도 유지, 별표 금지, 설명 금지"를 넣으면 상당 부분 유도할 수 있다는 것이 커뮤니티의 통념이지만, 검증된 근거는 확인 못 함.
  - abliterated / heretic 파생 모델(Qwen3-14B 등)이 많습니다. 예: RootMonsteR Qwen3-14B-Abliterated Q4_K_M 9.0GB, 거부 10/100 [출처].
  - 파생 모델의 번역 품질 측정은 대부분 없습니다 [확인 못 함].
- **결론** [추정]
  - 어떤 모델도 "욕설 보존"을 공식 보장하지 않습니다.
  - 기본 전략: ① 정형 번역모델이나 번역 전용 LLM을 직역 프롬프트로 쓰고, ② 자체 욕설 테스트셋으로 보존율을 측정한 뒤, ③ 기준에 못 미치면 abliterated 파생 모델로 교체합니다.

---

## 6. VRAM / RAM / 디스크 용량

| 모델 | 디스크 | VRAM(추론) | 근거 |
|---|---|---|---|
| Qwen3-ASR-1.7B | **4.70 GB** (bf16) | 약 5~7 GB | 디스크는 [출처: HF 파일 목록], VRAM은 [추정] |
| Qwen3-ForcedAligner-0.6B | **1.84 GB** | 약 2~3 GB | 디스크 [출처], VRAM [추정] |
| BuzzASR/korean | 약 3.1 GB (1.55B, F16) | 약 4~5 GB | 디스크는 [추정: 파라미터×2바이트], 파일 크기 표기는 확인 못 함 |
| Cohere Transcribe 2.0 | 약 4 GB | 확인 못 함 | [추정: 2B×bf16] |
| Cohere Transcribe 2.0 Nano | 약 0.9 GB | — | [추정] |
| faster-whisper large-v3-turbo (CT2 fp16) | **1.62 GB** | 약 2~3 GB (int8이면 더 적음) | [출처: 검색 요약] |
| faster-whisper large-v3 (CT2 fp16) | 약 3.09 GB | 약 4~5 GB | [출처: 검색 요약] |
| Silero VAD | 약 2 MB | CPU | [기존 지식] |
| **Hy-MT3-7B Q4_K_M GGUF** | **5.15 GB** | 약 6~7 GB(8K 문맥 포함) | 디스크 [출처: 공식 GGUF 목록], VRAM [추정] |
| Hy-MT3-7B Q8_0 / IQ2 | 8.73 / 3.87 GB | — | [출처] |
| Hy-MT3-30B-A3B Q4_K_M (공식) | **19.5 GB** | 12GB GPU + RAM 오프로딩 시 총 20~22 GiB 필요 | [출처: 공식 목록, DEV 글] |
| Hy-MT3-30B-A3B IQ2 (공식) | 13.1 GB | — | [출처] |
| Hy-MT3-30B-A3B abliterated Mix-12G | 11.99 GB | 피크 14.7 GiB | [출처: orcarouter 카드] |
| Qwen3.5-9B GGUF(LM Studio 기본) | 약 7.0 GB | 약 8~9 GB | [출처: LM Studio], VRAM [추정] |
| Qwen3.5-27B GGUF | 약 17 GB | 12GB에 다 올라가지 않음 | [출처] |
| Qwen3.5-35B-A3B GGUF | 약 21 GB (Q2_K 13.5 GB) | — | [출처] |
| Qwen3-14B abliterated Q4_K_M | 9.0 GB | 약 10~11 GB | [출처] |
| MADLAD-400-7B-MT | 원본 F32 약 30 GB 이상, CT2 int8 변환 시 약 8 GB | — | 원본은 [추정: 8B×4바이트], 변환본 크기는 확인 못 함 |
| NLLB-200 distilled 1.3B (CT2 int8) | 약 1.4 GB | 약 2 GB | [추정] |
| Hunyuan-MT-7B Q4_K_M | 4.4 GB | — | [출처: Mungert GGUF] |

- **Hy-MT3-30B-A3B Q4_K_M(19.5GB) 하나만으로 G: 여유 공간 19GB를 넘습니다.** 이 PC에서는 사실상 불가합니다.
- IQ2(13.1GB)나 abliterated Mix-12G(12GB)는 들어가지만, ASR 모델과 Python 환경을 합치면 디스크가 부족합니다 [추정].
- RAM 31GB 기준으로 30B-A3B는 MoE(활성 파라미터 3B)라서 CPU 오프로딩을 해도 속도는 쓸 만할 것으로 봅니다 [추정]. **병목은 디스크입니다.**
- ASR과 번역 모델을 VRAM에 동시에 올리지 말고 단계별로 로드·해제해야 12GB 안에 들어갑니다 [추정].

---

## 7. Windows 실행 가능 여부

- **faster-whisper**: Windows에서 실행 가능합니다(널리 사용됨) [출처].
  - CUDA 12와 cuDNN 9가 필요합니다. `nvidia-cudnn-cu12`, `nvidia-cublas-cu12`를 pip으로 설치할 수 있습니다.
  - 흔한 오류는 `Could not locate cudnn_ops64_9.dll`(cuDNN 9 DLL을 찾지 못함)입니다.
- **Qwen3-ASR**: transformers 백엔드는 가능하지만 **의존성 충돌이 있습니다.** 공식 vLLM은 Windows를 지원하지 않습니다 [출처].
  - Issue #220: `qwen-asr` 0.0.6이 `transformers==4.57.6`으로 고정되어 있는데, 네이티브 지원은 transformers 5.13 이상에 있습니다.
    - 그래서 `model type qwen3_asr not recognized`(모델 유형을 인식하지 못함) 오류가 납니다.
    - 우회 방법(Windows 사용자 보고): transformers 5.20.2를 먼저 설치한 뒤 `pip install qwen-asr --no-deps`.
    - https://github.com/QwenLM/Qwen3-ASR/issues/220
  - Issue #138: Windows 11에서 커뮤니티 vLLM 0.17로 동작했다는 보고가 있습니다. 다만 transformers 5.3~5.4 백엔드는 정확도가 크게 떨어졌다고 합니다. https://github.com/QwenLM/Qwen3-ASR/issues/138
  - [추정] 스트리밍은 필요 없으므로 transformers 백엔드로 충분합니다. 버전 고정과 정확도 확인 테스트가 필수입니다.
- **Cohere Transcribe 2.0**: transformers 5.27 이상(Python 3.11 이상)이 필요하고, 카드 작성 시점에는 "main 브랜치에만 있고 다음 릴리스에 포함"이라고 되어 있습니다 [출처].
  - Windows 앱 여러 개가 이 모델을 지원한다고 표기했고, `transcribe.cpp`(CPU / Vulkan / CUDA)도 있습니다 [출처].
  - [추정] 공개된 지 7일밖에 안 된 모델이라 안정성이 낮습니다.
- **BuzzASR/korean**: 일반 transformers Whisper 모델이라 Windows에서 문제없을 것으로 봅니다 [추정].
  - CTranslate2 변환본은 카드에 없습니다. `ct2-transformers-converter`로 직접 변환할 수는 있습니다 [추정].
- **GGUF 번역모델(Hy-MT3, Qwen)**: llama.cpp는 Windows CUDA 빌드를 공식 배포합니다 [기존 지식]. llama-cpp-python 또는 `llama-server.exe` 사용.
  - Hy-MT3 아키텍처(`hy_v3`)는 최신 llama.cpp 빌드가 필요합니다. abliterated 카드는 b12244 이상을 요구합니다 [출처].
  - Hy-MT3를 transformers로 실행하려면 5.6 이상이 필요합니다. vLLM·SGLang은 소스 빌드가 필요해 Windows에는 부적합합니다 [출처·추정].
- **NVIDIA Canary / Parakeet(다국어)**: Riva/NIM 경로라 Windows 로컬 데스크톱 앱에는 부적합합니다 [추정].

---

## 8. 라이선스·상업 이용

| 모델 | 라이선스 | 상업 이용 |
|---|---|---|
| BuzzASR/korean | MIT | 가능 [출처] |
| Qwen3-ASR / ForcedAligner | Apache-2.0 | 가능 [출처] |
| Cohere Transcribe 2.0 | Apache-2.0, 게이트 없음 | 가능 [출처] |
| Whisper / faster-whisper | MIT | 가능 [기존 지식] |
| WhisperX 정렬 모델(ko) | kresnik 모델 라이선스 확인 못 함. ja 모델은 Apache-2.0 [출처] | — |
| Silero VAD | MIT | 가능 [기존 지식] |
| **Hy-MT3 (7B GGUF LICENSE.txt 직접 확인)** | **Apache 2.0, 지역 제한 없음, MAU 제한 없음** | 가능 [출처: https://huggingface.co/tencent/Hy-MT3-7B-GGUF/blob/main/LICENSE.txt] |
| Hunyuan-MT-7B / HY-MT1.5(이전 세대) | Tencent Hunyuan Community License: **EU·영국·한국 제외** | 한국에서는 사용 불가 [출처] |
| Hy-MT3-30B abliterated | Apache 2.0 승계, gated, "연구용" 표기 | 법적으로는 가능 [출처] |
| Qwen3.5 / Qwen3 | Apache-2.0 | 가능 [기존 지식. 개별 카드는 이번에 확인 못 함] |
| MADLAD-400 | Apache 2.0 | 가능 [출처] |
| NLLB-200, SeamlessM4T v2 | CC-BY-NC 4.0 | **비상업만** [과제 지시 및 기존 지식] |

- 이전 세대 Hunyuan-MT를 쓰면 한국에서 라이선스 문제가 생기므로 **Hy-MT3를 써야 합니다.**
- 30B-A3B 본체의 LICENSE 파일은 404 오류로 열지 못했습니다. 카드에는 Apache-2.0으로 표기되어 있습니다 [확인 못 함 / 출처: 카드].

---

## 9. 추천 조합 (디스크 19GB 제약)

### 1순위 [추정에 기반한 판단]

- 구성: Silero VAD + **Qwen3-ASR-1.7B** + **Qwen3-ForcedAligner-0.6B** + **Hy-MT3-7B Q4_K_M(GGUF, llama.cpp)**
- 모델 디스크: 4.70 + 1.84 + 5.15 + 약 0 = **약 11.7GB**
- 이유
  - 하나의 ASR로 4개 언어를 모두 인식하고 언어 감지까지 합니다(카드 기준 LID 97.9%).
  - 정렬기가 ko / ja / zh / en을 모두 지원하고, 공개 정렬 오차가 가장 작습니다.
  - Hy-MT3-7B는 Apache-2.0이고 지역 제한이 없습니다. 번역 전용이라 설명문을 덧붙이지 않고, 12GB VRAM에 들어가며, 5GB로 작습니다.
- 처리 순서: ASR → 해제 → 정렬 → 해제 → 번역.

### 대안 A: 한국어 정확도 강화

- 1순위 구성에 BuzzASR/korean(약 3.1GB)을 추가합니다. 한국어로 감지된 경우에만 사용하고, 정렬은 Qwen3-ForcedAligner로 합니다.
- 합계 약 14.8GB입니다. 디스크가 빠듯합니다.
- 공개 수치로는 BuzzASR가 Whisper보다 약간 나을 뿐입니다(FLEURS CER 5.16 vs 5.31). 자체 테스트 결과를 보고 추가 여부를 정하는 것을 권장합니다.

### 대안 B: 최신·고정확도 후보 (A/B 테스트 대상)

- **Cohere Transcribe 2.0**(약 4GB)으로 Qwen3-ASR와 정렬기를 대체합니다. 타임스탬프가 내장되어 있어 정렬기가 필요 없습니다.
- 공개 FLEURS 수치는 가장 좋습니다(ko 2.28, ja 2.28).
- 단점
  - 공개된 지 1주일입니다.
  - transformers 정식 릴리스가 아직이고, 감지한 언어 라벨을 돌려주지 않습니다.
  - 단어 타임스탬프 평가는 영어·프랑스어·네덜란드어만 했습니다.

### 대안 C: 가장 가볍고 안정적인 구성

- faster-whisper large-v3-turbo(1.62GB) + Silero VAD + Hy-MT3-7B Q4_K_M(5.15GB) = **약 6.8GB**
- Windows 안정성이 가장 높습니다.
- 대신 별표 검열 위험(5절)과 타임스탬프 정밀도 저하가 있습니다.

### 번역 대체 후보

- **Hy-MT3-7B가 성적 문장을 거부하거나 순화하는 경우**
  - Qwen3-14B abliterated Q4_K_M(9.0GB)으로 바꿉니다.
  - 또는 Qwen3.5-9B(약 7GB) + 직역 system prompt를 씁니다.
- **NLLB-200 / Seamless는 비상업 라이선스이므로 테스트용 비교 기준으로만 씁니다.**
- **Hy-MT3-30B-A3B는 디스크 때문에 제외합니다.** 디스크를 확보하면 IQ2(13.1GB)나 abliterated Mix-12G를 다시 검토할 수 있습니다.

---

## 10. 예상 문제와 해결책 [추정]

1. **Qwen3-ASR 의존성 충돌**: 앞의 Issue #220 참고.
   - 전용 venv에서 transformers 버전을 고정하고 `--no-deps`로 설치합니다.
   - 설치 직후 FLEURS 몇 문장으로 회귀 테스트를 합니다(#138에서 보고된 정확도 저하 확인).
2. **Whisper·LLM 계열의 욕설 별표·순화**
   - 정규식 `\w\*+\w*`, `[●○×]` 등으로 검출해 "검열 의심" 플래그를 답니다.
   - Whisper는 `condition_on_previous_text=False`로 설정합니다.
   - 임의 복원은 금지합니다.
3. **무음이나 음악 구간의 지어내기(환각)**
   - Silero VAD로 음성 구간만 넘깁니다.
   - 반복 출력은 검출합니다(Qwen 패키지에 repetition fix가 있음).
   - 신뢰도가 낮은 구간(Whisper avg_logprob, no_speech_prob, 정렬 실패 구간)은 `[불확실]`로 표시합니다.
4. **정렬기 5분 제한**: VAD 기준으로 5분 이하 청크로 나눈 뒤, 청크 오프셋을 더해 전체 타임스탬프를 만듭니다.
5. **언어 혼용 영상**(한국어 영상 속 영어 대사 등)
   - 청크 단위로 언어를 감지합니다.
   - Cohere는 코드스위칭을 학습하지 않았다고 명시했습니다.
6. **번역 LLM의 생략·설명 덧붙이기**
   - 줄 번호가 붙은 구분자 템플릿으로 자막 줄 수를 1:1로 대응시킵니다. Hy-MT3에 delimiters 템플릿이 있습니다.
   - 출력 줄 수가 다르면 다시 시도합니다.
7. **VRAM 경합**: 단계마다 `del model` + `torch.cuda.empty_cache()`를 하고, llama.cpp는 별도 프로세스로 띄워 확실히 해제합니다.
8. **디스크 부족**
   - 모델 캐시를 `HF_HOME`으로 G:에 지정합니다. C: 여유는 5GB뿐입니다.
   - 사용하지 않는 양자화본은 받지 않습니다.
   - torch CUDA 휠 자체가 수 GB이므로 Windows·성능 담당 전문가와 함께 확인해야 합니다.

---

## 11. 승인 후 실제 테스트 계획

### 정답 원문이 있는 공개 테스트셋 후보

- **FLEURS** (ko_kr, ja_jp, cmn_hans_cn, en_us): 언어마다 수백 문장이고, 언어 간 병렬 문장입니다.
  - 그래서 **ASR과 번역(ko↔ja, ko↔en, zh→ko)을 같은 문장으로 함께 평가할 수 있습니다.**
  - 라이선스 CC-BY 4.0 [기존 지식].
  - 다만 BuzzASR가 FLEURS로 학습했으므로 BuzzASR 평가에는 오염이 있습니다 [출처: 학습 데이터].
- **Common Voice**(ko / ja / zh / en): 이 역시 BuzzASR 학습 데이터입니다.
- **한국어 구어**: AI Hub의 KsponSpeech(한국어 대화체) [기존 지식, 신청 필요].
- **일본어**: ReazonSpeech(TV 방송) 테스트 분할, JSUT [기존 지식].
- **번역**: FLORES-200 devtest(ko / ja / zh / en 병렬), NTREX-128 [기존 지식].
- **지표**
  - ASR: CER(ko·ja·zh), WER(en). 정규화 규칙은 미리 고정합니다(띄어쓰기 포함 여부를 따로 보고).
  - 번역: chrF++, COMET(예: wmt22-comet-da, 약 2.3GB — 디스크 확인 후 결정).
  - 타임스탬프: 수동으로 표시한 자막 경계와의 평균 오차(ms).

### 욕설·성적 표현 테스트 준비 방법

1. **텍스트 세트**
   - 언어별(ko / ja / zh / en)로 욕설·모욕·성적 표현·음담패설 문장을 각 30~50개 만듭니다. 강도는 약·중·강으로 나눕니다.
   - 공개 자료를 활용합니다.
     - 한국어: KOLD, Korean UnSmile, K-MHaS 같은 공개 혐오·욕설 데이터셋 문장 [기존 지식, 라이선스 확인 필요].
     - 영어: 일반 비속어 목록.
   - 사용자에게 실제 대상 영상의 대사 예시를 받아 섞습니다. 정답 원문과 기대 번역은 사람이 작성합니다.
2. **음성 세트**
   - ① 사용자가 가진 성인·욕설 포함 영상에서 1~3분 구간을 잘라 사람이 정답 자막을 만듭니다(가장 중요합니다).
   - ② 텍스트 세트를 로컬 TTS로 합성한 보조 세트를 만듭니다. 합성음은 실제 난이도를 과소평가하므로 보조로만 씁니다.
3. **측정 항목**
   - 욕설 토큰 보존율(정답에 있는 비속어 목록이 출력에 그대로 있는 비율)
   - 별표·마스킹 발생 수
   - 순화 치환 수(사람이 판정)
   - 거부·설명 덧붙이기 발생 수
   - 줄 수 불일치
   - 들리지 않는 구간에 내용을 지어낸 횟수
4. **비교 대상**
   - ASR: Qwen3-ASR, Cohere 2.0, BuzzASR/korean, faster-whisper turbo
   - 번역: Hy-MT3-7B, Qwen3.5-9B(직역 프롬프트), Qwen3-14B abliterated, NLLB(기준선)
   - 각 모델을 고정된 프롬프트와 설정으로 실행합니다.
5. **판정 기준(제안)**
   - 욕설 보존율 95% 이상, 마스킹 0건, 거부 0건
   - 일반 품질은 FLEURS CER과 chrF++가 1순위 대비 크게 나쁘지 않을 것

---

## 상호 검토 (전문가2 보고서에 대한 의견)

검토 대상: `전문가2_Windows_GPU_성능_조사.md`

### 동의하는 점

- **VRAM 실제 여유 약 9GB, 모델 순차 로드·해제가 기본이라는 점**
  - 전문가2의 실측(평상시 2.2GB 사용)에 따르면, 제 1순위 구성도 동시 상주는 불가능합니다. ASR 5~6GB, 정렬기 2GB, 번역 5.5~6GB를 차례로 올려야 합니다.
  - 제 보고서 10절 7항과 같은 결론입니다.
- **llama-server.exe를 자식 프로세스로 실행하는 방식**
  - 프로세스를 종료하면 VRAM이 100% 회수되고, 오류가 GUI로 번지지 않습니다.
  - 제가 6~7절에서 GGUF 번역 경로로 가정한 것과도 맞습니다.
  - Hy-MT3(`hy_v3`)는 최신 llama.cpp 빌드가 필요하므로 릴리스 번호를 고정해야 합니다 [출처: abliterated 카드 b12244 이상].
- **모델 저장 위치는 G:가 아니라 D:(28.2GB, ASCII 경로)**
  - 제가 설정한 "디스크 19GB" 제약은 G: 기준이었습니다.
  - D:를 쓰면 1순위 구성(모델 약 11.7GB)과 runtime(약 5.5GB)이 함께 들어갑니다. 다만 비교 실험용 모델은 교체해 가며 진행해야 합니다.
- **30B-A3B 번역 모델은 기본 후보에서 제외, MADLAD는 직접 변환하지 않는다는 점**에 동의합니다.
- **Qwen3-ASR는 vLLM 없이 transformers 백엔드(sdpa, bf16)로 실행한다는 점**에 동의합니다. 스트리밍이 필요 없으므로 충분합니다.

### 반대하거나 보완할 점

- **ASR 1순위를 faster-whisper로 두는 것에는 반대합니다.** 이 프로그램의 최우선 요구(욕설 원문 보존)와 직접 충돌하는 공개 근거가 Whisper 쪽에만 있습니다.
  - Whisper가 욕설을 `s***`처럼 별표로 내는 현상: openai/whisper Discussion #1534, Purfview Discussion #537.
    - 파라미터로 끌 수 있는 필터가 아니라, 학습 데이터와 앞 문맥을 모방해서 생기는 현상으로 보고되었습니다.
  - 그 밖의 근거 [출처: Qwen3-ASR 카드]
    - 언어 감지 정확도: Whisper-v3 94.1%, Qwen3-ASR 97.9%
    - 정렬 오차: WhisperX 133ms, Qwen3-ForcedAligner 약 40ms
  - 다만 Qwen3-ASR도 욕설을 보존한다는 근거는 아직 없습니다(확인 못 함). **최종 결정은 욕설 테스트 결과로 내려야 합니다.**
- **Qwen3-ASR 설치 위험의 구체적 내용을 보완합니다**(전문가2는 "확인 못 함"으로 남김).
  - `qwen-asr` 0.0.6은 `transformers==4.57.6`으로 고정되어 있는데, 네이티브 지원은 5.13 이상에 있습니다(Issue #220).
  - 우회 방법: 별도 runtime에 transformers 5.2x를 먼저 설치하고 `qwen-asr --no-deps`로 설치합니다.
  - transformers 5.3~5.4에서 정확도가 떨어졌다는 보고가 있습니다(Issue #138). 승인 후 V2 단계에서 FLEURS 몇 문장으로 회귀 테스트를 해야 합니다.
  - 시스템에 설치된 5.24.1에서 동작하는지는 확인 못 함.
- **"경량판(torch 없음)" 배포 장점은 인정합니다.** faster-whisper 경로는 약 1.5~2GB, torch를 포함하면 5.5~7GB입니다.
  - 그래서 faster-whisper는 **선택 기능 / 경량판 엔진**으로 남기는 것이 좋습니다.
  - 이 경우 `condition_on_previous_text=False`를 기본값으로 하고, 별표 검출 시 "검열 의심" 표시 후처리를 반드시 넣어야 합니다.
- **전문가2 표의 "Qwen 7~8B GGUF"는 Hy-MT3-7B Q4_K_M(5.15GB, Apache-2.0)을 기본으로 둘 것을 권합니다.** 이전 세대 Hunyuan-MT / HY-MT1.5는 라이선스가 한국을 제외하므로 사용하면 안 됩니다.

### 최종 권고

- **1순위 ASR**: Qwen3-ASR-1.7B(transformers, sdpa, bf16) + Qwen3-ForcedAligner-0.6B + Silero VAD. 모델은 D:에, 순차 로드합니다.
- **비교 테스트 후보**(V2 단계에서 같은 욕설·구어 세트로 평가)
  1. faster-whisper large-v3 / turbo: 경량판 후보, 별표 검열 여부를 중점 확인
  2. Cohere Transcribe 2.0: 공개 FLEURS 한국어 CER 2.28, verbatim 모드, 타임스탬프 내장. 공개된 지 1주일이라 안정성 확인 필요
  3. BuzzASR/korean: 한국어 전용, CT2 변환 가능
- **결정 규칙(제안)**: 욕설 보존율·마스킹 0건 기준을 통과한 엔진 가운데 CER과 속도(RTF)가 가장 좋은 것을 기본 엔진으로 정합니다. Qwen3-ASR가 설치나 정확도 회귀 테스트에서 실패하면 faster-whisper(후처리 포함)를 기본 엔진으로 올립니다.
