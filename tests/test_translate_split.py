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
