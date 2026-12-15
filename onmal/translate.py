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
from pathlib import Path

from . import glossary, paths

LLAMA = paths.BIN / "llama" / "llama-server.exe"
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
                "background": "", "glossary": [], "use_glossary": True}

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
    tasks += [ln.strip() for ln in o["instructions"].splitlines() if ln.strip()]
    hits = glossary_hits(text, o["glossary"], target, o.get("src", "")) if o["use_glossary"] else []
    if hits:
        tasks.append("Reference the following translations:\n" + "\n".join(f"{a} translates to {glossary.alts(b)[0]}" for a, b in hits))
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


def check(src: str, out: str, gloss: list | None = None, target: str = "", src_lang: str = "") -> str:
    """번역이 의심스러우면 이유 문자열, 아니면 ''. 고치지는 않는다(사용자가 GUI 에서 확인)."""
    if not out.strip():
        return "빈 번역"
    if REFUSAL.search(out) and not REFUSAL.search(src):
        return "거부·사과 문구"
    if "*" in out and "*" not in src:
        return "별표 가림"
    miss = [a for a, b in glossary_hits(src, gloss or [], target, src_lang) if not any(x in out for x in glossary.alts(b))]
    if miss:
        return "용어집 미적용: " + ", ".join(miss[:3])
    return ""


class LlamaServer:
    GEN = {"temperature": 0.2, "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05}   # 7B 카드 권장값, 온도만 낮춤

    def __init__(self, model: Path, gpu_layers: int | None = 99, ctx: int = 4096, gen: dict | None = None, system: str = ""):
        """gpu_layers=None: --fit on 으로 그래픽 메모리에 맞게 GPU/CPU 분담을 자동 조절(30B MoE, 18GB > 12GB)."""
        # 서버는 cwd=bin/llama 로 뜨므로 상대 경로면 모델을 못 찾는다 → 절대 경로로
        self.model, self.gpu_layers, self.ctx = Path(model).resolve(), gpu_layers, ctx
        self.gen = {**self.GEN, **(gen or {})}
        self.system = system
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
             "-c", str(self.ctx), "--no-webui"],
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
        msgs = ([{"role": "system", "content": self.system}] if self.system else []) + [{"role": "user", "content": prompt}]
        body = {"messages": msgs, "max_tokens": max_tokens,
                # Qwen 계열은 생각(thinking) 출력을 끈다. 템플릿에 없는 모델(Hy-MT3)은 무시한다
                "chat_template_kwargs": {"enable_thinking": False},
                **self.gen}                                   # 모델별 생성 설정(gpt-oss 는 chat_template_kwargs 로 추론 '낮음')
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/chat/completions",
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            out = json.loads(r.read())["choices"][0]["message"]["content"].strip()
        return clean_llm(out) if self.system else out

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


def translate_segments(server: LlamaServer, segs: list[dict], target: str, context_lines: int = 3,
                       progress=None, cancelled=lambda: False, opts: dict | None = None) -> None:
    """segs 각각에 'tr'(번역)과 'tr_flag'(의심 사유)를 채운다. 원문 'text' 는 건드리지 않는다.
    한 문장이 여러 줄로 나뉜 경우 문장 전체를 한 번 번역하고 줄 길이 비율로 나눠 담는다."""
    groups = sentence_groups(segs)
    for g in groups:
        if cancelled():
            return
        lines = [(segs[i].get("text") or "").strip() for i in g]
        lang = segs[g[0]].get("lang") or ""
        src = ("" if lang in NOSPACE else " ").join(lines)
        ctx = [x["text"] for x in segs[max(0, g[0] - context_lines):g[0]] if x.get("text")]
        o = {**DEFAULT_OPTS, **(opts or {})}
        out = server.chat(build_prompt(src, target, ctx, {**o, "src": lang})) if src else ""
        flag = check(src, out, o["glossary"] if o["use_glossary"] else None, target, lang) if src else ""
        for i, part in zip(g, split_proportional(out, [len(t) for t in lines], target in NOSPACE)):
            segs[i]["tr"], segs[i]["tr_flag"] = (strip_period(part) if o["no_period"] else part), flag
        if progress:
            progress(g[-1] + 1, len(segs))
