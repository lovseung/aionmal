"""음성 인식. 엔진 두 개를 같은 모양으로 쓴다: transcribe(wav_path, lang|None, progress, cancelled) -> (segments, detected_lang)
segment = {'start','end','text','lang','uncertain'}. 인식된 글자는 절대 고치지 않는다(검열·순화 금지).
- QwenEngine: Silero VAD 로 말소리 구간을 나눠 Qwen3-ASR 로 인식 → (선택) Qwen3-ForcedAligner 로 글자/단어 시각 → 자막 줄로 나눔
  GPU 에는 한 번에 모델 하나만 올린다(ASR → 해제 → 정렬기). OOM 이면 배치를 줄이고, 그래도 안 되면 CPU.
- CohereEngine: Cohere Transcribe 2.0(14개 언어, 들은 그대로 적는 기본 모드, 단어 시각 포함). transformers 5.27 별도 폴더 사용.
- WhisperEngine: faster-whisper(turbo·large-v3). Whisper 는 욕을 별표로 적는 사례가 보고되어 별표가 나오면 uncertain 으로 표시만 한다.
- WhisperXEngine: large-v3 + wav2vec2 글자 시각 정렬(WhisperX 방식). KotobaEngine·ReazonEngine: 일본어 전용(문장부호 자동).
"""
from __future__ import annotations

import gc
import re
import unicodedata

import numpy as np

from . import paths

SR = 16000
# Qwen3-ASR 언어 이름 ↔ 코드 (GUI·번역에는 코드를 쓴다)
QWEN_LANG = {"ko": "Korean", "ja": "Japanese", "zh": "Chinese", "en": "English", "yue": "Cantonese", "es": "Spanish",
             "fr": "French", "de": "German", "ru": "Russian", "pt": "Portuguese", "it": "Italian", "vi": "Vietnamese",
             "th": "Thai", "id": "Indonesian", "ar": "Arabic", "hi": "Hindi", "tr": "Turkish"}
CODE_OF = {v.lower(): k for k, v in QWEN_LANG.items()}
ALIGN_LANGS = {"ko", "ja", "zh", "en", "yue", "fr", "de", "it", "ja", "pt", "ru", "es"}   # 정렬기 지원(모델 카드)
ENDERS = set(".!?。！？…\n")
CJK_LANGS = {"ja", "zh", "yue"}


def _free():
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except ImportError:
        pass


def _is_oom(e: BaseException) -> bool:
    return "out of memory" in str(e).lower() or type(e).__name__ == "OutOfMemoryError"


def load_wav(path: str) -> np.ndarray:
    import soundfile as sf
    wav, sr = sf.read(path, dtype="float32", always_2d=False)
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    if sr != SR:
        raise ValueError(f"16kHz wav 가 필요합니다(받은 값 {sr}Hz). media.extract_wav 로 변환하세요.")
    return wav


def vad_chunks(wav: np.ndarray, max_sec: float = 30.0, pad: float = 0.2) -> list[tuple[float, float]]:
    """말소리 구간을 찾아 max_sec 이하 덩어리로 묶는다(긴 침묵에서 끊음)."""
    import torch
    from silero_vad import get_speech_timestamps, load_silero_vad
    model = load_silero_vad(onnx=True)
    ts = get_speech_timestamps(torch.from_numpy(wav), model, sampling_rate=SR, return_seconds=True,
                               min_silence_duration_ms=300, speech_pad_ms=int(pad * 1000))
    chunks: list[list[float]] = []
    for t in ts:
        s, e = float(t["start"]), float(t["end"])
        if chunks and e - chunks[-1][0] <= max_sec and s - chunks[-1][1] < 1.5:
            chunks[-1][1] = e
        else:
            # 한 구간 자체가 max_sec 보다 길면 잘라서 넣는다
            while e - s > max_sec:
                chunks.append([s, s + max_sec])
                s += max_sec
            chunks.append([s, e])
    return [(s, e) for s, e in chunks]


def _kept(ch: str) -> bool:
    return unicodedata.category(ch)[0] in "LN"


def split_lines(text: str, items: list[tuple[str, float, float]] | None, start: float, end: float, lang: str,
                max_chars: int | None = None, pause: float = 0.8) -> list[dict]:
    """원문 text 를 자막 줄로 나눈다. items = 정렬기 결과 [(단위글자, 시작, 끝)]. 없으면 글자 수 비례로 시각을 나눈다.
    글자는 원문 그대로 자르기만 하고 바꾸지 않는다."""
    max_chars = max_chars or (22 if lang in CJK_LANGS else 42)
    pos = [i for i, ch in enumerate(text) if _kept(ch)]          # 정렬 대상 글자 위치
    times: dict[int, tuple[float, float]] = {}
    words: list[tuple[int, str, float, float]] = []              # (원문 안 첫 글자 위치, 단위, 시작, 끝) — 줄마다 'words' 로 보존
    if items:
        units = [(re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", u)), u, a, b) for u, a, b in items]
        k = 0
        for u, raw, a, b in units:
            n = len(u)
            span = pos[k:k + n]
            if not span:
                break
            for j, p in enumerate(span):                         # 한 단위 안 글자들에 시간을 나눠 준다
                times[p] = (a + (b - a) * j / n, a + (b - a) * (j + 1) / n)
            words.append((span[0], raw.strip(), a, b))
            k += n
    if not times and pos:                                        # 정렬 없음/실패 → 비례
        dur = (end - start) / len(pos)
        times = {p: (start + i * dur, start + (i + 1) * dur) for i, p in enumerate(pos)}

    lines, a = [], 0
    last_t = None
    for i, ch in enumerate(text):
        brk = False
        if i in times:
            if last_t is not None and times[i][0] - last_t > pause and text[a:i].strip():
                lines.append((a, i))
                a = i
            last_t = times[i][1]
        if ch in ENDERS or (ch in ",，、" and len(text[a:i + 1].strip()) >= max_chars * 0.6):
            brk = True
        elif len(text[a:i + 1].strip()) >= max_chars and ch == " ":
            brk = True
        elif len(text[a:i + 1].strip()) >= max_chars * 1.4:      # 공백 없는 언어: 강제로 끊음
            brk = True
        if brk:
            lines.append((a, i + 1))
            a = i + 1
    if text[a:].strip():
        lines.append((a, len(text)))

    out = []
    for a, b in lines:
        seg_text = text[a:b].strip()
        ks = [p for p in range(a, b) if p in times]
        if not seg_text:
            continue
        s = times[ks[0]][0] if ks else start
        e = times[ks[-1]][1] if ks else end
        x = {"start": round(float(s), 3), "end": round(float(max(e, s + 0.3)), 3), "text": seg_text, "lang": lang,   # numpy 값 섞임 방지
             "uncertain": False}
        w = [[u, round(float(wa), 3), round(float(wb), 3)] for p0, u, wa, wb in words if a <= p0 < b and u]
        if w:
            x["words"] = w                                       # 원본 음성 기준 단어 시각(싱크 보정·나누기에 씀)
        out.append(x)
    return out


def snap_to_speech(segs: list[dict], wav: np.ndarray, look: float = 0.5, hop: float = 0.01) -> int:
    """자막 시작을 음성 파형에서 소리가 실제로 시작되는 곳에 맞춘다(사용자 요청 2026-12-14: 싱크 어긋남).
    10ms 단위 음량(dB)으로, 원래 시작 ±look 초 안에서 주변 잡음보다 10dB 넘게 커져 30ms 이상 이어지는 첫 지점을 찾는다.
    끝은 소리가 끝난 곳 + 0.15초(다음 줄 시작은 넘지 않음). 글자는 건드리지 않고 시각만 바꾼다. 고친 줄 수를 돌려준다."""
    n = int(hop * SR)
    if len(wav) < n * 4 or not segs:
        return 0
    frames = wav[:len(wav) // n * n].reshape(-1, n)
    db = 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-6)
    moved = 0
    for k, sg in enumerate(segs):
        if not sg.get("text"):
            continue
        a, b = int(sg["start"] / hop), int(sg["end"] / hop)
        lo, hi = max(0, a - int(look / hop)), min(len(db), a + int(look / hop))
        if hi - lo < 5:
            continue
        floor = np.percentile(db[max(0, lo - 100):min(len(db), b + 1)], 10)   # 줄 앞 1초~줄 끝의 조용한 부분
        loud = db > floor + 10
        prev_end = int(segs[k - 1]["end"] / hop) if k else 0
        start = None
        for i in range(max(lo, prev_end), hi - 2):
            if loud[i] and loud[i + 1] and loud[i + 2]:
                start = i
                break
        if start is None:
            continue
        new_s = max(round(start * hop - 0.05, 3), 0.0)          # 첫 소리 50ms 앞(자음이 잘려 보이지 않게)
        e_lo, e_hi = max(start + 1, b - int(look / hop)), min(len(db), b + int(look / hop))
        tail = [i for i in range(e_lo, e_hi) if loud[i]]
        new_e = round(tail[-1] * hop + 0.15, 3) if tail else sg["end"]
        nxt = segs[k + 1]["start"] if k + 1 < len(segs) else None
        if nxt is not None:
            new_e = min(new_e, nxt)
        new_e = max(new_e, new_s + 0.3)
        if abs(new_s - sg["start"]) > 0.02 or abs(new_e - sg["end"]) > 0.02:
            moved += 1
        sg["start"], sg["end"] = new_s, new_e
    return moved


class QwenEngine:
    name = "Qwen3-ASR-1.7B"

    def __init__(self, use_aligner: bool = True, device: str = "auto", batch: int = 8):
        self.asr_dir = paths.model_dir("Qwen3-ASR-1.7B")
        self.al_dir = paths.model_dir("Qwen3-ForcedAligner-0.6B")
        self.use_aligner, self.device, self.batch = use_aligner, device, batch
        self.used_device = ""

    def _dev(self):
        import torch
        if self.device == "cpu" or not torch.cuda.is_available():
            return "cpu", torch.float32
        return "cuda:0", torch.bfloat16

    def _load_asr(self, dev, dtype):
        from .compat import fix_nagisa
        fix_nagisa()                                   # 한글 경로에서 nagisa import 실패 보정
        from qwen_asr import Qwen3ASRModel
        return Qwen3ASRModel.from_pretrained(str(self.asr_dir), dtype=dtype, device_map=dev,
                                             attn_implementation="sdpa", max_inference_batch_size=self.batch,
                                             max_new_tokens=1024)

    def transcribe(self, wav_path: str, lang: str | None = None, progress=None, cancelled=lambda: False):
        wav = load_wav(wav_path)
        chunks = vad_chunks(wav)
        if not chunks:
            return [], lang or ""
        dev, dtype = self._dev()
        forced = QWEN_LANG.get(lang) if lang else None
        texts: list[tuple[str, str]] = []
        while True:                                   # OOM → 배치 절반 → CPU
            model = None
            try:
                model = self._load_asr(dev, dtype)
                texts = []
                for i in range(0, len(chunks), self.batch):
                    if cancelled():
                        return [], lang or ""
                    part = chunks[i:i + self.batch]
                    res = model.transcribe([(wav[int(s * SR):int(e * SR)], SR) for s, e in part], language=forced)
                    texts += [(r.language, r.text) for r in res]
                    if progress:
                        progress("asr", min(i + self.batch, len(chunks)), len(chunks))
                self.used_device = dev
                break
            except Exception as e:  # noqa: BLE001
                if not _is_oom(e):
                    raise
                del model
                model = None
                _free()
                if self.batch > 1:
                    self.batch //= 2
                elif dev != "cpu":
                    dev, dtype = "cpu", __import__("torch").float32
                else:
                    raise
            finally:
                del model
                _free()

        # 언어: 강제 지정이 없으면 구간별 감지 결과 중 가장 많이 나온 것
        codes = [CODE_OF.get((l or "").split(",")[0].strip().lower(), "") for l, t in texts if t.strip()]
        detected = lang or (max(set(codes), key=codes.count) if codes else "")

        aligns: list = [None] * len(chunks)
        if self.use_aligner and detected in ALIGN_LANGS:
            aligns = self._align(wav, chunks, texts, detected, dev, progress, cancelled)

        segs: list[dict] = []
        for (s, e), (l, t), al in zip(chunks, texts, aligns):
            code = CODE_OF.get((l or "").split(",")[0].strip().lower(), "") or detected
            if not t.strip():
                # 말소리로 잡혔는데 글자가 안 나온 구간: 지어내지 않고 '불확실'로 남긴다
                segs.append({"start": s, "end": e, "text": "", "lang": code, "uncertain": True})
                continue
            items = [(it.text, s + it.start_time, s + it.end_time) for it in al] if al else None
            segs += split_lines(t, items, s, e, code)
        return segs, detected

    def _align(self, wav, chunks, texts, lang, dev, progress, cancelled):
        import torch
        from .compat import fix_nagisa
        fix_nagisa()
        from qwen_asr import Qwen3ForcedAligner
        out: list = [None] * len(chunks)
        al = None
        try:
            dtype = torch.bfloat16 if dev != "cpu" else torch.float32
            al = Qwen3ForcedAligner.from_pretrained(str(self.al_dir), dtype=dtype, device_map=dev, attn_implementation="sdpa")
            for i, ((s, e), (_l, t)) in enumerate(zip(chunks, texts)):
                if cancelled():
                    break
                if t.strip():
                    out[i] = al.align(audio=(wav[int(s * SR):int(e * SR)], SR), text=t, language=QWEN_LANG[lang])[0]
                if progress:
                    progress("align", i + 1, len(chunks))
        except Exception as e:  # noqa: BLE001
            if not _is_oom(e):
                raise
            # 정렬기 OOM: 시각만 거칠어지고 글자는 그대로이므로 비례 시각으로 계속한다
        finally:
            del al
            _free()
        return out


class WhisperEngine:
    name = "faster-whisper large-v3-turbo"

    def __init__(self, device: str = "auto", model_dir=None, name: str = ""):
        self.dir = model_dir or paths.model_dir("faster-whisper-large-v3-turbo")
        self.name = name or self.name
        self.device = device
        self.used_device = ""

    def transcribe(self, wav_path: str, lang: str | None = None, progress=None, cancelled=lambda: False):
        from faster_whisper import WhisperModel
        tries = [("cuda", "float16"), ("cuda", "int8_float16"), ("cpu", "int8")]
        if self.device == "cpu":
            tries = tries[2:]
        last = None
        for dev, ct in tries:
            model = None
            try:
                model = WhisperModel(str(self.dir), device=dev, compute_type=ct)
                # 긴 음성을 통째로 넘기면 무음으로 나뉜 여러 문장 중 일부를 빠뜨림(FLEURS 이어 붙인 시험에서 영어 단어 35% 누락,
                # 2026-12-20 실측) → 다른 엔진과 같이 말소리 구간(30초 이하)마다 따로 인식하고 단어 시각으로 자막 줄을 나눈다.
                # 파일 경로 대신 배열로 넘긴다: faster-whisper 1.2.1 의 디코더가 av 19 와 맞지 않음(metadata_errors 인자 오류, 2026-12-14 실측)
                wav = load_wav(wav_path)
                chunks = vad_chunks(wav)
                segs, found = [], []
                for k, (cs, ce) in enumerate(chunks):
                    if cancelled():
                        break
                    it, info = model.transcribe(wav[int(cs * SR):int(ce * SR)], language=lang, vad_filter=False, beam_size=5,
                                                condition_on_previous_text=False, word_timestamps=True)
                    parts = list(it)
                    code = lang or info.language
                    found.append(code)
                    text = "".join(x.text for x in parts).strip()
                    if not text:
                        segs.append({"start": cs, "end": ce, "text": "", "lang": code, "uncertain": True})
                    else:
                        items = [(w.word, cs + w.start, cs + w.end) for x in parts for w in (x.words or [])]
                        # 낮은 확신 또는 별표(검열 의심)는 표시만 한다
                        unsure = any(x.avg_logprob < -1.0 or x.no_speech_prob > 0.6 for x in parts) or "*" in text
                        for x in split_lines(text, items or None, cs, ce, code):
                            x["uncertain"] = unsure
                            segs.append(x)
                    if progress:
                        progress("asr", k + 1, len(chunks))
                self.used_device = f"{dev}/{ct}"
                return segs, lang or (max(set(found), key=found.count) if found else "")
            except Exception as e:  # noqa: BLE001
                last = e
                if not (_is_oom(e) or "cuda" in str(e).lower() or "cublas" in str(e).lower() or "cudnn" in str(e).lower()):
                    raise
            finally:
                del model
                _free()
        raise RuntimeError(f"Whisper 실행 실패: {last}")


COHERE_LANGS = {"ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh"}   # 모델 카드 14개 언어
COHERE_EXTRA = paths.ROOT / "runtime" / "extra" / "cohere"


def use_cohere_libs() -> None:
    """Cohere 는 transformers 5.27 이 필요하고 Qwen(qwen-asr)은 4.57 에서만 돈다 → 별도 폴더를 이 작업 프로세스에서만 앞에 넣는다.
    transformers 를 import 하기 전에 불러야 한다. kernels 꾸러미는 오프라인에서 인터넷을 찾다 실패하므로 끈다."""
    import os
    import sys
    os.environ["USE_HUB_KERNELS"] = "0"
    for d in (COHERE_EXTRA / "_deps", COHERE_EXTRA):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))


def guess_lang(text: str) -> str:
    """글자 종류로 언어 추정(Whisper 가 없을 때만). 한글→ko, 가나→ja, 한자만→zh, 그 밖→en."""
    if re.search(r"[\uac00-\ud7a3]", text):
        return "ko"
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh"
    return "en"


class CohereEngine:
    name = "Cohere Transcribe 2.0"

    def __init__(self, use_aligner: bool = True, device: str = "auto", batch: int = 8):
        self.dir = paths.model_dir("cohere-transcribe-2.0")
        self.device, self.batch = device, batch
        self.used_device = ""

    def _detect(self, wav, chunks) -> str:
        """언어 자동 감지: Cohere 는 감지한 언어를 알려 주지 않으므로 Whisper 로 앞 30초 말소리만 보고 정한다."""
        wdir = paths.model_dir("faster-whisper-large-v3-turbo")
        if not (wdir / "model.bin").exists():
            return ""
        from faster_whisper import WhisperModel
        clip = np.concatenate([wav[int(s * SR):int(e * SR)] for s, e in chunks])[:30 * SR]
        m = None
        try:
            m = WhisperModel(str(wdir), device="cpu" if self.device == "cpu" else "auto", compute_type="int8")
            lang, _p, _all = m.detect_language(clip)
            return lang
        finally:
            del m
            _free()

    def transcribe(self, wav_path: str, lang: str | None = None, progress=None, cancelled=lambda: False):
        use_cohere_libs()
        import torch
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
        wav = load_wav(wav_path)
        chunks = vad_chunks(wav)
        if not chunks:
            return [], lang or ""
        lang = lang or self._detect(wav, chunks)
        if lang and lang not in COHERE_LANGS:
            raise RuntimeError(f"Cohere Transcribe 2.0 은 이 언어({lang})를 지원하지 않습니다. 인식 모델을 Qwen3-ASR 로 바꿔 주세요.")
        dev = "cpu" if self.device == "cpu" or not torch.cuda.is_available() else "cuda:0"
        proc = AutoProcessor.from_pretrained(str(self.dir))
        segs: list[dict] = []
        while True:                                   # OOM → 배치 절반 → CPU (Qwen 과 같은 방식)
            model = None
            try:
                dtype = torch.bfloat16 if dev != "cpu" else torch.float32
                model = AutoModelForSpeechSeq2Seq.from_pretrained(str(self.dir), dtype=dtype, device_map=dev)
                segs, found = [], []
                for i in range(0, len(chunks), self.batch):
                    if cancelled():
                        return [], lang or ""
                    part = chunks[i:i + self.batch]
                    audio = [wav[int(s * SR):int(e * SR)] for s, e in part]
                    inp = proc.apply_transcription_request(audio, language=lang or None).to(model.device, dtype=model.dtype)
                    out = model.generate(**inp, return_alignment_logits=True)
                    texts = proc.decode(out.sequences, skip_special_tokens=True, audio_chunk_index=inp.get("audio_chunk_index"))
                    words = proc.align_word_timestamps(texts, out.alignment_logits, inp["attention_mask"], language=lang or None,
                                                       audio_chunk_index=inp.get("audio_chunk_index"))
                    for (s, e), t, w in zip(part, texts, words):
                        code = lang or guess_lang(t)
                        found.append(code)
                        if not t.strip():
                            # 말소리로 잡혔는데 글자가 안 나온 구간(신음·속삭임 등): 지어내지 않고 '불확실'로 남긴다
                            segs.append({"start": s, "end": e, "text": "", "lang": code, "uncertain": True})
                            continue
                        items = [(c["text"], s + c["timestamp"][0], s + c["timestamp"][1]) for c in w.get("chunks", [])
                                 if c.get("timestamp") and c["timestamp"][0] is not None]
                        segs += split_lines(t.strip(), items or None, s, e, code)
                    if progress:
                        progress("asr", min(i + self.batch, len(chunks)), len(chunks))
                self.used_device = dev
                detected = lang or (max(set(found), key=found.count) if found else "")
                return segs, detected
            except Exception as e:  # noqa: BLE001
                if not _is_oom(e):
                    raise
                del model
                model = None
                _free()
                if self.batch > 1:
                    self.batch //= 2
                elif dev != "cpu":
                    dev = "cpu"
                else:
                    raise
            finally:
                del model
                _free()


# ---------- 2026-12-20 추가 엔진(수정 요청서 9번) ----------
def char_items(text: str, known: dict[int, tuple[float, float]], start: float, end: float) -> list[tuple[str, float, float]]:
    """split_lines 용 글자 단위 시각. known = {text 안 글자 위치: (시작, 끝)}(정렬 모델이 아는 글자만).
    모르는 글자(숫자·기호·사전에 없는 한자)는 앞뒤 아는 글자 사이를 나눠 채운다(글자 순서가 어긋나지 않게)."""
    pos = [i for i, ch in enumerate(text) if _kept(ch)]
    if not pos:
        return []
    out, k = [], 0
    while k < len(pos):
        p = pos[k]
        if p in known:
            out.append((text[p], *known[p]))
            k += 1
            continue
        j = k
        while j < len(pos) and pos[j] not in known:
            j += 1
        a = out[-1][2] if out else start
        b = known[pos[j]][0] if j < len(pos) else end
        b = max(b, a)
        n = j - k
        out += [(text[pos[k + m]], a + (b - a) * m / n, a + (b - a) * (m + 1) / n) for m in range(n)]
        k = j
    return out


PUNCT_JA = set("、。！？!?")


def punctuate(texts: list[str]) -> list[str]:
    """문장부호가 없는 일본어 인식 결과에 。、？ 를 붙인다(Kotoba-Whisper v2.1 모델 카드와 같은 pcs_47lang 모델).
    글자는 절대 바꾸지 않는다: 부호를 뺀 결과가 원래 글자와 다르면 원래 글을 쓴다. 이미 부호가 있으면 그대로."""
    from . import models
    if not models.installed("punct-47") or not texts:
        return texts
    from punctuators.models.punc_cap_seg_model import PunctCapSegConfigONNX, PunctCapSegModelONNX
    m = models.CATALOG["punct-47"]
    src = paths.model_dir(m["dir"])
    names = ("config.yaml", "spe_unigram_64k_lowercase_47lang.model", "punct_cap_seg_47lang.onnx")
    if not str(src).isascii():                       # sentencepiece 가 '▶'·한글 경로를 못 연다(2026-12-20 실측) → ASCII 경로 사본
        import shutil
        from .compat import ascii_dir
        dst = ascii_dir("punct-47")
        if dst is None:
            return texts                             # 대안 없음: 문장부호 없이 계속(글자는 그대로)
        for n in names:
            if not (dst / n).exists() or (dst / n).stat().st_size != (src / n).stat().st_size:
                shutil.copyfile(src / n, dst / n)
        src = dst
    model = PunctCapSegModelONNX(PunctCapSegConfigONNX(directory=str(src), config_filename=names[0], spe_filename=names[1],
                                                       model_filename=names[2]))
    todo = [i for i, t in enumerate(texts) if t.strip() and not any(c in PUNCT_JA for c in t)]
    out = list(texts)
    if todo:
        res = model.infer([texts[i] for i in todo])
        bare = lambda x: "".join(c for c in x if not unicodedata.category(c).startswith("P") and not c.isspace())   # noqa: E731
        for i, parts in zip(todo, res):
            cand = "".join(parts)
            if "unk" not in cand.lower() and bare(cand) == bare(texts[i]):
                out[i] = cand
    return out


class WhisperXEngine(WhisperEngine):
    """WhisperX 와 같은 순서: faster-whisper large-v3 인식 → 같은 wav2vec2 CTC 모델로 글자 시각 정렬 → 자막 줄로 나눔.
    정렬 모델: 영어 facebook/wav2vec2-base-960h, 일본어 jonatasgrosman/wav2vec2-large-xlsr-53-japanese(WhisperX 기본값과 같음).
    그 밖 언어나 정렬 모델이 없으면 Whisper 구간 시각을 그대로 쓴다. 글자는 고치지 않는다."""
    ALIGN = {"en": "w2v-en", "ja": "w2v-ja"}

    def __init__(self, device: str = "auto", name: str = ""):
        super().__init__(device, paths.model_dir("faster-whisper-large-v3"), name or "WhisperX 방식")

    def transcribe(self, wav_path: str, lang: str | None = None, progress=None, cancelled=lambda: False):
        segs, lang = super().transcribe(wav_path, lang, progress, cancelled)
        from . import models
        key = self.ALIGN.get(lang or "")
        if not segs or not key or not models.installed(key) or cancelled():
            self.aligned = 0
            return segs, lang
        import torch
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        import torchaudio.functional as F
        wav = load_wav(wav_path)
        d = paths.model_dir(models.CATALOG[key]["dir"])
        dev = "cpu" if self.device == "cpu" or not torch.cuda.is_available() else "cuda:0"
        proc = Wav2Vec2Processor.from_pretrained(str(d))
        model = Wav2Vec2ForCTC.from_pretrained(str(d)).to(dev).eval()
        vocab = {k.lower(): v for k, v in proc.tokenizer.get_vocab().items()}
        blank = proc.tokenizer.pad_token_id
        out, self.aligned = [], 0
        try:
            for n, sg in enumerate(segs):
                if cancelled():
                    break
                text, a, b = sg["text"], sg["start"], sg["end"]
                piece = wav[int(a * SR):int(b * SR)]
                known: dict[int, tuple[float, float]] = {}
                idx = [(i, vocab[ch.lower()]) for i, ch in enumerate(text) if _kept(ch) and ch.lower() in vocab]
                if idx and len(piece) > SR * 0.1:
                    with torch.inference_mode():
                        x = proc(piece, sampling_rate=SR, return_tensors="pt").input_values.to(dev)
                        em = torch.log_softmax(model(x).logits[0].float(), -1).cpu()
                    try:
                        ali, sc = F.forced_align(em[None], torch.tensor([[t for _i, t in idx]], dtype=torch.int32), blank=blank)
                        spans = F.merge_tokens(ali[0], sc[0].exp())
                        fr = (b - a) / em.shape[0]
                        if len(spans) == len(idx):
                            known = {i: (a + sp.start * fr, a + sp.end * fr) for (i, _t), sp in zip(idx, spans)}
                            self.aligned += 1
                    except RuntimeError:
                        pass                                  # 글자 수가 프레임보다 많은 짧은 구간 등: 구간 시각 그대로
                pieces = split_lines(text, char_items(text, known, a, b) if known else None, a, b, lang)
                for x in pieces:
                    x["uncertain"] = sg.get("uncertain", False)
                out += pieces
                if progress:
                    progress("align", n + 1, len(segs))
        finally:
            del model
            _free()
        return out, lang


class KotobaEngine:
    """Kotoba-Whisper v2.1(일본어 전용). 말소리 구간(30초 이하)을 transformers 로 인식 → 문장부호(pcs_47lang) →
    (선택) Qwen3-ForcedAligner 로 글자 시각. 모델 카드의 파이프라인(trust_remote_code)은 쓰지 않고 같은 단계를 직접 부른다."""
    name = "Kotoba-Whisper v2.1"

    def __init__(self, use_aligner: bool = True, device: str = "auto", batch: int = 8):
        self.dir = paths.model_dir("kotoba-whisper-v2.1")
        self.use_aligner, self.device, self.batch = use_aligner, device, batch
        self.used_device = ""

    def transcribe(self, wav_path: str, lang: str | None = None, progress=None, cancelled=lambda: False):
        if lang and lang != "ja":
            raise RuntimeError("Kotoba-Whisper 는 일본어 전용입니다. 원문 언어를 ‘자동’ 또는 ‘일본어’로 하거나 인식 모델을 바꿔 주세요.")
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        wav = load_wav(wav_path)
        chunks = vad_chunks(wav)
        if not chunks:
            return [], "ja"
        dev = "cpu" if self.device == "cpu" or not torch.cuda.is_available() else "cuda:0"
        proc = WhisperProcessor.from_pretrained(str(self.dir))
        texts: list[str] = []
        while True:                                   # OOM → 배치 절반 → CPU
            model = None
            try:
                dtype = torch.float16 if dev != "cpu" else torch.float32
                model = WhisperForConditionalGeneration.from_pretrained(str(self.dir), dtype=dtype).to(dev).eval()
                texts = []
                for i in range(0, len(chunks), self.batch):
                    if cancelled():
                        return [], "ja"
                    part = chunks[i:i + self.batch]
                    feats = proc([wav[int(s * SR):int(e * SR)] for s, e in part], sampling_rate=SR, return_tensors="pt").input_features
                    with torch.inference_mode():
                        ids = model.generate(feats.to(dev, dtype), language="ja", task="transcribe", max_new_tokens=220)
                    texts += [t.strip() for t in proc.batch_decode(ids, skip_special_tokens=True)]
                    if progress:
                        progress("asr", min(i + self.batch, len(chunks)), len(chunks))
                self.used_device = dev
                break
            except Exception as e:  # noqa: BLE001
                if not _is_oom(e):
                    raise
                del model
                model = None
                _free()
                if self.batch > 1:
                    self.batch //= 2
                elif dev != "cpu":
                    dev = "cpu"
                else:
                    raise
            finally:
                del model
                _free()
        texts = punctuate(texts)
        return finish_ja(wav, chunks, texts, self.use_aligner, dev, progress, cancelled), "ja"


def finish_ja(wav, chunks, texts, use_aligner, dev, progress, cancelled, items_of=None) -> list[dict]:
    """일본어 전용 엔진 공통 마무리: (정렬기가 있으면) 글자 시각 → 자막 줄. 빈 결과 구간은 '불확실'로 남긴다(지어내지 않음)."""
    from . import models
    aligns: list = [None] * len(chunks)
    if use_aligner and models.installed("qwen-aligner") and not cancelled():
        aligns = QwenEngine(device="cpu" if dev == "cpu" else "auto")._align(wav, chunks, [("Japanese", t) for t in texts], "ja",
                                                                             dev, progress, cancelled)
    segs: list[dict] = []
    for k, ((s, e), t, al) in enumerate(zip(chunks, texts, aligns)):
        if not t.strip():
            segs.append({"start": s, "end": e, "text": "", "lang": "ja", "uncertain": True})
            continue
        items = [(it.text, s + it.start_time, s + it.end_time) for it in al] if al else (items_of(k, t) if items_of else None)
        segs += split_lines(t, items, s, e, "ja")
    return segs


class ReazonEngine:
    """ReazonSpeech k2 v2(일본어 전용, Zipformer RNN-T). sherpa-onnx 로 CPU 에서 실행. 구간 30초 이하만 받으므로 말소리 구간을
    25초 이하로 나눠 넣는다. 글자 시각은 모델이 내는 토큰 시각을 쓰고, 정렬기가 있으면 정렬기 시각을 쓴다."""
    name = "ReazonSpeech k2 v2"

    def __init__(self, use_aligner: bool = True, device: str = "auto"):
        self.dir = paths.model_dir("reazonspeech-k2-v2")
        self.use_aligner, self.device = use_aligner, device
        self.used_device = "cpu"

    def transcribe(self, wav_path: str, lang: str | None = None, progress=None, cancelled=lambda: False):
        if lang and lang != "ja":
            raise RuntimeError("ReazonSpeech 는 일본어 전용입니다. 원문 언어를 ‘자동’ 또는 ‘일본어’로 하거나 인식 모델을 바꿔 주세요.")
        import os
        import sherpa_onnx as so
        wav = load_wav(wav_path)
        chunks = vad_chunks(wav, max_sec=25.0)
        if not chunks:
            return [], "ja"
        d = self.dir
        rec = so.OfflineRecognizer.from_transducer(encoder=str(d / "encoder-epoch-99-avg-1.onnx"), decoder=str(d / "decoder-epoch-99-avg-1.onnx"),
                                                   joiner=str(d / "joiner-epoch-99-avg-1.onnx"), tokens=str(d / "tokens.txt"),
                                                   num_threads=max(2, (os.cpu_count() or 4) // 2), sample_rate=SR, feature_dim=80,
                                                   decoding_method="greedy_search")
        texts, toks = [], []
        # 말 시작에서 딱 자르면 첫 문장을 통째로 놓치고, VAD 가 말 시작을 늦게 잡기도 함(2026-12-20 실측) →
        # 앞뒤 실제 음성 0.3초(옆 구간과 겹치지 않게) + 무음 0.5초를 붙여 넣는다. 시각은 원래 위치로 되돌린다.
        z = np.zeros(int(0.5 * SR), np.float32)
        ext = [(max(s - 0.3, chunks[k - 1][1] if k else 0.0), min(e + 0.3, chunks[k + 1][0] if k + 1 < len(chunks) else len(wav) / SR))
               for k, (s, e) in enumerate(chunks)]
        for i in range(0, len(chunks), 8):
            if cancelled():
                return [], "ja"
            part = chunks[i:i + 8]
            streams = []
            for xs, xe in ext[i:i + 8]:
                st = rec.create_stream()
                st.accept_waveform(SR, np.concatenate([z, wav[int(xs * SR):int(xe * SR)], z]))
                streams.append(st)
            for st in streams:                       # 하나씩: sherpa-onnx 2.0.4 묶음 처리는 길이가 다른 구간의 앞부분을 잃음(2026-12-20 실측)
                rec.decode_stream(st)
            for (s, e), (xs, _xe), st in zip(part, ext[i:i + 8], streams):
                r = st.result
                texts.append(r.text.strip())
                ts = [xs - 0.5 + t for t in r.timestamps]          # 붙인 무음·여유만큼 되돌린 실제 시각
                toks.append([(tk, max(t0, s), min(max(ts[j + 1] if j + 1 < len(ts) else t0 + 0.25, t0), e))
                             for j, (tk, t0) in enumerate(zip(r.tokens, ts))])
            if progress:
                progress("asr", min(i + 8, len(chunks)), len(chunks))
        del rec
        texts = punctuate(texts)
        return finish_ja(wav, chunks, texts, self.use_aligner, "cpu" if self.device == "cpu" else "cuda:0", progress, cancelled,
                         items_of=lambda k, _t: toks[k] or None), "ja"


ENGINES = {"qwen": QwenEngine, "whisper": WhisperEngine, "cohere": CohereEngine, "whisperx": WhisperXEngine,
           "kotoba": KotobaEngine, "reazon": ReazonEngine}


def make_engine(key: str, device: str = "auto", use_aligner: bool = True):
    """모델 목록 키 → 엔진. 작업 실행·자체 점검·비교 시험이 모두 여기를 쓴다."""
    from . import models
    m = models.CATALOG[key]
    e = m["engine"]
    if e == "whisper":
        return WhisperEngine(device, paths.model_dir(m["dir"]), m["name"])
    if e == "whisperx":
        return WhisperXEngine(device, m["name"])
    if e == "cohere":
        return CohereEngine(device=device)
    return ENGINES[e](use_aligner=use_aligner, device=device)
