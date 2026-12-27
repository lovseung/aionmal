"""화자 분리 → 자막 줄마다 화자(spk = 'A', 'B', …)를 붙인다. 확실하지 않으면 '' (하이픈을 붙이지 않음).

판단 규칙(요청: 실제로 화자가 바뀐 것이 확인될 때만 '- '):
- 그 줄 시간의 min_cover(60%) 이상을 한 화자가 차지해야 그 화자로 정한다.
- 두 번째로 많이 차지한 화자가 mixed(30%) 이상이면 한 줄에 두 사람이 섞인 것 → ''.
- 엔진이 화자 하나만 찾으면 모두 'A'(하이픈 없음).
엔진: 기본 pyannote community-1(GPU, CC-BY-4.0). sherpa-onnx 는 비교용(설치돼 있을 때만). 비교 시험 tools/bench_diar.py
(2026-12-15, 남녀 섞인 대화 261쌍: pyannote 89.7%·잘못 붙인 하이픈 0, sherpa CAM++ 88.4%·1, ERes2Net 87.7%·3)."""
from __future__ import annotations

import string
import sys
from pathlib import Path

import numpy as np

from . import models, paths

DIAR = paths.MODELS / "diarization"          # sherpa 비교용(기본 배포에는 없음)


def turns_sherpa(audio: np.ndarray, sr: int = 16000) -> list[tuple[float, float, int]]:
    import sherpa_onnx as so
    cfg = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(DIAR / "sherpa" / "segmentation.onnx"))),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=str(DIAR / "sherpa" / "embedding.onnx")),
        clustering=so.FastClusteringConfig(num_clusters=-1, threshold=0.5), min_duration_on=0.2, min_duration_off=0.3)
    sd = so.OfflineSpeakerDiarization(cfg)
    if sr != sd.sample_rate:
        raise RuntimeError(f"화자 분리는 {sd.sample_rate}Hz 음성이 필요합니다.")
    return [(s.start, s.end, s.speaker) for s in sd.process(audio.astype(np.float32)).sort_by_start_time()]


def turns_pyannote(audio: np.ndarray, sr: int = 16000, device: str = "auto") -> list[tuple[float, float, int]]:
    import torch
    from pyannote.audio import Pipeline
    pipe = Pipeline.from_pretrained(str(paths.model_dir(models.CATALOG["diar"]["dir"])))
    if device != "cpu" and torch.cuda.is_available():
        pipe.to(torch.device("cuda"))
    out = pipe({"waveform": torch.from_numpy(audio.astype(np.float32))[None], "sample_rate": sr})
    ann = getattr(out, "exclusive_speaker_diarization", None) or getattr(out, "speaker_diarization", out)
    labels: dict = {}
    turns = [(s.start, s.end, labels.setdefault(lab, len(labels))) for s, _, lab in ann.itertracks(yield_label=True)]
    del pipe
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return turns


ENGINES = {"sherpa": turns_sherpa, "pyannote": turns_pyannote}


def assign(segs: list[dict], turns: list[tuple[float, float, int]], min_cover: float = 0.6, mixed: float = 0.3) -> int:
    """segs 에 'spk' 를 채운다. 반환: 화자가 정해진 줄 수. 화자 번호는 처음 나온 순서대로 A, B, C…"""
    names: dict[int, str] = {}
    letters = string.ascii_uppercase
    n = 0
    for s in segs:
        dur = s["end"] - s["start"]
        cov: dict[int, float] = {}
        for a, b, k in turns:
            o = min(s["end"], b) - max(s["start"], a)
            if o > 0:
                cov[k] = cov.get(k, 0.0) + o
        s["spk"] = ""
        if dur <= 0 or not cov:
            continue
        top = sorted(cov.items(), key=lambda x: -x[1])
        if top[0][1] / dur < min_cover or (len(top) > 1 and top[1][1] / dur >= mixed):
            continue
        k = top[0][0]
        if k not in names:
            names[k] = letters[len(names) % 26] + ("" if len(names) < 26 else str(len(names) // 26))
        s["spk"] = names[k]
        n += 1
    return n


def run(wav: str, segs: list[dict], engine: str = "pyannote", device: str = "auto") -> tuple[int, int]:
    """(화자 수, 화자가 정해진 줄 수)."""
    import soundfile as sf
    audio, sr = sf.read(wav, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(1)
    fn = ENGINES[engine]
    turns = fn(audio, sr, device) if engine == "pyannote" else fn(audio, sr)
    return len({k for *_, k in turns}), assign(segs, turns)


def supported() -> bool:
    """실행 파일(pyannote)이 있는지. Ver 1.2 전체 파일을 받아 업데이트한 설치본에는 없다."""
    from importlib.util import find_spec
    return find_spec("pyannote") is not None


def available(engine: str = "pyannote") -> bool:
    if engine == "pyannote":
        return models.installed("diar") and supported()
    return all(p.exists() for p in (DIAR / "sherpa" / "segmentation.onnx", DIAR / "sherpa" / "embedding.onnx"))


if __name__ == "__main__":       # 단독 시험: python -m onmal.diarize <wav>
    segs = [{"start": float(t), "end": float(t) + 2.0} for t in range(0, 60, 3)]
    print(run(sys.argv[1], segs, sys.argv[2] if len(sys.argv) > 2 else "pyannote"), [s["spk"] for s in segs])
    print(Path(sys.argv[1]).name)
