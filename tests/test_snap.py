import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from onmal.asr import SR, snap_to_speech  # noqa: E402


def wav_with(spans, total=5.0):
    rng = np.random.default_rng(0)
    w = rng.normal(0, 0.001, int(total * SR)).astype("float32")        # 약한 잡음
    for a, b in spans:
        t = np.arange(int((b - a) * SR)) / SR
        w[int(a * SR):int(b * SR)] += 0.3 * np.sin(2 * np.pi * 220 * t)
    return w


def test_early_and_late_start_snap_to_onset():
    w = wav_with([(1.0, 2.0), (3.0, 4.0)])
    segs = [{"start": 0.6, "end": 2.4, "text": "a"}, {"start": 3.35, "end": 3.9, "text": "b"}]
    assert snap_to_speech(segs, w) == 2
    assert abs(segs[0]["start"] - 0.95) < 0.03 and abs(segs[0]["end"] - 2.14) < 0.03
    assert abs(segs[1]["start"] - 2.95) < 0.03 and segs[1]["end"] >= 4.1


def test_no_sound_or_empty_text_unchanged():
    w = wav_with([])
    segs = [{"start": 1.0, "end": 2.0, "text": "x"}, {"start": 2.5, "end": 3.0, "text": ""}]
    snap_to_speech(segs, w)
    assert segs == [{"start": 1.0, "end": 2.0, "text": "x"}, {"start": 2.5, "end": 3.0, "text": ""}]


if __name__ == "__main__":
    test_early_and_late_start_snap_to_onset()
    test_no_sound_or_empty_text_unchanged()
    print("싱크 보정 시험 통과")
