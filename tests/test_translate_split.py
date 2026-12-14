import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from onmal.translate import sentence_groups, split_proportional  # noqa: E402


def seg(t, a, b):
    return {"text": t, "start": a, "end": b}


def test_groups_join_split_sentence():
    s = [seg("재입국 충격은 더 오래", 0, 6), seg("지속할 수 있습니다.", 6, 8), seg("다음 문장.", 9, 10)]
    assert sentence_groups(s) == [[0, 1], [2]]


def test_groups_close_on_gap_empty_and_limit():
    s = [seg("말이 끊기고", 0, 1), seg("한참 뒤", 3, 4), seg("", 4, 5), seg("가", 5, 6), seg("나", 6, 7), seg("다", 7, 8), seg("라", 8, 9), seg("마", 9, 10)]
    assert sentence_groups(s) == [[0], [1], [2], [3, 4, 5, 6], [7]]


def test_split_keeps_every_char_space_lang():
    t = "The re-entry shock occurs faster and can last longer and be more intense."
    parts = split_proportional(t, [30, 10], nospace=False)
    assert len(parts) == 2 and all(parts) and " ".join(parts) == t


def test_split_nospace_prefers_punct():
    t = "再入国ショックは早く起こり、より長く続きます。"
    parts = split_proportional(t, [10, 10], nospace=True)
    assert "".join(parts) == t and parts[0].endswith("、")


def test_split_single_and_short():
    assert split_proportional("Fuck.", [5], False) == ["Fuck."]
    assert "".join(split_proportional("Hi", [3, 3, 3], False)) == "Hi"


def test_split_never_leaves_empty_line():
    # 실제 Portable 시험 사례: 3줄 문장, 일본어 번역 끝 '。' 뒤에서 잘라 마지막 줄이 비던 문제
    t = "キルチネル女史は2005年、ブエノスアイレス地方代表団の一員として上院議員選挙運動を始めたときと同じ場所であるアルゼンチーナ劇場で、大統領出馬の意向を明らかにした。"
    parts = split_proportional(t, [40, 39, 4], nospace=True)
    assert "".join(parts) == t and all(parts), parts
    # 띄어 쓰는 언어: 단어 수가 줄 수 이상이면 빈 줄 없음, 적으면 단어를 쪼개지 않고 빈 줄 허용
    parts = split_proportional("She announced her candidacy there.", [40, 39, 4], nospace=False)
    assert " ".join(parts) == "She announced her candidacy there." and all(parts), parts
    parts = split_proportional("Announced it.", [40, 39, 4], nospace=False)
    assert " ".join(p for p in parts if p) == "Announced it." and all(" " not in p or p.count(" ") >= 0 for p in parts)
    assert all(w in ("Announced", "it.") for p in parts for w in p.split()), parts
