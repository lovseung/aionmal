"""화자 분리 비교 시험: FLEURS 실제 녹음을 잘라 정답을 아는 대화를 만들고, 대사마다 '앞 대사와 화자가 같은가'를 맞히는지 잰다.
(하이픈 '- ' 을 붙일지 정하는 기준과 같다.) 쓰는 법: python tools/bench_diar.py [sherpa|pyannote|all]
주의: FLEURS 는 파일마다 화자 번호가 없어, 서로 다른 파일 = 서로 다른 사람으로 가정한다(같은 사람일 수도 있음)."""
from __future__ import annotations

import csv
import random
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
FL = ROOT / "cache" / "fleurs"
DT = ROOT / "cache" / "diar_test"
SR = 16000


_VO: dict = {}


def speech_only(a: np.ndarray) -> np.ndarray:
    """20ms 마다 음량을 재어 조용한 부분(앞뒤·문장 사이 무음)을 뺀다 — 대사 구간이 실제 말소리로 채워지게."""
    fr = 320
    n = len(a) // fr
    rms = np.sqrt((a[:n * fr].reshape(n, fr) ** 2).mean(1))
    keep = rms > np.percentile(rms, 95) * 0.15          # 녹음마다 음량이 달라 상대 기준만 씀
    out = a[:n * fr].reshape(n, fr)[keep].reshape(-1)
    return out / (np.abs(out).max() + 1e-6) * 0.5          # 음량 맞춤(목소리 크기로 구분하지 않게)


def voices(lang: str) -> list[tuple[np.ndarray, str]]:
    if lang in _VO:
        return _VO[lang]
    sex = {r[1]: r[6] for r in csv.reader(open(FL / lang / "test.tsv", encoding="utf-8"), delimiter="\t") if len(r) > 6}
    out = []
    for f in sorted((FL / lang / "wav").glob("*.wav")):
        a, sr = sf.read(f, dtype="float32")
        if a.ndim > 1:
            a = a.mean(1)
        if sr != SR:
            import librosa
            a = librosa.resample(a, orig_sr=sr, target_sr=SR)
        out.append((speech_only(a), sex.get(f.name, "?")))
    _VO[lang] = out
    return out


def make_dialog(lang: str, n_spk: int, turns: int, seed: int, mixed_sex: bool) -> tuple[np.ndarray, list[tuple[float, float, int]]]:
    rnd = random.Random(seed)
    vs = voices(lang)
    if mixed_sex:
        f = [v for v in vs if v[1] == "FEMALE"]
        m = [v for v in vs if v[1] == "MALE"]
        pick = [rnd.choice(f), rnd.choice(m)] + rnd.sample(vs, n_spk - 2)
    else:
        s = "MALE" if sum(v[1] == "MALE" for v in vs) >= n_spk else "FEMALE"
        pick = rnd.sample([v for v in vs if v[1] == s], n_spk)
    pos = [0] * n_spk
    audio, ref, t, spk = [], [], 0.0, 0
    for i in range(turns):
        if i and rnd.random() < 0.7:                      # 70% 는 화자 바뀜, 30% 는 같은 사람이 이어 말함
            spk = rnd.choice([k for k in range(n_spk) if k != spk])
        a = pick[spk][0]
        ln = int(rnd.uniform(1.2, 4.5) * SR)
        if pos[spk] + ln > len(a):
            pos[spk] = 0
        seg = a[pos[spk]:pos[spk] + ln]
        pos[spk] += ln
        gap = np.zeros(int(rnd.uniform(0.15, 0.9) * SR), np.float32)
        audio += [seg, gap]
        ref.append((t, t + len(seg) / SR, spk))
        t += (len(seg) + len(gap)) / SR
    return np.concatenate(audio), ref


def run_sherpa(audio: np.ndarray, emb: str = "eres2net_base.onnx", thr: float = 0.5) -> list[tuple[float, float, int]]:
    sys.path.insert(0, str(DT / "sherpa"))
    import sherpa_onnx as so
    cfg = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(DT / "models/sherpa-onnx-pyannote-segmentation-3-0/model.onnx"))),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=str(DT / "models" / emb)),
        clustering=so.FastClusteringConfig(num_clusters=-1, threshold=thr), min_duration_on=0.2, min_duration_off=0.3)
    sd = so.OfflineSpeakerDiarization(cfg)
    return [(s.start, s.end, s.speaker) for s in sd.process(audio).sort_by_start_time()]


_PIPE = None


def run_pyannote(audio: np.ndarray) -> list[tuple[float, float, int]]:
    global _PIPE
    sys.path.insert(0, str(DT / "pya"))
    import torch
    from pyannote.audio import Pipeline
    if _PIPE is None:
        _PIPE = Pipeline.from_pretrained(str(DT / "models" / "community-1"))
        if torch.cuda.is_available():
            _PIPE.to(torch.device("cuda"))
    out = _PIPE({"waveform": torch.from_numpy(audio)[None], "sample_rate": SR})
    ann = getattr(out, "exclusive_speaker_diarization", None) or getattr(out, "speaker_diarization", out)
    labels: dict = {}
    return [(s.start, s.end, labels.setdefault(lab, len(labels))) for s, _, lab in ann.itertracks(yield_label=True)]


def label_turns(ref, hyp, min_cover: float = 0.6) -> list[int | None]:
    """대사마다 가장 많이 겹친 예측 화자. 겹친 비율이 min_cover 미만이면 '불확실'(None) — 하이픈을 붙이지 않는 경우."""
    out = []
    for a, b, _ in ref:
        cov: dict = {}
        for s, e, k in hyp:
            o = min(b, e) - max(a, s)
            if o > 0:
                cov[k] = cov.get(k, 0) + o
        if not cov:
            out.append(None)
            continue
        k, v = max(cov.items(), key=lambda x: x[1])
        out.append(k if v / (b - a) >= min_cover else None)
    return out


def score(ref, lab) -> dict:
    """연달아 오는 두 대사마다: 정답(같음/다름) vs 예측. 예측이 불확실이면 '구분 안 함'(= 같음 취급, 하이픈 없음)."""
    tp = fp = fn = tn = unk = 0
    for i in range(1, len(ref)):
        real = ref[i][2] != ref[i - 1][2]
        if lab[i] is None or lab[i - 1] is None:
            unk += 1
            fn += real
            tn += not real
            continue
        pred = lab[i] != lab[i - 1]
        tp += real and pred
        fp += pred and not real
        fn += real and not pred
        tn += not real and not pred
    n = tp + fp + fn + tn
    return {"정확도": (tp + tn) / n, "잘못 붙인 하이픈": fp, "빠뜨린 하이픈": fn, "불확실": unk, "쌍": n}


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    cases = [("ja_jp", 2, True), ("ja_jp", 2, False), ("ja_jp", 3, True), ("en_us", 2, True), ("en_us", 3, False), ("cmn_hans_cn", 2, False)]
    engines = {"sherpa(ERes2Net)": lambda a: run_sherpa(a), "sherpa(CAM++ en)": lambda a: run_sherpa(a, "campp_en.onnx"),
               "pyannote community-1": run_pyannote}
    if which != "all":
        engines = {k: v for k, v in engines.items() if k.startswith(which)}
    tot = {k: [0, 0, 0, 0, 0.0] for k in engines}
    for lang, n, mixed in cases:
        for seed in (1, 2, 3):
            audio, ref = make_dialog(lang, n, 30, seed, mixed)
            for name, fn in engines.items():
                t0 = time.time()
                r = score(ref, label_turns(ref, fn(audio)))
                el = time.time() - t0
                t = tot[name]
                t[0] += r["정확도"] * r["쌍"]; t[1] += r["쌍"]; t[2] += r["잘못 붙인 하이픈"]; t[3] += r["빠뜨린 하이픈"]; t[4] += el
                print(f"{lang} 화자{n} {'남녀섞임' if mixed else '같은성별'} #{seed} {name}: 정확도 {r['정확도']:.0%} "
                      f"잘못붙임 {r['잘못 붙인 하이픈']} 빠뜨림 {r['빠뜨린 하이픈']} 불확실 {r['불확실']} ({el:.1f}초, 길이 {len(audio) / SR:.0f}초)", flush=True)
    print("\n== 합계 ==")
    for name, t in tot.items():
        print(f"{name}: 정확도 {t[0] / t[1]:.1%} · 잘못 붙인 하이픈 {t[2]} · 빠뜨린 하이픈 {t[3]} · 대사 쌍 {t[1]} · 걸린 시간 {t[4]:.0f}초")


if __name__ == "__main__":
    main()
