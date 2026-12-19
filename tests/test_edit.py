import copy
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from onmal import edit  # noqa: E402


def segs():
    return [{"start": 0.0, "end": 2.0, "text": "今日は何をしていたの？", "tr": "오늘 뭐 하고 있었어?", "lang": "ja", "spk": "A"},
            {"start": 2.5, "end": 4.0, "text": "ずっと家にいたよ。", "tr": "계속 집에 있었어.", "lang": "ja", "spk": "B"},
            {"start": 4.5, "end": 8.0, "text": "hello there my friend", "tr": "안녕 친구", "lang": "en", "spk": "B"}]


def test_insert_keeps_order_and_pairs():
    s = segs()
    i = edit.insert_at(s, 1)
    assert i == 1 and s[1]["start"] >= s[0]["end"] and s[1]["end"] <= s[2]["start"]
    assert s[2]["text"] == "ずっと家にいたよ。" and s[2]["tr"] == "계속 집에 있었어."      # 원문·번역 짝 유지


def test_split_and_merge_roundtrip():
    s = segs()
    edit.split_seg(s, 2, text_pos=5, tr_pos=2, t=6.0)
    assert [x["text"] for x in s[2:]] == ["hello", "there my friend"] and [x["tr"] for x in s[2:]] == ["안녕", "친구"]
    assert s[2]["end"] == 6.0 == s[3]["start"]
    edit.merge_segs(s, 2, 3)
    assert s[2]["text"] == "hello there my friend" and s[2]["tr"] == "안녕 친구" and s[2]["end"] == 8.0


def test_merge_dialog_hyphen_only_when_speakers_differ():
    s = segs()
    edit.merge_segs(s, 0, 1)                    # A·B → 원문·번역 모두 '- ' 두 줄(같은 구조)
    assert s[0]["text"] == "- 今日は何をしていたの？\n- ずっと家にいたよ。"
    assert s[0]["tr"] == "- 오늘 뭐 하고 있었어?\n- 계속 집에 있었어."
    t = segs()
    t[1]["spk"] = ""                             # 화자 불확실 → 하이픈 없음
    edit.merge_segs(t, 0, 1)
    assert "-" not in t[0]["text"] and t[0]["text"] == "今日は何をしていたの？ずっと家にいたよ。"
    u = segs()
    edit.merge_segs(u, 1, 2)                    # 같은 화자 B → 하이픈 없음
    assert not u[1]["tr"].startswith("-") and u[1]["spk"] == "B"


def test_shift_fix_gaps_check():
    s = segs()
    edit.shift(s, [1], -0.6)                     # 앞 줄과 겹치게
    assert any("겹침" in m for _, m in edit.check(s))
    assert edit.fix_gaps(s) >= 1 and not any("겹침" in m for _, m in edit.check(s))
    long = [{"start": 0, "end": 1, "text": "x", "tr": "가나다라마바사아자차카타파하가나다라"}]
    assert any("줄 길이" in m for _, m in edit.check(long)) and any("읽기 속도" in m for _, m in edit.check(long))
    assert edit.width("abc 가") == 3.0


def test_find_replace_and_time():
    s = segs()
    assert edit.find(s, "집") == [1] and edit.find(s, "HELLO") == [2] and edit.find(s, "HELLO", case=True) == []
    assert edit.find(s, "friend", where="tr") == [] and edit.find(s, "the", whole=True) == []
    assert edit.replace(s, "친구", "벗", where="tr") == 1 and s[2]["tr"] == "안녕 벗" and s[2]["text"] == "hello there my friend"
    assert edit.at_time(s, 3.0) == 1 and edit.at_time(s, 2.2) == 1 and edit.at_time(s, 99) == 2


def test_project_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        media = Path(d) / "v.mp4"
        media.write_bytes(b"x" * 10)
        data = {"segments": segs(), "lang": "ja", "tgt": "ko", "audio_ops": []}
        edit.save_project(Path(d) / "p", str(media), data)
        assert edit.load_project(Path(d) / "p", str(media)) == data
        media.write_bytes(b"y" * 11)            # 다른 파일이 같은 이름으로 바뀌면 버림
        assert edit.load_project(Path(d) / "p", str(media)) is None


def test_undo_redo_random_stress():
    from PySide6.QtGui import QUndoStack

    class Owner:
        def __init__(self):
            self.files = {"f": {"segments": segs(), "audio_ops": []}}

        def after_edit(self, *_):
            pass

    o, st, rnd = Owner(), QUndoStack(), random.Random(7)
    history = [copy.deepcopy(o.files["f"]["segments"])]
    for step in range(300):
        d = o.files["f"]
        before = edit.snap(d)
        op = rnd.choice(["ins", "del", "split", "merge", "shift", "text"])
        s = d["segments"]
        if op == "ins":
            edit.insert_at(s, rnd.randint(0, len(s)))
        elif op == "del" and len(s) > 1:
            del s[rnd.randrange(len(s))]
        elif op == "split" and s:
            edit.split_seg(s, rnd.randrange(len(s)))
        elif op == "merge" and len(s) > 1:
            i = rnd.randrange(len(s) - 1)
            edit.merge_segs(s, i, i + 1)
        elif op == "shift" and s:
            edit.shift(s, None, rnd.uniform(-0.5, 0.5))
        elif s:
            s[rnd.randrange(len(s))]["tr"] = f"고침{step}"
        st.push(edit.Snap(o, "f", before, edit.snap(d), op))
        history.append(copy.deepcopy(d["segments"]))
        if rnd.random() < 0.2:                   # 가끔 몇 번 되돌렸다가 다시
            k = rnd.randint(1, 5)
            for _ in range(k):
                st.undo()
            for _ in range(k):
                st.redo()
            assert o.files["f"]["segments"] == history[-1]
    for i in range(len(history) - 1, 0, -1):     # 끝까지 되돌리면 단계마다 기록과 같아야 함
        assert o.files["f"]["segments"] == history[i]
        st.undo()
    assert o.files["f"]["segments"] == history[0] == segs()
    st.redo()
    before = edit.snap(o.files["f"])               # 새 편집을 하면 다시 실행 기록이 지워짐
    o.files["f"]["segments"][0]["text"] = "새 편집"
    st.push(edit.Snap(o, "f", before, edit.snap(o.files["f"]), "text"))
    assert not st.canRedo()


def _three():
    return [{"start": 0.0, "end": 2.0}, {"start": 3.0, "end": 5.0}, {"start": 6.0, "end": 8.0}]


def test_fit_timing_no_overlap_and_no_reverse():
    """2026-12-20: 시작·끝·길이를 바꿔도 이웃과 겹치지 않음, 역전 금지, 자리 없으면 거부."""
    import pytest
    from onmal.edit import RULES, fit_timing
    g = RULES["min_gap"]
    s = _three()
    n = fit_timing(s, 1, 3.0, 7.0)                         # 끝을 다음 줄 안으로 → 다음 줄 시작(말 시작)은 그대로, 이 줄 끝을 당김
    assert s[2]["start"] == 6.0 and s[1]["end"] == round(6.0 - g, 3) and n
    s = _three()
    fit_timing(s, 1, 1.0, 5.0)                             # 시작을 앞 줄 안으로 → 앞 줄(2초)이 0.5초 넘게 남으므로 앞 줄 끝을 줄임
    assert s[0]["end"] == round(1.0 - g, 3) and s[1]["start"] == 1.0
    s = _three()
    fit_timing(s, 1, 0.3, 5.0)                             # 앞 줄이 0.5초도 안 남게 되면 이 줄 시작을 앞 줄 끝 뒤로
    assert s[0]["end"] == 2.0 and s[1]["start"] == round(2.0 + g, 3)
    s = _three()
    with pytest.raises(ValueError):
        fit_timing(s, 1, 4.0, 4.0)                         # 역전·0초
    with pytest.raises(ValueError):
        fit_timing(s, 1, 5.0, 3.5)
    t = [{"start": 0.0, "end": 0.3}, {"start": 0.4, "end": 0.5}, {"start": 0.55, "end": 1.0}]
    with pytest.raises(ValueError):
        fit_timing(t, 1, 0.1, 0.9)                         # 앞뒤 줄 사이에 자리가 없음
    assert t[0]["end"] == 0.3                              # 실패하면 이웃도 그대로
    s = _three()
    assert fit_timing(s, 1, 3.5, 4.5) == [] and s[0]["end"] == 2.0 and s[2]["start"] == 6.0   # 겹치지 않으면 이웃 그대로


def test_fit_timing_repeated_edits_never_overlap():
    import random
    from onmal.edit import fit_timing
    rnd = random.Random(7)
    s = [{"start": k * 2.0, "end": k * 2.0 + 1.5} for k in range(20)]
    for _ in range(2000):
        i = rnd.randrange(len(s))
        a = s[i]["start"] + rnd.uniform(-3, 3)
        b = a + rnd.uniform(0.05, 5)
        try:
            fit_timing(s, i, a, b)
        except ValueError:
            pass
        assert all(x["end"] > x["start"] for x in s)
        assert all(s[k]["end"] <= s[k + 1]["start"] for k in range(len(s) - 1))


def test_shift_fit_keeps_block_boundaries():
    from onmal.edit import shift_fit
    s = _three()
    shift_fit(s, [1], 1.5)                                 # 3~5 → 4.5~6.5 는 다음 줄(6.0)과 겹침 → 끝을 당김
    assert s[1]["end"] < s[2]["start"] and s[1]["start"] == 4.5
    s = _three()
    shift_fit(s, None, 1.0)                                # 전체 이동은 서로 간격 그대로
    assert [x["start"] for x in s] == [1.0, 4.0, 7.0]
