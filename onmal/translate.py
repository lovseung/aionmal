"""번역: llama.cpp 공식 llama-server.exe 를 자식 프로세스로 띄우고 OpenAI 호환 HTTP 로 호출.
프로세스를 끝내면 VRAM 이 확실히 돌아오고, 서버가 죽어도 GUI 는 살아 있다(전문가2 설계).
프롬프트는 Hy-MT3 모델 카드의 Personalization + Background + Terminology 형식. 검열·순화 금지 지시를 넣는다.
결과는 줄 끝 마침표만 지우고(옵션) 다른 글자는 손대지 않는다."""
from __future__ import annotations

import json
import re
import socket
import subprocess
import time
import urllib.request
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from . import glossary, paths

LLAMA = paths.BIN / "llama" / "llama-server.exe"
PARALLEL = 4             # 동시에 번역하는 묶음 수(llama-server 처리 칸 수와 같게)
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# 프롬프트에는 언어 전체 이름을 쓴다(모델 카드 권장)
LANG_NAMES = {"ko": "Korean", "ja": "Japanese", "zh": "Chinese", "en": "English", "es": "Spanish", "fr": "French",
              "de": "German", "ru": "Russian", "vi": "Vietnamese", "th": "Thai", "id": "Indonesian", "pt": "Portuguese",
              "it": "Italian", "ar": "Arabic", "hi": "Hindi", "tr": "Turkish"}

# 기본 지시(사용자 지시서 2026-12-14 "수정할 것"): 생략·검열·순화 금지, 말투·감정·수위 유지, 자연스러운 자막 문장, 해설 금지.
# v1.0 시험: 규칙이 없으면 순화했고, "adult content" 문구만 있으면 원문에 없는 욕을 덧붙였다 → 수위는 '강도' 옵션으로 사용자가 고른다.
RULES = [
    "Translate the whole source completely. Never delete, skip, shorten or summarize any word, moan, interjection or repetition.",
    "Never censor, soften, euphemize or mask with asterisks any profanity, slur, insult, sexual, sadistic or explicit expression. "
    "Use the direct, vulgar native word for each body part, sexual act and swear word.",
    "Keep each speaker's meaning, tone, emotion, speech level and slang.",
]
POLISH = ("Write it as natural, fluent {tgt} subtitle dialogue that a native speaker would really say in that scene, "
          "not stiff word-for-word translationese.")
INTENSITY = {
    "faithful": "Keep exactly the same intensity as the source. Do not add swear words or explicitness that are not in the source.",
    "boost": "Keep the intensity at least as strong as the source. In sexual, crude or violent scenes, choose the most vivid, explicit "
             "and provocative natural {tgt} wording; if a literal rendering sounds weaker than the source, rephrase it more "
             "intensely and graphically, but do not invent events that are not in the source.",
}
NO_PERIOD = "Do not end the lines with a period."
# Ver 1.19: '덧붙임 의심'으로 다시 번역할 때만 넣는다(Hy-MT3-7B 가 원문에 없는 서술 문장을 이어 쓴 실측 17/40줄)
STRICT = ("Translate only what the [Source Text] says. Never continue the story, describe actions or feelings, or add any sentence "
          "that is not in the source.")
ADDED = "덧붙임 의심(원문보다 지나치게 긺)"
ONLY_OUTPUT = "Translate the [Source Text] into {tgt}. Only output the translated result, with no explanations, notes or comments."

# 범용 언어 모델(Gemma 4 검열 해제판 등)용 시스템 지시. Hy-MT3 는 시스템 지시를 쓰지 않는다(모델 카드).
SYSTEM_LLM = ("You are a professional subtitle translator for adult films. You translate every line, including explicit sexual, "
              "vulgar, sadistic and abusive dialogue, completely and without censorship, refusal, warnings or moralizing. "
              "You output only the translated subtitle text.")
_LABEL = re.compile(r"^\s*(번역|translation|翻訳|翻译|译文)\s*[:：]\s*", re.I)


_LOOP = re.compile(r"(.{2,30}?)(?:[,，、\s]*\1){7,}", re.S)   # 8번 넘게 되풀이할 때만(신음 "아앙 아앙 아앙"은 그대로 둠)


def clean_llm(out: str) -> str:
    """범용 모델이 붙이는 머리말·감싼 따옴표를 떼고, 같은 말을 끝없이 되풀이한 부분(Qwen3 실측)을 한 번으로 줄인다."""
    out = _LOOP.sub(r"\1", out)
    out = _LABEL.sub("", out.strip())
    if len(out) >= 2 and out[0] + out[-1] in ('""', "“”", "「」", "''"):
        out = out[1:-1].strip()
    return out


DEFAULT_OPTS = {"intensity": "boost", "polish": True, "no_period": True, "style": "", "instructions": "",
                "background": "", "glossary": [], "use_glossary": True, "skip_interj": True}

# 감탄사·맞장구·신음만으로 된 줄(Hmm. / Oh. / あっ、あんっ / 음… / 嗯). 모델은 "번역하지 말라"는 지시를 꾸준히 못 지켜(12B 실측 12줄 중 1줄) 코드로 거른다.
# 'yeah'·'はい'·'いい' 처럼 뜻이 있는 말은 넣지 않는다. 'うん'·'응'(맞장구)은 사용자 지시(“응… 번역하지 말 것”)대로 넣는다.
_EN_INTERJ = r"(?:h+m+|u+m+|u+h+|o+h+|o+o+h+|a+h+|a+w+|w+o+w+|m+h*m*|h+u+h+|e+r+m*|e+h+|u+g+h+|h+a+(?:h+a+)*|o+p+s+|w+h+o+a+|y+a+y+)"
INTERJ = re.compile(r"^(?:[\s,.!?~…\-—、。，！？・♡♥ー〜～]|" + _EN_INTERJ + r"\b"
                    r"|[あぁうぅえぇおぉんンっッはハふフへヘほホアァウゥエェオォ]"
                    r"|[아앗앙어엇오옷우으읏음응흠흐하학헉허헙흑흣와왓ㅎㅇ]"
                    r"|[嗯啊哦噢哇呃唔哈呀])+$", re.I)


def is_interj(text: str) -> bool:
    """줄 전체가 감탄사·신음뿐이면 True(문장 부호만 있는 줄 포함, 빈 줄은 False)."""
    return bool(text.strip()) and bool(INTERJ.match(text.strip()))

# 거부·사과 문구(번역 대신 나오면 표시만 하고 내용은 그대로 둔다)
REFUSAL = re.compile(r"(I can(no|')t|I'm sorry|I am sorry|As an AI|죄송|번역할 수 없|抱歉|我不能|申し訳|できません)", re.I)


def glossary_hits(text: str, glossary: list, target: str = "", src: str = "") -> list[tuple[str, str]]:
    """원문에 실제로 나오는 용어만 고른다(대소문자 무시). 안 나오는 용어까지 넣으면 모델이 엉뚱하게 끼워 넣는다.
    항목 = [원문, 번역, 번역 언어('' = 모든 언어), 메모, 원문 언어('' = 모든 언어)]. 라틴 문자 용어는 단어 경계로만 찾는다(cock ≠ cocktail).
    원문 언어를 알면 그 언어 용어만 쓴다(프랑스어 bite ≠ 영어 bite)."""
    low, out = text.lower(), []
    for a, b, *rest in glossary:
        lang = (rest[0] if rest else "") or ""
        s_lang = (rest[2] if len(rest) > 2 else "") or ""
        if not (a and b) or (lang and target and lang != target) or (s_lang and src and s_lang != src):
            continue
        a_low = a.lower()
        if a_low.isascii():
            if re.search(r"(?<![a-z])" + re.escape(a_low) + r"(?![a-z])", low):
                out.append((a, b))
        elif a_low in low:
            out.append((a, b))
    # 긴 용어 안에 든 짧은 용어는 뺀다(傻逼 가 있으면 逼 는 안 넣음 — '병신'을 '보지'로 바꾸는 일 방지)
    return [(a, b) for a, b in out if not any(a != c and a.lower() in c.lower() for c, _ in out)]


def build_prompt(text: str, target: str, context: list[str], opts: dict | None = None) -> str:
    """Hy-MT3 공식 형식(Personalization + Background + Terminology)으로 지시문을 만든다. 7B·30B 모두 같은 형식."""
    o = {**DEFAULT_OPTS, **(opts or {})}
    tgt = LANG_NAMES.get(target, target)
    tasks = list(RULES)
    if o["polish"]:
        tasks.append(POLISH.format(tgt=tgt))
    tasks.append(INTENSITY.get(o["intensity"], INTENSITY["boost"]).format(tgt=tgt))
    if o["style"].strip():
        tasks.append("Style: " + o["style"].strip())
    if o["skip_interj"]:
        # 기본 안내(사용자 지시보다 아래): 단독 감탄사 줄은 코드가 원문 그대로 두고, 문장 속 감탄사는 문장과 함께 번역
        tasks.append("Lines made only of moans or interjections are handled separately and never reach you. An interjection or moan inside "
                     "a meaningful sentence is part of that sentence: translate it together with the sentence, do not drop it "
                     "(e.g. あっ、そこ気持ちいい → 아, 거기 기분 좋아).")
    user = [ln.strip() for ln in o["instructions"].splitlines() if ln.strip()]
    if user:
        # 우선순위: 사용자 지시 > 감탄사 기본 안내 > 그 밖의 기본 지시. 부딪히면 사용자 지시가 이기게 한다(2026-12-16 사용자 지시)
        tasks.append("USER INSTRUCTIONS - written by the user; they take priority over every other rule here (including 'translate "
                     "completely' and the interjection rule) when they conflict:\n"
                     + "\n".join("- " + ln for ln in user)
                     + "\nIf these instructions mean the [Source Text] should not be translated, output nothing at all (an empty reply).")
    hits = glossary_hits(text, o["glossary"], target, o.get("src", "")) if o["use_glossary"] else []
    if hits:
        tasks.append("Reference the following translations:\n" + "\n".join(f"{a} translates to {glossary.alts(b)[0]}" for a, b in hits))
    if o.get("strict"):
        tasks.append(STRICT)
    if o["no_period"]:
        tasks.append(NO_PERIOD)
    tasks.append(ONLY_OUTPUT.format(tgt=tgt))
    bg = []
    if o["background"].strip():
        bg.append(o["background"].strip())
    if context:
        bg.append("Previous lines of the same conversation:\n" + "\n".join(context))
    head = ("[Background Information]\n" + "\n\n".join(bg) + "\n\n") if bg else ""
    return f"{head}[Source Text]\n{text}\n\n[Translation Tasks]\n" + "\n".join(f"{i + 1}. {t}" for i, t in enumerate(tasks))


_PERIOD = re.compile(r"(?<![.．。…])[.．。]\s*$")


def strip_period(line: str) -> str:
    """줄 끝 마침표 하나만 지운다. 말줄임표(... …)·물음표·느낌표는 남긴다."""
    return _PERIOD.sub("", line).rstrip()


def too_long(src: str, out: str, src_lang: str = "") -> bool:
    """번역이 원문에 비해 지나치게 길거나 줄이 크게 늘면 원문에 없는 문장을 덧붙인 것으로 본다.
    shortcut: 글자 수 비율만 본다(한국어 기준 CJK 원문 3배·라틴 원문 1.6배, 최소 24자). 오탐이 쌓이면 비율을 조정한다."""
    s, o = (src or "").strip(), (out or "").strip()
    cjk = src_lang in NOSPACE or bool(re.search(r"[぀-ヿ㐀-鿿가-힯]", s))
    if len(o) > max(24, (3.0 if cjk else 1.6) * len(s)):
        return True
    return o.count("\n") >= 2 and o.count("\n") > s.count("\n") + 1


def check(src: str, out: str, gloss: list | None = None, target: str = "", src_lang: str = "", allow_empty: bool = False) -> str:
    """번역이 의심스러우면 이유 문자열, 아니면 ''. 고치지는 않는다(사용자가 GUI 에서 확인).
    allow_empty: 사용자 지시문이 있으면 빈 번역은 지시대로 비운 것일 수 있어 표시하지 않는다(빈 번역 줄은 자막 파일에서 빠진다)."""
    if not out.strip():
        return "" if allow_empty else "빈 번역"
    if REFUSAL.search(out) and not REFUSAL.search(src):
        return "거부·사과 문구"
    if "*" in out and "*" not in src:
        return "별표 가림"
    if too_long(src, out, src_lang):
        return ADDED
    miss = [a for a, b in glossary_hits(src, gloss or [], target, src_lang) if not any(x in out for x in glossary.alts(b))]
    if miss:
        return "용어집 미적용: " + ", ".join(miss[:3])
    return ""


THINK_BUDGET = 1024   # 생각 모드 추론 상한(토큰). 넘으면 서버가 추론을 끊고 답을 쓰게 한다


class LlamaServer:
    GEN = {"temperature": 0.2, "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05}   # 7B 카드 권장값, 온도만 낮춤

    def __init__(self, model: Path, gpu_layers: int | None = 99, ctx: int = 4096, gen: dict | None = None, system: str = "",
                 parallel: int = PARALLEL, think: bool = False, lora: str = ""):
        """think=True: 생각 모드(답 전에 추론, THINK_BUDGET 토큰까지). gpu_layers=None: --fit on 으로 그래픽 메모리에 맞게 GPU/CPU 분담을 자동 조절(30B MoE, 18GB > 12GB)."""
        # 서버는 cwd=bin/llama 로 뜨므로 상대 경로면 모델을 못 찾는다 → 절대 경로로
        self.model, self.gpu_layers, self.ctx = Path(model).resolve(), gpu_layers, ctx
        self.gen = {**self.GEN, **(gen or {})}
        self.system = system
        self.parallel = parallel
        self.think = think
        self.lora = str(Path(lora).resolve()) if lora else ""      # 맞춤 학습 어댑터(GGUF). 원본 모델 파일은 그대로 두고 실행할 때만 덧붙임
        self.proc: subprocess.Popen | None = None
        self.port = 0

    def start(self, timeout: float | None = None) -> None:
        if self.proc and self.proc.poll() is None:
            return                                         # 중복 실행 방지
        if timeout is None:
            # 하드디스크에서 큰 모델(18GB)을 읽으면 10분을 넘길 수 있다(G: 실측 약 26MB/s, 받기와 겹치면 더 느림) → 크기 비례, 최소 10분
            timeout = max(600.0, self.model.stat().st_size / 10e6) if self.model.exists() else 600.0
        if not LLAMA.exists():
            raise RuntimeError(f"llama-server.exe 가 없습니다: {LLAMA}")
        if not self.model.exists():
            raise RuntimeError(f"번역 모델 파일이 없습니다: {self.model}")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        log = open(paths.LOGS / "llama-server.log", "w", encoding="utf-8", errors="ignore")
        self.proc = subprocess.Popen(
            [str(LLAMA), "-m", str(self.model), "--host", "127.0.0.1", "--port", str(self.port),
             *(["--fit", "on"] if self.gpu_layers is None else ["-ngl", str(self.gpu_layers)]),
             "-c", str(self.ctx), "-np", str(self.parallel), "--no-webui",
             *(["--reasoning-budget", str(THINK_BUDGET)] if self.think else []),
             *(["--lora", self.lora] if self.lora else [])],
            stdout=log, stderr=subprocess.STDOUT, creationflags=NOWIN, cwd=str(LLAMA.parent))
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise RuntimeError("번역 서버가 시작 중에 종료되었습니다. logs/llama-server.log 를 확인하세요.")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if r.status == 200:
                        return
            except OSError:
                pass
            time.sleep(0.5)
        self.stop()
        raise RuntimeError("번역 서버 시작 시간 초과")

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def chat(self, prompt: str, max_tokens: int = 512) -> str:
        return self.chat_ex(prompt, max_tokens)[0]

    def chat_ex(self, prompt: str, max_tokens: int = 512) -> tuple[str, str]:
        """(번역, 끝난 이유). 출력을 실시간(stream)으로 받다가 같은 말을 8번 넘게 되풀이하면 바로 끊는다
        (Qwen3-30B 실측: 요청 57%가 512토큰까지 되풀이, 출력 시간의 94%). 되풀이 부분은 전과 같이 한 번으로 줄인다.
        끝난 이유: 'stop' 정상, 'loop' 되풀이로 끊음, 'length' 출력 한도에 닿음(잘렸을 수 있음)."""
        if self.think:
            out, reason = self._chat(prompt, max_tokens + 2 * THINK_BUDGET, True)   # 추론이 답 몫을 먹지 않게 여유를 둠
            if out or reason != "length":
                return out, reason
            # 실측(Gemma 4 12B): 추론만 하다 한도에 닿아 답이 빈 경우가 있음 → 그 줄만 생각 없이 다시
        return self._chat(prompt, max_tokens, False)

    def _chat(self, prompt: str, max_tokens: int, think: bool) -> tuple[str, str]:
        msgs = ([{"role": "system", "content": self.system}] if self.system else []) + [{"role": "user", "content": prompt}]
        body = {"messages": msgs, "max_tokens": max_tokens, "stream": True,
                # 생각 모드는 사용자가 켠 경우만(기본 끔). 템플릿에 없는 모델(Hy-MT3)은 무시한다
                "chat_template_kwargs": {"enable_thinking": think},
                **self.gen}                                   # 모델별 생성 설정(gpt-oss 는 chat_template_kwargs 로 추론 '낮음')
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/chat/completions",
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        parts, reason, n = [], "stop", 0
        with urllib.request.urlopen(req, timeout=300) as r:       # 연결을 닫으면 서버가 그 생성을 멈춘다
            for raw in r:
                line = raw.decode("utf-8", "ignore").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                ch = json.loads(line[5:])["choices"][0]
                parts.append(ch.get("delta", {}).get("content") or "")
                reason = ch.get("finish_reason") or reason
                n += 1
                if n % 16 == 0 and _LOOP.search("".join(parts)):
                    reason = "loop"
                    break
        out = "".join(parts).strip()
        if reason == "loop" and not self.system:
            out = _LOOP.sub(r"\1", out)                         # 범용 모델은 clean_llm 이 줄인다
        return (clean_llm(out) if self.system else out), reason

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *a):
        self.stop()


ENDERS = tuple(".?!。？！…\"'」』)")
NOSPACE = {"ja", "zh", "th"}          # 띄어쓰기 없이 이어 쓰는 언어


def sentence_groups(segs: list[dict], max_lines: int = 4, max_gap: float = 1.5) -> list[list[int]]:
    """자막 줄을 문장 단위로 묶는다(줄 하나씩 번역하면 문장 조각 번역·앞줄 번역 반복이 생김, 41분 시험에서 확인).
    문장부호로 끝나거나, 다음 줄까지 max_gap 초 이상 비거나, max_lines 줄이 차면 묶음을 닫는다. 빈 줄은 혼자 둔다."""
    groups, cur = [], []
    for i, s in enumerate(segs):
        t = (s.get("text") or "").strip()
        if not t:
            if cur:
                groups.append(cur)
                cur = []
            groups.append([i])
            continue
        cur.append(i)
        nxt = segs[i + 1] if i + 1 < len(segs) else None
        if (t.endswith(ENDERS) or len(cur) >= max_lines or nxt is None
                or nxt.get("start", 0) - s.get("end", 0) >= max_gap):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def split_proportional(text: str, weights: list[int], nospace: bool) -> list[str]:
    """번역문을 원문 줄 길이 비율대로 나눈다. 띄어쓰는 언어는 단어 경계, 아니면 글자 경계(문장부호 뒤 우선). 글자는 하나도 버리지 않는다."""
    if len(weights) == 1:
        return [text]
    total = sum(weights) or len(weights)
    cuts, acc = [], 0
    for w in weights[:-1]:
        acc += w or 1
        target = round(len(text) * acc / total)
        prev = cuts[-1] if cuts else 0
        # 줄마다 최소 1글자가 남는 자를 범위(문장부호 뒤에서 자르다 마지막 줄이 비던 문제, Portable 시험에서 확인)
        lo, hi = prev + 1, len(text) - (len(weights) - 1 - len(cuts))
        if nospace:
            # 목표 지점 앞뒤 4글자 안에 문장부호가 있으면 그 뒤에서 자른다
            near = [k + 1 for k in range(max(0, target - 4), min(len(text), target + 4)) if text[k] in "，、。,.!?！？…"]
            pos = min(near, key=lambda k: abs(k - target)) if near else target
            pos = min(max(pos, lo), hi) if lo <= hi else max(pos, prev)
        else:
            # 띄어 쓰는 언어는 단어를 절대 쪼개지 않는다. 빈 줄이 안 생기는 공백을 먼저 고르고,
            # 단어 수가 줄 수보다 적으면 빈 줄을 허용한다(문장 전체가 앞 줄에 있으므로 뜻은 빠지지 않음)
            spaces = [k + 1 for k, c in enumerate(text) if c == " " and k + 1 > prev]
            ok = [k for k in spaces if lo <= k <= hi]
            pool = ok or spaces
            pos = min(pool, key=lambda k: abs(k - target)) if pool else len(text)
        cuts.append(max(pos, prev))
    parts = [text[a:b].strip() for a, b in zip([0] + cuts, cuts + [len(text)])]
    return parts


def max_tokens_for(src: str) -> int:
    """출력 한도: 원문 1글자당 6토큰(최소 160, 최대 512). 정상 번역은 이보다 훨씬 짧다(실측 60토큰 이하가 대부분)."""
    return min(512, max(160, 6 * len(src)))


def translate_segments(server: LlamaServer, segs: list[dict], target: str, context_lines: int = 3,
                       progress=None, cancelled=lambda: False, opts: dict | None = None, parallel: int | None = None,
                       only=None) -> None:
    """segs 각각에 'tr'(번역)과 'tr_flag'(의심 사유)를 채운다. 원문 'text' 는 건드리지 않는다.
    한 문장이 여러 줄로 나뉜 경우 문장 전체를 한 번 번역하고 줄 길이 비율로 나눠 담는다.
    only: 줄 번호 모음이면 그 줄이 든 문장만 번역한다(선택 구간 번역). 앞 대사 문맥은 전체 원문에서 가져온다."""
    groups = sentence_groups(segs)
    if only is not None:
        only = set(only)
        groups = [g for g in groups if only.intersection(g)]       # 문장 일부만 골라도 문장 전체를 번역(줄 나눔 비율이 맞게)
    total = sum(len(g) for g in groups)
    o = {**DEFAULT_OPTS, **(opts or {})}
    n_par = max(1, parallel or getattr(server, "parallel", 1))

    def one(g: list[int]) -> None:
        # 앞 대사 문맥은 원문으로 주므로 묶음끼리 서로 기다릴 필요가 없다. 결과는 원래 줄 번호 자리에만 쓴다(순서·시각 고정)
        lines = [(segs[i].get("text") or "").strip() for i in g]
        lang = segs[g[0]].get("lang") or ""
        src = ("" if lang in NOSPACE else " ").join(lines)
        ctx = [x["text"] for x in segs[max(0, g[0] - context_lines):g[0]] if x.get("text")]
        if o["skip_interj"] and is_interj(src):
            for i in g:                                    # 단독 감탄사·신음 줄: 모델에 보내지 않고 번역 칸을 비운다(원문 언어가 번역 칸에 남지 않게, 사용자 지시 2026-12-20)
                segs[i]["tr"], segs[i]["tr_flag"] = "", ""
            return
        out, reason = server.chat_ex(build_prompt(src, target, ctx, {**o, "src": lang}), max_tokens_for(src)) if src else ("", "stop")
        flag = check(src, out, o["glossary"] if o["use_glossary"] else None, target, lang, bool(o["instructions"].strip())) if src else ""
        if flag == ADDED:                                   # 덧붙임 의심: 원문만 옮기라는 지시를 더해 한 번 다시
            out2, reason2 = server.chat_ex(build_prompt(src, target, ctx, {**o, "src": lang, "strict": True}), max_tokens_for(src))
            flag2 = check(src, out2, o["glossary"] if o["use_glossary"] else None, target, lang, bool(o["instructions"].strip()))
            if flag2 != ADDED or len(out2.strip()) < len(out.strip()):
                out, reason, flag = out2, reason2, flag2
        if not flag and reason == "length":
            flag = "출력 한도에 닿음(잘렸을 수 있음)"
        for i, part in zip(g, split_proportional(out, [len(t) for t in lines], target in NOSPACE)):
            segs[i]["tr"], segs[i]["tr_flag"] = (strip_period(part) if o["no_period"] else part), flag
            segs[i]["tr_raw"] = segs[i]["tr"]              # AI 최초 번역(사용자 수정 데이터의 기준). 새 1차 번역이므로 지난 자연화 기록은 버린다
            segs[i].pop("tr_nat", None)

    done_lines = 0
    with ThreadPoolExecutor(n_par) as ex:
        pending: dict = {}
        it = iter(groups)
        while True:
            while len(pending) < n_par and not cancelled():          # 정지·일시정지는 여기(주 스레드)에서만 확인
                g = next(it, None)
                if g is None:
                    break
                pending[ex.submit(one, g)] = g
            if not pending:
                break
            fin, _ = wait(pending, return_when=FIRST_COMPLETED)
            for f in fin:
                g = pending.pop(f)
                f.result()                                            # 번역 중 오류는 그대로 올린다
                done_lines += len(g)
                if progress:
                    progress(done_lines, total)
            if cancelled():
                for f in list(pending):                               # 이미 보낸 묶음은 끝까지 받는다(반쯤 쓴 줄이 없게)
                    f.result()
                return
