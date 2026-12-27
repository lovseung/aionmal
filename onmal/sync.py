"""싱크 보정(2026-12-20 수정 요청서 10번): 원본 음성을 시각의 유일한 기준으로 삼아, 줄마다 원문을 그 줄 근처 음성에 강제 정렬
(Forced Alignment)해 시작·끝을 다시 구한다. 모든 줄을 같은 만큼 미는 방식은 쓰지 않는다. 글자(원문·번역)는 절대 바꾸지 않는다.

정렬기 3종을 같은 모양으로 부른다: align(조각 음성, 원문, 언어) → [(단위 글자, 시작, 끝)] (조각 기준 초) 또는 None.
- qwen: Qwen3-ForcedAligner-0.6B (11개 언어)
- w2v: wav2vec2 CTC(WhisperX 와 같은 모델: 영어 base-960h, 일본어 xlsr-53-japanese)
- mfa: Montreal Forced Aligner 3.4(Kaldi). tools/mfa(Portable 에 포함, 한글 경로면 영문 연결 폴더를 자동으로 만들어 실행) — 없으면 목록에 안 나옴
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from . import paths
from .asr import QWEN_LANG, SR, _free, _kept
from .version import DIST_ID

MFA_REAL = paths.ROOT / "tools" / "mfa"        # 프로그램 폴더 안(Portable 에 함께 들어감). ONMAL_MFA_ROOT 로 바꿀 수 있음
MFA_MODEL = {"en": "english_mfa", "ja": "japanese_mfa"}


def _mfa_dir() -> Path:
    return Path(os.environ["ONMAL_MFA_ROOT"]) if os.environ.get("ONMAL_MFA_ROOT") else MFA_REAL


def mfa_ready() -> bool:
    d = _mfa_dir()
    return (d / "envs" / "mfa" / "python.exe").exists() and (d / "mfa_data" / "pretrained_models").exists()


def _ascii_home() -> Path:
    """한글이 없는 실제 폴더(연결 폴더 아님). Kaldi 는 한글 경로를, MFA 는 연결 폴더를 거친 작업 경로를 못 쓴다(2026-12-20 실측)."""
    for c in (os.environ.get("ProgramData", ""), paths.ROOT.anchor):
        if c and c.isascii():
            d = Path(c) / DIST_ID
            try:
                d.mkdir(parents=True, exist_ok=True)
                return d
            except OSError:
                continue
    raise RuntimeError("MFA 에 쓸 영문 폴더를 만들 수 없습니다(C:\\ProgramData 쓰기 권한을 확인하세요).")


def mfa_root() -> Path:
    """MFA 를 실행할 영문 경로. 프로그램 폴더 경로가 영문이면 그대로, 한글이면 영문 연결 폴더(junction)를 자동으로 만든다.
    다른 PC·다른 폴더로 옮겨도 설정 없이 동작한다(이름에 실제 경로의 해시를 붙여 여러 사본이 섞이지 않음, 연결 폴더는 공간을 차지하지 않음)."""
    real = _mfa_dir().resolve()
    if str(real).isascii():
        return real
    import _winapi
    home = _ascii_home()
    before = home.with_name("StacyOnmalAI")          # 1.3.2 까지의 폴더 이름
    for old in [*home.glob("mfa_*"), *before.glob("mfa_*")]:      # 폴더를 옮겨 대상이 사라졌거나 옛 이름 폴더에 있는 연결 폴더 정리(링크만 지움)
        if os.path.isjunction(old) and (not old.exists() or (old.parent == before and Path(os.path.realpath(old)) == real)):
            try:
                os.rmdir(old)
            except OSError:
                pass
    try:
        before.rmdir()                  # 비었을 때만 지워짐
    except OSError:
        pass
    link = home / ("mfa_" + hashlib.sha1(str(real).lower().encode("utf-8")).hexdigest()[:10])
    if os.path.lexists(link):
        try:
            if Path(os.path.realpath(link)) == real:
                return link
        except OSError:
            pass
        os.rmdir(link)                  # 다른 곳(옮기기 전 위치)을 가리키는 연결 폴더만 지움 — 대상 폴더 안 파일은 그대로
    _winapi.CreateJunction(str(real), str(link))
    return link


def _fix_mfa_config(root: Path) -> None:
    """MFA 설정의 작업 폴더(temporary_directory)를 지금 위치로(설치한 PC 의 절대 경로가 들어 있음)."""
    f = root / "mfa_data" / "global_config.yaml"
    if f.exists():
        t = f.read_text(encoding="utf-8")
        new = re.sub(r"(?m)^temporary_directory:.*$", lambda m: f"temporary_directory: {root / 'mfa_data'}", t)
        if new != t:
            f.write_text(new, encoding="utf-8")


def speech_spans(wav: np.ndarray) -> list[tuple[float, float]]:
    """여유 없이(pad 0) 잡은 말소리 구간(초). 신뢰도 계산·검증에 쓴다."""
    import torch
    from silero_vad import get_speech_timestamps, load_silero_vad
    ts = get_speech_timestamps(torch.from_numpy(wav), load_silero_vad(onnx=True), sampling_rate=SR, return_seconds=True,
                               speech_pad_ms=0, min_silence_duration_ms=150)
    return [(float(t["start"]), float(t["end"])) for t in ts]


class QwenAligner:
    key, name, langs = "qwen", "Qwen3-ForcedAligner", set(QWEN_LANG)

    def __init__(self, device: str = "auto"):
        import torch
        from .compat import fix_nagisa
        fix_nagisa()                                   # 한글 경로에서 nagisa import 실패 보정(qwen_asr 보다 먼저)
        from qwen_asr import Qwen3ForcedAligner
        dev = "cpu" if device == "cpu" or not torch.cuda.is_available() else "cuda:0"
        self.al = Qwen3ForcedAligner.from_pretrained(str(paths.model_dir("Qwen3-ForcedAligner-0.6B")),
                                                     dtype=torch.bfloat16 if dev != "cpu" else torch.float32,
                                                     device_map=dev, attn_implementation="sdpa")

    def align(self, piece: np.ndarray, text: str, lang: str):
        r = self.al.align(audio=(piece, SR), text=text, language=QWEN_LANG[lang])[0]
        return [(it.text, float(it.start_time), float(it.end_time)) for it in r] or None

    def close(self):
        del self.al
        _free()


class W2VAligner:
    key, name, langs = "w2v", "wav2vec2 (WhisperX 방식)", {"en", "ja"}
    MODEL = {"en": "w2v-en", "ja": "w2v-ja"}

    def __init__(self, device: str = "auto"):
        import torch
        self.dev = "cpu" if device == "cpu" or not torch.cuda.is_available() else "cuda:0"
        self.loaded: dict = {}

    def _model(self, lang):
        if lang not in self.loaded:
            from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
            from . import models
            d = paths.model_dir(models.CATALOG[self.MODEL[lang]]["dir"])
            proc = Wav2Vec2Processor.from_pretrained(str(d))
            self.loaded[lang] = (proc, Wav2Vec2ForCTC.from_pretrained(str(d)).to(self.dev).eval(),
                                 {k.lower(): v for k, v in proc.tokenizer.get_vocab().items()})
        return self.loaded[lang]

    def align(self, piece: np.ndarray, text: str, lang: str):
        import torch
        import torchaudio.functional as F
        proc, model, vocab = self._model(lang)
        idx = [(i, vocab[ch.lower()]) for i, ch in enumerate(text) if _kept(ch) and ch.lower() in vocab]
        if not idx or len(piece) < SR * 0.1:
            return None
        with torch.inference_mode():
            x = proc(piece, sampling_rate=SR, return_tensors="pt").input_values.to(self.dev)
            em = torch.log_softmax(model(x).logits[0].float(), -1).cpu()
        try:
            ali, sc = F.forced_align(em[None], torch.tensor([[t for _i, t in idx]], dtype=torch.int32), blank=proc.tokenizer.pad_token_id)
        except RuntimeError:
            return None                                        # 글자 수가 프레임보다 많음 등
        spans = F.merge_tokens(ali[0], sc[0].exp())
        if len(spans) != len(idx):
            return None
        fr = len(piece) / SR / em.shape[0]
        return [(text[i], sp.start * fr, sp.end * fr) for (i, _t), sp in zip(idx, spans)]

    def close(self):
        self.loaded.clear()
        _free()


class MFAAligner:
    """MFA 는 실행마다 준비 시간이 30초 넘게 걸려 줄마다 부르지 않고 align_many 로 한 번에 돌린다."""
    key, name, langs = "mfa", "Montreal Forced Aligner", set(MFA_MODEL)

    def __init__(self, device: str = "auto"):
        if not mfa_ready():
            raise RuntimeError(f"MFA 가 설치되어 있지 않습니다({_mfa_dir()}).")

    def align_many(self, jobs: list[tuple[np.ndarray, str]], lang: str, cancelled=lambda: False):
        import soundfile as sf
        # 시스템 임시 폴더(실제 영문 경로). MFA 는 연결 폴더(junction)를 거친 경로를 '없음'으로 판단함(2026-12-20 실측)
        MFA_ROOT = mfa_root()
        _fix_mfa_config(MFA_ROOT)
        # 사용자 이름이 한글이면 임시 폴더도 한글 → 영문 실제 폴더를 대신 씀
        base = tempfile.gettempdir() if tempfile.gettempdir().isascii() else str(_ascii_home() / "tmp")
        Path(base).mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="onmal_mfa_", dir=base))
        try:
            corpus, out = tmp / "c" / "spk", tmp / "o"
            corpus.mkdir(parents=True)
            for n, (piece, text) in enumerate(jobs):
                sf.write(str(corpus / f"u{n:05d}.wav"), piece, SR)
                (corpus / f"u{n:05d}.lab").write_text(text, encoding="utf-8")
            env = {**os.environ, "MFA_ROOT_DIR": str(MFA_ROOT / "mfa_data"),
                   "PATH": os.pathsep.join(str(MFA_ROOT / "envs" / "mfa" / p) for p in ("", "Library/bin", "Scripts")) + os.pathsep + os.environ.get("PATH", "")}
            m = MFA_MODEL[lang]
            (tmp / "cfg.yaml").write_text("beam: 100\nretry_beam: 400\n", encoding="utf-8")   # 짧은 조각 정렬 실패 줄이기(명령 옵션이 아님)
            r = subprocess.run([str(MFA_ROOT / "envs" / "mfa" / "python.exe"), "-m", "montreal_forced_aligner", "align", "--clean",
                                "--single_speaker", "--config_path", str(tmp / "cfg.yaml"), str(tmp / "c"), m, m, str(out)],
                               env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode:
                raise RuntimeError("MFA 정렬 실패: " + " / ".join((r.stdout + r.stderr).strip().splitlines()[-6:]))
            res = []
            for n in range(len(jobs)):
                g = out / "spk" / f"u{n:05d}.TextGrid"
                res.append(_textgrid_words(g.read_text(encoding="utf-8")) if g.exists() else None)
            return res
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def close(self):
        pass


def _textgrid_words(tg: str):
    """MFA TextGrid 의 첫 층(words)에서 빈칸이 아닌 구간 [(낱말, 시작, 끝)]."""
    tier = tg.split("item [2]")[0]
    out = [(t, float(a), float(b)) for a, b, t in re.findall(r'xmin = ([\d.]+)\s*xmax = ([\d.]+)\s*text = "([^"]*)"', tier)
           if t.strip() and t not in ("<eps>", "spn", "sil")]
    return out or None


ALIGNERS = {"qwen": QwenAligner, "w2v": W2VAligner, "mfa": MFAAligner}


def run_align(al, jobs: list[tuple[np.ndarray, str]], lang: str, progress=None, cancelled=lambda: False):
    """jobs 마다 정렬 결과(조각 기준 시각) 또는 None."""
    if hasattr(al, "align_many"):
        return al.align_many(jobs, lang, cancelled)
    out = []
    for n, (piece, text) in enumerate(jobs):
        if cancelled():
            out += [None] * (len(jobs) - n)
            break
        try:
            out.append(al.align(piece, text, lang))
        except Exception:  # noqa: BLE001 — 한 줄 실패는 그 줄만 '정렬 못 함'으로
            out.append(None)
        if progress:
            progress("sync", n + 1, len(jobs))
    return out


# ---------- 줄마다 제안 만들기 ----------
CTX = 1.5          # 줄 앞뒤로 찾는 범위(초)
TAIL = 0.15        # 정렬된 마지막 글자 끝 뒤 여유(정렬 끝이 실제 말 끝보다 일정하게 이름: 비교 시험 2026-12-20)
MOVE_MIN = 0.2     # 이보다 적게 다르면 '이미 맞음' — 바꾸지 않음(정렬 자체 오차가 0.1~0.2초)
LOW_CONF = 0.6     # 이보다 낮으면 ⚠(자동 체크 안 함)
DEFAULT = {"en": "w2v", "ja": "w2v"}     # 비교 시험에서 영어·일본어 모두 가장 정확(작업기록 sync_bench/비교표.md)


def aligner_for(lang: str, want: str = "") -> str:
    """원하는 정렬기(없으면 언어별 기본). 쓸 수 없으면 Qwen3, 그것도 안 되면 ''."""
    from . import models
    ok = {"w2v": lang in W2VAligner.langs and models.installed(W2VAligner.MODEL.get(lang, "")),
          "qwen": lang in QwenAligner.langs and models.installed("qwen-aligner"),
          "mfa": lang in MFAAligner.langs and mfa_ready()}
    for k in (want, DEFAULT.get(lang, ""), "qwen", "w2v"):
        if k and ok.get(k):
            return k
    return ""


def _cover(a: float, b: float, spans: list[tuple[float, float]]) -> float:
    if b <= a:
        return 0.0
    return sum(max(0.0, min(b, e) - max(a, s)) for s, e in spans) / (b - a)


def propose(segs: list[dict], rows: list[int], wav: np.ndarray, lang: str, al, spans=None, progress=None,
            cancelled=lambda: False) -> list[dict]:
    """rows 줄마다 {row, old, new, conf, change, words, note}. 글자는 보지만 바꾸지 않는다.
    찾는 범위: 줄 앞뒤 CTX 초. 앞은 바로 앞 줄의 (제안 또는 현재) 끝을 넘지 않는다 — 앞에서부터 차례로 정하므로
    전체가 같은 만큼 밀린 경우에도 앞 줄이 먼저 제자리를 찾고 다음 줄 범위가 따라 움직인다."""
    dur = len(wav) / SR
    spans = speech_spans(wav) if spans is None else spans
    rows = sorted(rows)
    jobs, los = [], []
    for r in rows:
        s = segs[r]
        lo = max(0.0, s["start"] - CTX, segs[r - 1]["end"] if r > 0 and r - 1 not in rows else 0.0)
        hi = min(dur, s["end"] + CTX)
        los.append((lo, hi))
        jobs.append((wav[int(lo * SR):int(hi * SR)], (s.get("text") or "").strip()))
    # 빈 원문은 정렬하지 않는다
    todo = [i for i, (_p, t) in enumerate(jobs) if t]
    res = [None] * len(jobs)
    got = run_align(al, [jobs[i] for i in todo], lang, progress, cancelled)
    for i, g in zip(todo, got):
        res[i] = g
    out, prev_new_end = [], None
    for i, r in enumerate(rows):
        s, (lo, hi) = segs[r], los[i]
        p = {"row": r, "old": (s["start"], s["end"]), "new": None, "conf": 0.0, "change": False, "words": [], "note": ""}
        if not jobs[i][1]:
            p["note"] = "원문이 비어 있음"
        elif not res[i]:
            p["note"] = "정렬 못 함(원문과 음성이 맞지 않거나 너무 짧음)"
        else:
            items = [(w, lo + a, lo + b) for w, a, b in res[i]]
            if prev_new_end is not None and items[0][1] < prev_new_end:      # 앞 줄 제안과 겹치는 시작은 정렬 오류로 봄
                p["note"] = "앞 줄과 겹치게 정렬됨"
            ns, ne = items[0][1], min(hi, items[-1][2] + TAIL)
            old_d, new_d = s["end"] - s["start"], ne - ns
            conf = _cover(items[0][1], items[-1][2], spans)
            if old_d > 0 and not 0.4 <= new_d / old_d <= 2.5:                 # 길이가 크게 달라지면 의심
                conf *= 0.5
                p["note"] = p["note"] or f"길이가 크게 달라짐({old_d:.1f}초 → {new_d:.1f}초)"
            if p["note"] == "앞 줄과 겹치게 정렬됨":
                conf *= 0.5
            p.update(new=(round(ns, 3), round(max(ne, ns + 0.3), 3)), conf=round(conf, 2),
                     words=[(w, round(a, 3), round(b, 3)) for w, a, b in items])
            p["change"] = abs(ns - s["start"]) > MOVE_MIN or abs(p["new"][1] - s["end"]) > MOVE_MIN
            if p["change"] or p["conf"] >= LOW_CONF:
                prev_new_end = p["new"][1] if p["change"] else s["end"]
        out.append(p)
    return out


# ---------- 긴 번역 나누기 제안(사용자 결정 2026-12-20: 자동 분할 제안, 확인 후 적용) ----------
def needs_split(s: dict) -> bool:
    """번역이 표시 시간 안에 읽기 어려운 줄: 초당 글자 수가 한국어 자막 기준(14자)을 넘거나 두 줄(32자)을 넘음."""
    from .edit import RULES, width
    w, d = width((s.get("tr") or "").replace("\n", "")), s["end"] - s["start"]
    return bool(w) and (d <= 0 or w / d > RULES["cps"] or w > RULES["cpl_cjk"] * RULES["lines"])


def word_positions(text: str, words: list) -> list[int]:
    """words(단위, 시작, 끝) 각각이 원문 몇 번째 글자에서 시작하는지(split_lines 와 같은 글자 대응)."""
    import unicodedata
    pos = [i for i, ch in enumerate(text) if _kept(ch)]
    out, k = [], 0
    for w in words:
        n = len(re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", w[0])))
        if k >= len(pos):
            break
        out.append(pos[k])
        k += max(n, 1)
    return out


def split_point(s: dict, words: list) -> dict | None:
    """원문을 실제 말이 쉬는 곳(단어 사이 간격이 가장 큰 곳, 문장부호 뒤 우대)에서 둘로. 시각은 그 쉼의 가운데.
    글자 비율로 시각을 나누지 않는다. 마땅한 곳(가운데 25~75% 안의 낱말 경계)이 없으면 None."""
    text = s.get("text") or ""
    if len(words) < 2 or not text:
        return None
    ps = word_positions(text, words)
    best = None
    for i in range(1, len(ps)):
        p = ps[i]
        f = p / len(text)
        if not 0.25 <= f <= 0.75:
            continue
        before = text[:p].rstrip()
        if before[-1:] in "（(「『【[\"'" or text[p:p + 1] in "）)」』】]、。，,.!?！？…":
            continue                                         # 괄호 안·문장부호 앞에서는 자르지 않음
        if text[p - 1:p].strip() and not re.search(r"[、。，,.!?！？…]$", before) and " " in text:
            continue                                         # 띄어 쓰는 언어: 낱말 가운데는 자르지 않음
        gap = words[i][1] - words[i - 1][2]
        score = gap + (0.3 if re.search(r"[、。，,.!?！？…]$", before) else 0.0)
        if best is None or score > best["score"]:
            best = {"text_pos": p, "t": round((words[i - 1][2] + words[i][1]) / 2, 3), "frac": f, "gap": round(gap, 3),
                    "score": score}
    return best


def split_tr_fallback(tr: str, frac: float) -> tuple[str, str]:
    """번역을 원문 나눈 비율과 가장 가까운 띄어쓰기에서 둘로(글자는 바꾸지 않음)."""
    sp = [m.start() for m in re.finditer(r"\s", tr)]
    p = min(sp, key=lambda x: abs(x - frac * len(tr))) if sp else max(1, min(len(tr) - 1, round(frac * len(tr))))
    return tr[:p].strip(), tr[p:].strip()


def split_tr_llm(srv, src_a: str, src_b: str, tr: str) -> tuple[str, str] | None:
    """AI 에게 번역 안에 '||' 하나만 넣게 해 원문 두 부분에 맞는 곳에서 나눈다. '||' 를 뺀 글이 원래 번역과 한 글자라도 다르면 버림."""
    prompt = ("Insert exactly one marker || into the Korean subtitle so that the part before || matches Source part 1 and the part after "
              "matches Source part 2. Do not change, add, or remove any other character. Output only the subtitle with the marker.\n"
              f"Source part 1: {src_a}\nSource part 2: {src_b}\nKorean subtitle: {tr}")
    try:
        out = srv.chat(prompt, max_tokens=256).strip()
    except Exception:  # noqa: BLE001
        return None
    if out.count("||") != 1 or re.sub(r"\s", "", out.replace("||", "")) != re.sub(r"\s", "", tr):
        return None
    a, b = (x.strip() for x in out.split("||"))
    return (a, b) if a and b else None


def split_proposals(segs: list[dict], props: list[dict]) -> list[dict]:
    """시각 제안(props)의 단어 시각으로 긴 번역 줄의 나누기 제안. 번역 나누기는 나중에(AI 또는 띄어쓰기) 채운다."""
    out = []
    for p in props:
        s = segs[p["row"]]
        times = p["new"] if p["change"] and p["new"] else (s["start"], s["end"])
        view = {**s, "start": times[0], "end": times[1]}
        if not p["words"] or not needs_split(view):
            continue
        sp = split_point(view, p["words"])
        if sp and times[0] + 0.5 < sp["t"] < times[1] - 0.5:
            out.append({"row": p["row"], **sp, "src": (s["text"][:sp["text_pos"]].strip(), s["text"][sp["text_pos"]:].strip()),
                        "tr_parts": None})
    return out
