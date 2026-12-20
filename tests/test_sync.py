"""싱크 보정(E단계) 순수 논리 시험 — 모델 없이 가짜 정렬기로."""
import numpy as np

from onmal import edit, sync
from onmal.asr import SR


class FakeAligner:
    """줄 글자 → 미리 정한 실제 말 구간(절대 초)을 조각 기준으로 돌려줌."""
    def __init__(self, truth):
        self.truth, self.calls = truth, []

    def align(self, piece, text, lang):
        self.calls.append(text)
        a, b = self.truth[text]
        lo = self._lo
        return [(text, a - lo, b - lo)]


def run(segs, truth, rows=None):
    wav = np.zeros(int(30 * SR), np.float32)
    fa = FakeAligner(truth)
    spans = [v for v in truth.values()]
    orig = sync.run_align

    def ra(al, jobs, lang, progress=None, cancelled=lambda: False):
        out = []
        for (piece, text), lo in zip(jobs, los):
            al._lo = lo
            out.append(al.align(piece, text, lang))
        return out
    # propose 가 만드는 찾는 범위 시작(lo)을 같은 규칙으로 계산
    rows = list(range(len(segs))) if rows is None else rows
    los = [max(0.0, segs[r]["start"] - sync.CTX, segs[r - 1]["end"] if r > 0 and r - 1 not in rows else 0.0) for r in rows]
    los = [lo for lo, r in zip(los, rows) if (segs[r].get("text") or "").strip()]
    sync.run_align = ra
    try:
        return sync.propose(segs, rows, wav, "en", fa, spans=spans), fa
    finally:
        sync.run_align = orig


def test_shifted_line_gets_proposal_and_exact_line_is_left_alone():
    segs = [{"start": 1.0, "end": 2.0, "text": "a"}, {"start": 5.8, "end": 6.8, "text": "b"}]
    ps, _ = run(segs, {"a": (1.05, 1.9), "b": (5.0, 6.0)})
    assert not ps[0]["change"]                                     # 0.05초 차이 → 이미 맞음
    assert ps[1]["change"] and ps[1]["new"][0] == 5.0 and abs(ps[1]["new"][1] - (6.0 + sync.TAIL)) < 1e-6
    assert ps[1]["conf"] >= sync.LOW_CONF


def test_empty_text_is_not_aligned_and_text_never_changes():
    segs = [{"start": 1.0, "end": 2.0, "text": "", "tr": "아"}, {"start": 3.0, "end": 4.0, "text": "c", "tr": "씨"}]
    before = [dict(s) for s in segs]
    ps, fa = run(segs, {"c": (3.5, 4.2)})
    assert fa.calls == ["c"] and ps[0]["note"] == "원문이 비어 있음" and ps[0]["new"] is None
    assert segs == before                                          # propose 는 자막을 바꾸지 않음


def test_low_confidence_when_length_changes_a_lot():
    segs = [{"start": 1.0, "end": 4.0, "text": "d"}]
    ps, _ = run(segs, {"d": (1.6, 2.0)})
    assert ps[0]["conf"] < sync.LOW_CONF and "길이" in ps[0]["note"]


def test_split_and_merge_keep_original_time_and_words():
    segs = [{"start": 10.5, "end": 12.5, "text": "one two", "tr": "하나 둘", "orig": [10.0, 12.0],
             "words": [["one", 10.6, 11.0], ["two", 11.8, 12.3]]}]
    edit.split_seg(segs, 0, 3, 2, 11.5)
    assert segs[0]["orig"] == [10.0, 11.0] and segs[1]["orig"] == [11.0, 12.0]   # 0.5초 옮겨진 만큼 빼서 원본 기준
    assert segs[0]["words"] == [["one", 10.6, 11.0]] and segs[1]["words"] == [["two", 11.8, 12.3]]
    edit.merge_segs(segs, 0, 1)
    assert segs[0]["orig"] == [10.0, 12.0] and len(segs[0]["words"]) == 2


def test_long_translation_split_point_uses_biggest_pause():
    s = {"start": 0.0, "end": 4.0, "text": "I went home and then I slept well",
         "tr": "나는 집에 갔고 그다음에 아주 푹 잘 잤다 정말로 오래오래", "lang": "en"}
    words = [["I", 0.0, 0.2], ["went", 0.25, 0.5], ["home", 0.55, 0.9], ["and", 1.0, 1.2],
             ["then", 2.2, 2.5], ["I", 2.55, 2.6], ["slept", 2.7, 3.1], ["well", 3.2, 3.6]]
    sp = sync.split_point(s, words)
    assert sp and s["text"][:sp["text_pos"]].strip() == "I went home and" and 1.2 <= sp["t"] <= 2.2
    a, b = sync.split_tr_fallback(s["tr"], sp["frac"])
    assert (a + " " + b).split() == s["tr"].split() and a and b    # 번역 글자는 하나도 바꾸지 않음


def test_needs_split_rule():
    assert sync.needs_split({"start": 0, "end": 1.0, "tr": "가" * 20})
    assert not sync.needs_split({"start": 0, "end": 3.0, "tr": "가나다라"})


def test_split_point_never_inside_brackets():
    s = {"start": 0.0, "end": 6.0, "text": "危機管理室（EMO）によると", "tr": "가" * 60, "lang": "ja"}
    words = [[c, i * 0.4, i * 0.4 + 0.3] for i, c in enumerate("危機管理室EMOによると")]
    words[5][1] += 1.0                                              # '（' 뒤(E 앞)에 가장 긴 쉼을 일부러 둠
    sp = sync.split_point(s, words)
    assert sp is None or (s["text"][:sp["text_pos"]][-1] != "（" and s["text"][sp["text_pos"]] not in "）")
