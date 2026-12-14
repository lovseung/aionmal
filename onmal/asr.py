"""음성 인식. 엔진 두 개를 같은 모양으로 쓴다: transcribe(wav_path, lang|None, progress, cancelled) -> (segments, detected_lang)
segment = {'start','end','text','lang','uncertain'}. 인식된 글자는 절대 고치지 않는다(검열·순화 금지).
- QwenEngine: Silero VAD 로 말소리 구간을 나눠 Qwen3-ASR 로 인식 → (선택) Qwen3-ForcedAligner 로 글자/단어 시각 → 자막 줄로 나눔
  GPU 에는 한 번에 모델 하나만 올린다(ASR → 해제 → 정렬기). OOM 이면 배치를 줄이고, 그래도 안 되면 CPU.
- CohereEngine: Cohere Transcribe 2.0(14개 언어, 들은 그대로 적는 기본 모드, 단어 시각 포함). transformers 5.27 별도 폴더 사용.
- WhisperEngine: faster-whisper. 가벼운 대체 엔진. Whisper 는 욕을 별표로 적는 사례가 보고되어 별표가 나오면 uncertain 으로 표시만 한다.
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
    if items:
        units = [(re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", u)), a, b) for u, a, b in items]
        k = 0
        for u, a, b in units:
            n = len(u)
            span = pos[k:k + n]
            if not span:
                break
            for j, p in enumerate(span):                         # 한 단위 안 글자들에 시간을 나눠 준다
                times[p] = (a + (b - a) * j / n, a + (b - a) * (j + 1) / n)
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
        out.append({"start": round(s, 3), "end": round(max(e, s + 0.3), 3), "text": seg_text, "lang": lang, "uncertain": False})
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

    def __init__(self, device: str = "auto"):
        self.dir = paths.model_dir("faster-whisper-large-v3-turbo")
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
                # 파일 경로 대신 배열로 넘긴다: faster-whisper 1.2.1 의 디코더가 av 19 와 맞지 않음(metadata_errors 인자 오류, 2026-12-14 실측)
                it, info = model.transcribe(load_wav(wav_path), language=lang, vad_filter=True, beam_size=5,
                                            condition_on_previous_text=False)
                segs = []
                for s in it:
                    if cancelled():
                        break
                    segs.append({"start": round(s.start, 3), "end": round(s.end, 3), "text": s.text.strip(),
                                 "lang": info.language,
                                 # 낮은 확신 또는 별표(검열 의심)는 표시만 한다
                                 "uncertain": s.avg_logprob < -1.0 or s.no_speech_prob > 0.6 or "*" in s.text})
                    if progress and info.duration:
                        progress("asr", int(s.end), int(info.duration))
                self.used_device = f"{dev}/{ct}"
                return segs, lang or info.language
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


ENGINES = {"qwen": QwenEngine, "whisper": WhisperEngine, "cohere": CohereEngine}
