"""싱크 보정 정렬기 비교(E단계). 실행: runtime\\python.exe tools\\bench_sync.py <정렬기 qwen|w2v|mfa> <결과 폴더> [간격초=2.0]

자료: FLEURS 영어·일본어 각 40문장(정답 원문 있음)을 무음 '간격초'로 이어 붙이고, 문장 하나를 자막 한 줄로 본다.
정답 시각: 파일마다 단독으로 VAD(여유 0)를 돌려 얻은 첫 말소리 시작·마지막 말소리 끝 + 이어 붙인 위치.
  (기준 자체가 VAD 라 수십 ms 오차가 있을 수 있음 — 정렬기끼리 상대 비교용)
틀어 놓기 3가지: mixed = 홀수 줄만 0.3~1.0초 앞뒤로(무작위, 시드 고정), late = 전체 0.8초 늦게, early = 전체 0.8초 이르게.
보정: 실제 프로그램과 같은 sync.propose(찾는 범위·이미 맞음 판단·신뢰도 규칙 그대로). '바꿈'으로 나온 줄만 바뀐 것으로 친다.
잰 것: 최종 시작·끝과 정답의 차이(중앙값·90%·0.1/0.2초 이내), 틀어진 줄 중 0.2초 안으로 돌아온 수, 맞는 줄을 바꾸려 한 수,
정렬 실패·낮은 신뢰도 줄 수, 시간.
"""
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from onmal import sync  # noqa: E402
from onmal.asr import SR  # noqa: E402

key, outdir = sys.argv[1], Path(sys.argv[2])
gap = float(sys.argv[3]) if len(sys.argv) > 3 else 2.0
outdir.mkdir(parents=True, exist_ok=True)
CTX = 1.5


def stats(errs):
    a = sorted(abs(x) for x in errs)
    if not a:
        return {}
    return {"med_ms": int(1000 * a[len(a) // 2]), "p90_ms": int(1000 * a[int(len(a) * 0.9) - 1]),
            "within_0.1s_pct": round(100 * sum(x <= 0.1 for x in a) / len(a), 1),
            "within_0.2s_pct": round(100 * sum(x <= 0.2 for x in a) / len(a), 1)}


summary = {"aligner": key, "gap_sec": gap, "langs": {}}
al = sync.ALIGNERS[key]()
for lang, folder in (("en", "en_us"), ("ja", "ja_jp")):
    refs = [json.loads(x) for x in open(ROOT / "cache" / "fleurs" / folder / "ref.jsonl", encoding="utf-8")][:40]
    parts, gt, t = [], [], 0.0
    for r in refs:
        a = sf.read(str(ROOT / "cache" / "fleurs" / folder / "wav" / r["file"]), dtype="float32")[0]
        sp = sync.speech_spans(a)
        gt.append((t + sp[0][0], t + sp[-1][1]) if sp else (t, t + len(a) / SR))
        parts += [a, np.zeros(int(gap * SR), np.float32)]
        t += len(a) / SR + gap
    wav = np.concatenate(parts)
    for mode in ("mixed", "late", "early"):
        rng = random.Random(0)
        segs = []
        for n, (s, e) in enumerate(gt):
            d = {"mixed": (rng.choice((-1, 1)) * rng.uniform(0.3, 1.0) if n % 2 else 0.0), "late": 0.8, "early": -0.8}[mode]
            segs.append({"start": round(max(0.0, s + d), 3), "end": round(e + d, 3), "text": refs[n]["ref"]})
        t0 = time.time()
        props = sync.propose(segs, list(range(len(segs))), wav, lang, al)
        el = time.time() - t0
        se, ee, rows = [], [], []
        exact_changed = fixed = shifted = fail = low = 0
        for n, pr in enumerate(props):
            moved = abs(segs[n]["start"] - gt[n][0]) > 0.01
            shifted += moved
            if not pr["new"]:
                fail += 1
                rows.append({"n": n, "note": pr["note"]})
                continue
            low += pr["conf"] < sync.LOW_CONF
            fin = pr["new"] if pr["change"] else pr["old"]           # 보정 창에서 '바꿈'으로 나온 줄만 바뀜
            se.append(fin[0] - gt[n][0])
            ee.append(fin[1] - gt[n][1])
            if not moved and pr["change"]:
                exact_changed += 1
            if moved and abs(fin[0] - gt[n][0]) <= 0.2:
                fixed += 1
            rows.append({"n": n, "gt": gt[n], "old": pr["old"], "new": pr["new"], "change": pr["change"], "conf": pr["conf"], "note": pr["note"]})
        r = {"start": stats(se), "end": stats(ee), "fail": fail, "low_conf": low, "lines": len(gt), "shifted": shifted,
             "shifted_fixed_0.2s": fixed, "exact_changed": exact_changed, "sec": round(el, 1)}
        summary["langs"][f"{lang}_{mode}"] = r
        print(lang, mode, r, flush=True)
        (outdir / f"sync_{key}_{lang}_{mode}_gap{gap}.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows), encoding="utf-8")
al.close()
(outdir / f"sync_{key}_gap{gap}.summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
