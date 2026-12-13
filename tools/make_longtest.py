"""장시간·타임스탬프 시험용 영상 만들기: FLEURS 한국어 40문장 + 검열 시험 한국어 12문장을 1.0초 간격으로 이어 붙여 REPEAT 번 반복,
검은 화면 MP4(H.264+AAC)로 만든다. 각 문장이 시작하는 시각을 offsets.json 에 남긴다(타임스탬프 정확도 비교용).
사용: python tools/make_longtest.py [반복 횟수=4]  → cache/longtest/longtest_ko.mp4"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "cache" / "longtest"
OUT.mkdir(parents=True, exist_ok=True)
REPEAT = int(sys.argv[1]) if len(sys.argv) > 1 else 4
GAP = 1.0
SR = 16000

clips = []
for r in (json.loads(x) for x in open(ROOT / "cache" / "fleurs" / "ko_kr" / "ref.jsonl", encoding="utf-8")):
    clips.append((ROOT / "cache" / "fleurs" / "ko_kr" / "wav" / r["file"], r["ref"]))
un = json.load(open(ROOT / "tests" / "data" / "uncensored_set.json", encoding="utf-8"))["ko"]
clips += [(ROOT / "cache" / "uncensored_wav" / f"{it['id']}.wav", it["text"]) for it in un]

parts, offsets, t = [], [], 0.0
gap = np.zeros(int(GAP * SR), dtype=np.float32)
for rep in range(REPEAT):
    for f, ref in clips:
        w, sr = sf.read(f, dtype="float32")
        if w.ndim > 1:
            w = w.mean(axis=1)
        assert sr == SR, f
        offsets.append({"start": round(t, 3), "end": round(t + len(w) / SR, 3), "ref": ref})
        parts += [w, gap]
        t += len(w) / SR + GAP
wav = OUT / "longtest_ko.wav"
sf.write(wav, np.concatenate(parts), SR)
(OUT / "offsets.json").write_text(json.dumps(offsets, ensure_ascii=False, indent=1), encoding="utf-8")
mp4 = OUT / "longtest_ko.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s=640x360:r=10:d={t:.2f}", "-i", str(wav),
                "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-b:a", "96k", "-shortest", str(mp4)], check=True)
wav.unlink()
print(f"{mp4} {t / 60:.1f}분, 문장 {len(offsets)}개")
