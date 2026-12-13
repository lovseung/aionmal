import re

from onmal.asr import split_lines


def _join(segs):
    return re.sub(r"\s+", "", "".join(s["text"] for s in segs))


def test_text_kept_exactly_without_aligner():
    t = "아 씨발, 진짜 짜증나네. 이 개새끼야, 너 미쳤냐? 좆같은 회사 당장 때려치울 거야."
    segs = split_lines(t, None, 10.0, 20.0, "ko")
    assert _join(segs) == re.sub(r"\s+", "", t)        # 글자 하나도 안 바뀜·안 빠짐
    assert len(segs) == 3
    assert segs[0]["start"] == 10.0 and segs[-1]["end"] <= 20.0
    assert all(a["end"] <= b["start"] + 1e-6 for a, b in zip(segs, segs[1:]))


def test_aligner_times_and_pause_split():
    t = "Shut the fuck up you stupid bitch"
    items = [("Shut", 0.0, 0.3), ("the", 0.3, 0.4), ("fuck", 0.4, 0.7), ("up", 0.7, 0.9),
             ("you", 2.5, 2.7), ("stupid", 2.7, 3.0), ("bitch", 3.0, 3.4)]   # 1.6초 쉼
    segs = split_lines(t, items, 0.0, 4.0, "en")
    assert [s["text"] for s in segs] == ["Shut the fuck up", "you stupid bitch"]
    assert segs[0]["start"] == 0.0 and segs[0]["end"] == 0.9
    assert segs[1]["start"] == 2.5 and segs[1]["end"] == 3.4


def test_long_cjk_forced_break_keeps_text():
    t = "技術決定論のほとんどの解釈は二つの一般論を共有しています技術の発展自体が文化的政治的な影響を大きく超えた道をたどっている"
    segs = split_lines(t, None, 0.0, 10.0, "ja")
    assert _join(segs) == t and len(segs) >= 2
    assert all(len(s["text"]) <= 31 for s in segs)
