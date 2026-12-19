"""모델 상세 정보(말풍선·'자세히' 창 공통). 새 모델은 INFO 에 같은 항목으로 한 덩어리만 더하면 된다.

근거 표시 규칙: '카드' = 모델 폴더의 공식 모델 카드(README.md), '파일' = GGUF 머리말 값(2026-12-20 직접 읽음),
'실측' = 이 PC(RTX 4070 Ti 12GB, RAM 32GB)에서 잰 값과 날짜. 확인하지 못한 것은 '미확인'으로 적는다(이름·크기로 성능을 추측하지 않음).
"""
from __future__ import annotations

from html import escape

KIND_NAMES = {"mt_special": "번역 특화 모델", "llm": "범용 언어 모델(LLM)", "asr": "음성 인식 모델", "align": "음성 정렬 도구",
              "diar": "화자 분리 도구"}

# think: 생각 모드(Thinking) 지원. 대화 템플릿에 enable_thinking 이 있고 모델 카드가 두 모드를 말하는 모델만 True.
INFO: dict[str, dict] = {
    "hy-mt3-7b": {
        "kind": "mt_special", "arch": "Dense(조밀형) · 32층 [파일]", "params": "전체 약 7B, 모두 계산에 씀 [카드·파일]",
        "quant": "Q4_K_M 4비트(4.8GB). 카드에는 FP8 판도 있음",
        "features": "Tencent 번역 전용 3세대(102개 언어). 번역 지시(용어·배경 설명)를 받는 공식 형식이 있음 [카드]",
        "good": "가장 빠름(실측 문장당 약 0.6초, 2026-12-15). 긴 영상 여러 개, 초벌 번역",
        "context": "앞 대사 몇 줄 정도의 문맥을 받음. 문장 교정·말투 조정 같은 지시 수행은 범용 LLM보다 약함(48문장 비교, 2026-12-15)",
        "langs": "102개 언어(한·영·일 포함). 공식 권장 문맥 길이 8,192토큰 [카드]",
        "limits": "생각 모드 없음. 욕설·성적 표현을 약하게 옮기는 경우가 있어 기본 번역은 Gemma 4 12B로 바꿈(사용자 결정 2026-12-15)",
        "hw": "12GB 카드에 전부 올라감. 그래픽 메모리 최대 8.7GB(화면이 쓰는 약 2.7GB 포함, 2026-12-20 실측), 켜기+첫 문장 98초", "think": False,
        "fit": {"en": "보통(빠른 초벌)", "ja": "보통(빠른 초벌)"},
        "src": "models/Hy-MT3-7B-GGUF/README.md, 작업기록 2026-12-15 48문장 비교"},
    "hy-mt3-30b": {
        "kind": "mt_special", "arch": "MoE(전문가 혼합) · 48층 · 전문가 128개 중 8개 사용 [파일]",
        "params": "전체 약 30B, 한 번에 계산에 쓰는 것 약 3B [카드]", "quant": "Q4_K_M 4비트(18.2GB)",
        "features": "Hy-MT3 최상위 모델. 카드 기준 같은 계산량 모델 중 번역 점수 최상위(non-thinking 비교) [카드]",
        "good": "7B보다 문맥·말투를 잘 살림. 꼭 잘 번역해야 하는 작품, 7B 결과가 어색할 때 다시 번역",
        "context": "7B보다 문맥 이해가 좋음(실측 비교는 7B 대비 정성 평가, 2026-12-15). 문장 교정 지시는 범용 LLM보다 약함",
        "langs": "102개 언어 [카드]", "limits": "12GB 카드에 다 안 들어가 일부를 CPU로 돌려 느림. 생각 모드는 템플릿 흔적만 있고 카드에 사용법이 없어 미확인(제공 안 함)",
        "hw": "12GB 카드에 다 안 들어가 그래픽+RAM 자동 분담. 그래픽 11.8GB 가득(화면이 쓰는 약 2.7GB 포함, 2026-12-20 실측), 켜기+첫 문장 280초", "think": False,
        "fit": {"en": "좋음(느림)", "ja": "좋음(느림)"}, "src": "models/Hy-MT3-30B-A3B-GGUF/README.md, GGUF 머리말"},
    "gemma4-12b": {
        "kind": "llm", "arch": "Dense(조밀형) · 48층 [파일]", "params": "전체 약 12B, 모두 계산에 씀 [파일 size_label]",
        "quant": "Q4_K 4비트(6.9GB). Google QAT(4비트 학습 보정) 판을 바탕으로 만든 검열 해제판 [카드]",
        "features": "Google Gemma 4 대화 모델의 검열 해제(abliterated)판. 거절 없이 욕설·성적 표현을 옮김 [카드]",
        "good": "기본 번역 모델. 정확하고 자연스러움(48문장 비교에서 7B보다 오역·약하게 옮김이 적음, 2026-12-15). AI 문맥 교정 기본 모델",
        "context": "앞뒤 대사·문맥 정리를 읽고 말투(반말·존댓말)를 맞추는 교정이 됨(AI 교정 시험 26·41개 통과, 2026-12-17)",
        "langs": "다국어(한·영·일 실사용 확인). 문맥 길이 262,144토큰 [파일]",
        "limits": "JSON 응답을 가끔 깨뜨림(교정 창에서 살려 냄). 생각 모드를 켜면 문장당 약 28초(끔 약 1초, 2026-12-20 실측 2문장)",
        "hw": "12GB 카드에 전부 올라감. 그래픽 메모리 최대 11.4GB(화면이 쓰는 약 2.7GB 포함, 2026-12-20 실측), 켜기+첫 문장 88초", "think": True,
        "fit": {"en": "좋음(추천)", "ja": "좋음(추천)"},
        "src": "models/gemma-4-12b-abliterated/README.md('thinking mode와 non-thinking mode 모두 검열 해제'), 작업기록 비교 2026-12-16(대사 100줄 19.4초)"},
    "gemma4-26b": {
        "kind": "llm", "arch": "MoE(전문가 혼합) · 30층 · 전문가 128개 중 8개 사용 [파일]",
        "params": "전체 약 26B, 한 번에 계산에 쓰는 것 약 4B(이름 A4B) [파일 size_label]",
        "quant": "Q4_K 4비트(15.6GB). Google QAT 판 바탕 검열 해제판 [카드]",
        "features": "Gemma 4 중형 MoE의 검열 해제판 [카드]",
        "good": "큰 모델이 필요한 번역·긴 문맥 검토(품질 우위는 실측 비교 예정)",
        "context": "이 판의 번역·교정 비교 실측은 아직 없음(미확인, 다음 단계에서 같은 원문으로 비교)",
        "langs": "다국어. 문맥 길이 262,144토큰 [파일]",
        "limits": "12GB 카드에 다 안 들어가 일부 CPU(문장당 약 1.4초, 2026-12-15). 켜는 데 2~3분",
        "hw": "그래픽+RAM 자동 분담. 그래픽 11.8GB 가득(화면이 쓰는 약 2.7GB 포함, 2026-12-20 실측), 켜기+첫 문장 254초", "think": True,
        "fit": {"en": "미확인(실측 예정)", "ja": "미확인(실측 예정)"},
        "src": "models/gemma-4-26b-a4b-abliterated/README.md, GGUF 머리말"},
    "qwen4-35b": {
        "kind": "llm", "arch": "MoE(전문가 혼합) · 41층 · 전문가 256개 중 8개 사용, 멀티모달 계열 [파일·카드]",
        "params": "전체 약 35B, 한 번에 계산에 쓰는 것 약 3B(이름 A3B) [카드]",
        "quant": "AD-IQ4_XS 약 4비트(35.4GB, 2개 파일). 카드 측정: 원본 대비 다음 낱말 일치 88.0% [카드]",
        "features": "Alibaba Qwen4 MoE의 검열 해제판(제작자 측정 거부 0/20). 생각 모드·생각 강도 지원 [카드]",
        "good": "생각 모드로 복잡한 문맥 분석·번역 검토. 일반 번역 품질은 Gemma 4보다 낫다고 확인되지 않음",
        "context": "생각 모드에서 문맥 추론 가능(카드). 번역 품질은 비교에서 어색한 표현·중국어 글자 섞임 사례(예: '趴', '개살균다') 있음(2026-12-16)",
        "langs": "다국어. 문맥 길이 1,048,576토큰 [파일]",
        "limits": "가장 느림(대사 100줄 383초, 2026-12-16). 생각 모드를 켜면 문장당 100~180초(2026-12-20 실측 2문장)라 몇 줄 검토용으로만",
        "hw": "그래픽+RAM 자동 분담. 그래픽 11.8GB 가득(화면이 쓰는 약 2.7GB 포함, 2026-12-20 실측), 켜기+첫 문장 410초. 파일 35.4GB라 RAM 32GB PC에서는 다른 큰 프로그램을 닫고 쓸 것", "think": True,
        "fit": {"en": "보통(느림, 검토용)", "ja": "보통(느림, 검토용)"},
        "src": "dist/.../qwen4-35b-a3b-uncensored/README.md, GGUF 머리말, 작업기록 모델비교 2026-12-16"},
    "qwen-asr": {
        "kind": "asr", "arch": "음성 인코더 + 언어 모델 해독기 [카드]", "params": "약 1.7B [카드]", "quant": "원본 정밀도(4.4GB)",
        "features": "30개 언어 + 중국어 방언 22개 인식, 언어 자동 감지 [카드]",
        "good": "기본 인식 모델. 정밀 정렬(Qwen3-ForcedAligner)과 함께 쓰면 자막 시각이 정확",
        "langs": "한·영·일·중 등 30개 언어 [카드]",
        "limits": "실측 문자 오류율(FLEURS 40문장): 한 2.8% · 일 6.5% · 중 9.7% · 영 4.1%(2026-12-14)",
        "hw": "그래픽 카드 권장(메모리는 D단계 인식 모델 비교 때 실측)", "fit": {"en": "좋음", "ja": "좋음"}, "src": "models/Qwen3-ASR-1.7B/README.md"},
    "qwen-aligner": {
        "kind": "align", "arch": "음성-글자 강제 정렬(Forced Alignment) [카드]", "params": "약 0.6B [카드]", "quant": "원본 정밀도(1.8GB)",
        "features": "인식한 글자·단어마다 시작·끝 시각을 붙임. 5분 이내 음성, 11개 언어 [카드]",
        "good": "자막 시각을 실제 발화에 맞춤(영어·일본어 모두 지원 언어)", "langs": "11개 언어(영·일·한·중 포함) [카드]",
        "limits": "음성 인식 모델이 아님(원문은 인식 모델이 만듦). 한 번에 5분 이내", "hw": "그래픽 카드 권장(메모리는 D단계 인식 모델 비교 때 실측)",
        "fit": {"en": "좋음", "ja": "좋음"}, "src": "models/Qwen3-ForcedAligner-0.6B/README.md"},
    "whisper-turbo": {
        "kind": "asr", "arch": "Whisper 인코더-해독기, 해독기를 4층으로 줄인 turbo 판(OpenAI 공개 자료, 이 PC에서 구조 확인 안 함)",
        "params": "약 0.8B(OpenAI 공개 자료)", "quant": "CTranslate2 변환판(faster-whisper, 1.6GB)",
        "features": "빠르고 가벼운 다국어 인식, 단어 시각 출력", "good": "그래픽 메모리가 적거나 빨리 훑어볼 때",
        "langs": "99개 언어(OpenAI 공개 자료)", "limits": "욕을 별표(*)로 적는 사례가 보고되어 별표가 나오면 ⚠ 표시",
        "hw": "그래픽 카드 권장, 가벼움(메모리는 D단계 인식 모델 비교 때 실측)", "fit": {"en": "보통~좋음", "ja": "보통"}, "src": "models/faster-whisper-large-v3-turbo/README.md(라이선스 MIT)"},
    "cohere-asr": {
        "kind": "asr", "arch": "Conformer 인코더 + 가벼운 Transformer 해독기 [카드]", "params": "약 2B [카드]", "quant": "원본 정밀도(4.1GB)",
        "features": "14개 언어, 단어 시각·언어 자동 감지 [카드]", "good": "일본어·영어 원문 정확도가 필요할 때",
        "langs": "한·일·중·영·불·독·스·이·포·네·폴·그·아·베트남어 [카드]",
        "limits": "실측 문자 오류율: 한 2.48% · 일 4.17% · 중 10.5% · 영 4.02%, 다만 Qwen보다 10배 이상 느리고 그래픽 메모리 최대 11.7GB(2026-12-16)",
        "hw": "그래픽 메모리 최대 약 11.7GB", "fit": {"en": "좋음(느림)", "ja": "매우 좋음(느림)"}, "src": "models/cohere-transcribe-2.0/README.md"},
    "diar": {
        "kind": "diar", "arch": "pyannote 화자 분리 파이프라인(구간 나누기 + 목소리 특징) [카드]", "params": "미확인(약 32MB 파일)",
        "quant": "원본", "features": "누가 말하는지 나눠 대화 자막 '- ' 줄을 만듦", "good": "남녀 대화 장면",
        "langs": "언어와 무관", "limits": "실측 정확도 89.7%(남녀 대화 261쌍, 2026-12-15). 화자가 불확실하면 비워 둠",
        "hw": "CPU·그래픽 모두 가능(가벼움)", "fit": {}, "src": "models/speaker-diarization-community-1/README.md(CC-BY-4.0)"},
}

THINK_HELP = ("<b>생각 모드(Thinking)</b>: 답하기 전에 속으로 추론한 뒤 답합니다. 복잡한 문맥 분석·번역 검토·오류 교정에 도움이 될 수 있지만 "
              "훨씬 느리고(추론 글자만큼 더 생성) 메모리를 조금 더 씁니다.<br><b>일반 모드(Non-thinking)</b>: 추론 없이 바로 답합니다. "
              "일반 번역·빠른 처리에 맞습니다(기본).")


def card(key: str, m: dict | None = None, extra: str = "") -> str:
    """말풍선 HTML. 모델 목록 칸과 모델 관리 창이 같은 내용을 쓴다. 정보가 없는 모델은 목록의 note 를 쓴다."""
    i = INFO.get(key)
    m = m or {}
    name = escape(m.get("name", key))
    if not i:
        return f"<b>{name}</b><br>{escape(m.get('note', ''))}{extra}"
    rows = [("종류", KIND_NAMES.get(i["kind"], "")), ("구조", i["arch"]), ("크기", i["params"]), ("양자화", i["quant"]),
            ("특징", i["features"]), ("잘 맞는 일", i["good"])]
    if i.get("context"):
        rows.append(("문맥·교정", i["context"]))
    rows += [("언어", i["langs"]), ("제약", i["limits"]), ("권장 환경", i["hw"])]
    if i.get("fit"):
        label = "영어→한국어 / 일본어→한국어" if i["kind"] in ("mt_special", "llm") else "영어 / 일본어 음성"
        rows.append((label, f"{i['fit'].get('en', '-')} / {i['fit'].get('ja', '-')}"))
    if i["kind"] in ("mt_special", "llm"):
        rows.append(("생각 모드", "지원(번역 모델 칸 옆 ‘생각 모드’로 켬)" if i.get("think") else "지원 안 함(또는 미확인)"))
    rows.append(("근거", i["src"]))
    body = "".join(f"<tr><td style='white-space:nowrap;color:#9AA3B5;padding-right:8px'>{escape(a)}</td><td>{escape(b)}</td></tr>"
                   for a, b in rows)
    return f"<b>{name}</b><table width='520' cellspacing='0' cellpadding='1'>{body}</table>{extra}"


def supports_think(key: str) -> bool:
    return bool(INFO.get(key, {}).get("think"))


# 원본 음성 언어별 추천(실측이 늘면 갱신). D단계(음성 인식 비교) 전에는 지금까지의 실측만으로 고른 잠정 추천이다.
RECOMMEND = {
    "en": {"asr": "qwen-asr", "align": "qwen-aligner", "mt": "gemma4-12b",
           "why": "영어: Qwen3-ASR(오류율 4.1%) + 정밀 정렬 + Gemma 4 12B. 원문 정확도가 더 필요하면 Cohere(4.02%, 느림), 번역 품질은 Gemma 4 26B"},
    "ja": {"asr": "qwen-asr", "align": "qwen-aligner", "mt": "gemma4-12b",
           "why": "일본어: Qwen3-ASR(6.5%) + 정밀 정렬 + Gemma 4 12B. 원문 정확도가 더 필요하면 Cohere(4.17%, 느림). Kotoba·ReazonSpeech 비교는 다음 단계"},
}
