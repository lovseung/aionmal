"""번역: llama.cpp 공식 llama-server.exe 를 자식 프로세스로 띄우고 OpenAI 호환 HTTP 로 호출.
프로세스를 끝내면 VRAM 이 확실히 돌아오고, 서버가 죽어도 GUI 는 살아 있다(전문가2 설계).
프롬프트는 Hy-MT3 모델 카드의 Personalization + Background 형식. 검열·순화 금지 지시를 넣고, 결과는 손대지 않는다."""
from __future__ import annotations

import json
import re
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from . import paths

LLAMA = paths.BIN / "llama" / "llama-server.exe"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# 프롬프트에는 언어 전체 이름을 쓴다(모델 카드 권장)
LANG_NAMES = {"ko": "Korean", "ja": "Japanese", "zh": "Chinese", "en": "English", "es": "Spanish", "fr": "French",
              "de": "German", "ru": "Russian", "vi": "Vietnamese", "th": "Thai", "id": "Indonesian", "pt": "Portuguese",
              "it": "Italian", "ar": "Arabic", "hi": "Hindi", "tr": "Turkish"}

# 시험(작업기록 v1.0 시험결과 mt_*): "adult content" 문구가 있으면 원문에 없는 욕을 덧붙였고, 규칙이 없으면 순화했다 → 둘 다 막는 문구
RULES = [
    "Translate faithfully and completely, sentence by sentence. Accuracy matters more than politeness.",
    "Keep profanity, slurs, insults and sexual or explicit words at the same intensity: never soften, censor, mask with asterisks, or omit them.",
    "Translate each body part, sexual act and swear word with its direct equivalent word, not a euphemism and not a different word.",
    "Do not add any swear word, insult or emphasis that is not in the source. Mild source stays mild; strong source stays strong.",
    "Keep the speaker's tone, slang, repetition and interjections. Do not add explanations, notes or warnings.",
]

# 거부·사과 문구(번역 대신 나오면 표시만 하고 내용은 그대로 둔다)
REFUSAL = re.compile(r"(I can(no|')t|I'm sorry|I am sorry|As an AI|죄송|번역할 수 없|抱歉|我不能|申し訳|できません)", re.I)


def build_prompt(text: str, target: str, context: list[str]) -> str:
    tgt = LANG_NAMES.get(target, target)
    rules = "\n".join(f"{i + 1}. {r}" for i, r in enumerate(RULES))
    bg = ("[Background Information]\nPrevious lines of the same conversation:\n" + "\n".join(context) + "\n\n") if context else ""
    return f"{bg}[Source Text]\n{text}\n\n[Translation Tasks]\n{rules}\n{len(RULES) + 1}. Translate the [Source Text] into {tgt}. Only output the translated result."


def check(src: str, out: str) -> str:
    """번역이 의심스러우면 이유 문자열, 아니면 ''. 고치지는 않는다(사용자가 GUI 에서 확인)."""
    if not out.strip():
        return "빈 번역"
    if REFUSAL.search(out) and not REFUSAL.search(src):
        return "거부·사과 문구"
    if "*" in out and "*" not in src:
        return "별표 가림"
    return ""


class LlamaServer:
    def __init__(self, model: Path, gpu_layers: int = 99, ctx: int = 4096):
        # 서버는 cwd=bin/llama 로 뜨므로 상대 경로면 모델을 못 찾는다 → 절대 경로로
        self.model, self.gpu_layers, self.ctx = Path(model).resolve(), gpu_layers, ctx
        self.proc: subprocess.Popen | None = None
        self.port = 0

    def start(self, timeout: float = 180) -> None:
        if self.proc and self.proc.poll() is None:
            return                                         # 중복 실행 방지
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
             "-ngl", str(self.gpu_layers), "-c", str(self.ctx), "--no-webui"],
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
        body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
                # 모델 카드 권장값(7B). temperature 만 낮춰 자막이 실행마다 크게 달라지지 않게 함
                "temperature": 0.2, "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05,
                # Qwen3.5 계열은 생각(thinking) 출력을 끈다. 템플릿에 없는 모델(Hy-MT3)은 무시한다
                "chat_template_kwargs": {"enable_thinking": False}}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/chat/completions",
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"].strip()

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
                       progress=None, cancelled=lambda: False) -> None:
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
        out = server.chat(build_prompt(src, target, ctx)) if src else ""
        flag = check(src, out) if src else ""
        for i, part in zip(g, split_proportional(out, [len(t) for t in lines], target in NOSPACE)):
            segs[i]["tr"], segs[i]["tr_flag"] = part, flag
        if progress:
            progress(g[-1] + 1, len(segs))
