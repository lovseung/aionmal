"""번역 지시문 시험(2026-12-16 사용자 신고: '감탄사는 번역하지 말 것' 이 무시됨)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))     # runtime(embeddable)은 PYTHONPATH 를 읽지 않는다
from test_translate_speed import FakeServer  # noqa: E402


def test_user_instructions_override_base_rules():
    from onmal.translate import build_prompt
    p = build_prompt("Hmm.", "ko", [], {"instructions": "감탄사는 번역하지 말 것\n\n반말로"})
    assert "take priority over every other rule" in p and "- 감탄사는 번역하지 말 것\n- 반말로" in p and "output nothing" in p
    assert "USER INSTRUCTIONS" not in build_prompt("Hmm.", "ko", [], {"skip_interj": False})   # 지시문이 없으면 그대로
    assert "translate it together with the sentence" in build_prompt("あっ、そこ", "ko", [], {})    # 기본: 문장 속 감탄사는 함께 번역
    q = build_prompt("あっ、そこ", "ko", [], {"instructions": "반말로"})
    assert q.index("translate it together with the sentence") < q.index("USER INSTRUCTIONS")   # 사용자 지시가 뒤(우선), 감탄사 안내는 사용자 묶음 밖
    assert "translate it together" not in q.split("USER INSTRUCTIONS")[1]


def test_is_interj():
    from onmal.translate import is_interj
    yes = ["Hmm.", "Um.", "Oh.", "Wow.", "Mmm...", "Ahh!", "Oh, oh.", "Huh?", "Uh-huh.", "あっ、あんっ、んっ", "はぁ…はぁ…",
           "うん", "음", "아…", "하아…", "嗯", "啊啊", "Whoa."]
    no = ["Absolutely.", "Oh, don't listen to him.", "Yeah.", "Ok.", "あっ、そこ気持ちいい", "うん、いいよ", "はい", "いい", "아니",
          "嗯，好的", "Ha ha, funny.", "Oh my god", "Ahead.", "Umbrella", "Ohio", ""]
    assert [x for x in yes if not is_interj(x)] == [] and [x for x in no if is_interj(x)] == []


def test_skip_interj_lines_keep_source_without_flag():
    from onmal.translate import translate_segments
    segs = [{"text": t, "lang": "en"} for t in ("Hmm.", "Oh, don't listen to him.", "Wow.")]
    srv = FakeServer()
    translate_segments(srv, segs, "ko", opts={"use_glossary": False, "skip_interj": True})
    assert [s["tr"] for s in segs] == ["", "[Oh, don't listen to him.]", ""] and not any(s.get("tr_flag") for s in segs)  # 번역 칸 비움(2026-12-20)
    assert [src for src, _ in srv.limits] == ["Oh, don't listen to him."]          # 감탄사 줄은 모델에 보내지 않음
    segs2 = [{"text": "Hmm.", "lang": "en"}]
    translate_segments(FakeServer(), segs2, "ko", opts={"use_glossary": False, "skip_interj": False})      # 끄면 예전처럼 번역
    assert segs2[0]["tr"] == "[Hmm.]"


def test_skip_interj_blank_any_source_language():
    """2026-12-20 신고: 영어 음성을 일본어로 인식·중간 번역하면 일본어 감탄사가 번역 칸에 그대로 남음 → 어느 언어든 빈칸, 일반 문장은 그대로 번역."""
    from onmal.translate import translate_segments
    from onmal.subtitle import to_srt
    rows = [("あっ、あんっ", "ja"), ("はぁ…はぁ…", "ja"), ("Oh.", "en"), ("嗯", "zh"), ("음…", "ko"),
            ("あっ、そこ気持ちいい", "ja"), ("Oh, don't stop.", "en"), ("うん、いいよ", "ja")]
    segs = [{"text": t, "lang": l, "start": k * 10, "end": k * 10 + 0.5} for k, (t, l) in enumerate(rows)]
    for tgt in ("ko", "en"):                                       # 중간 번역(일→영) 단계와 최종(→한) 단계 모두
        for s in segs:
            s.pop("tr", None)
        srv = FakeServer()
        translate_segments(srv, segs, tgt, opts={"use_glossary": False, "skip_interj": True})
        assert [s["tr"] for s in segs[:5]] == [""] * 5
        assert all(s["tr"] for s in segs[5:])                       # 감탄사로 시작하는 일반 문장은 빠지지 않음
        assert sorted(src for src, _ in srv.limits) == sorted(t for t, _ in rows[5:])
        assert to_srt(segs, "tr").count("-->") == 3                 # 번역 자막에는 빈칸 줄이 들어가지 않음
    # 중간 번역 결과(영어 감탄사)를 다시 원문으로 쓸 때도 빈칸
    pivot = [{"text": "Ah... ah...", "lang": "en"}, {"text": "Mmm.", "lang": "en"}]
    translate_segments(FakeServer(), pivot, "ko", opts={"use_glossary": False, "skip_interj": True})
    assert [s["tr"] for s in pivot] == ["", ""]


def test_review_does_not_fill_blank_interj():
    from onmal.review import suggestions
    segs = [{"text": "あっ", "tr": ""}, {"text": "そこ", "tr": "거기"}]
    out, _ = suggestions(segs, [0, 1], [{"id": 1, "tr": "아"}, {"id": 2, "tr": "거기야"}])
    assert [g["row"] for g in out] == [1]


def test_translate_only_selected_rows_keeps_others():
    """선택 구간 번역(C단계 7번): 고른 줄이 든 문장만 번역하고 나머지 줄·시간은 그대로."""
    from onmal.translate import translate_segments
    segs = [{"start": 0, "end": 1, "text": "First one.", "lang": "en", "tr": "첫째(직접 고침)", "edited": True},
            {"start": 5, "end": 6, "text": "Second", "lang": "en", "tr": "옛 번역", "tr_raw": "옛", "tr_nat": "옛 번역"},
            {"start": 6.2, "end": 7, "text": "part.", "lang": "en", "tr": "옛"},
            {"start": 20, "end": 21, "text": "Fourth.", "lang": "en", "tr": "넷째"}]
    before = [(s["start"], s["end"], s["text"]) for s in segs]
    seen = []
    srv = FakeServer()
    translate_segments(srv, segs, "ko", opts={"use_glossary": False}, only=[1], progress=lambda d, n: seen.append((d, n)))
    assert [src for src, _ in srv.limits] == ["Second part."]             # 같은 문장의 이어진 줄까지 한 번에
    assert segs[0]["tr"] == "첫째(직접 고침)" and segs[3]["tr"] == "넷째"   # 고르지 않은 줄은 그대로
    assert segs[1]["tr"] != "옛 번역" and segs[1]["tr_raw"] == segs[1]["tr"] and "tr_nat" not in segs[1]   # 새 1차 번역이 AI 최초 번역, 지난 자연화 기록 버림
    assert [(s["start"], s["end"], s["text"]) for s in segs] == before and seen[-1] == (2, 2)


def test_translate_keeps_original_timestamps_and_words():
    """싱크 보정(요청서 10번): 번역·재번역은 시각·원본 시각·단어 시각을 바꾸지 않는다(번역문 길이와 무관)."""
    from onmal.translate import translate_segments
    segs = [{"start": 1.0, "end": 2.0, "text": "Hi.", "lang": "en", "orig": [1.0, 2.0], "words": [["Hi", 1.1, 1.5]]},
            {"start": 3.0, "end": 3.4, "text": "Go.", "lang": "en", "orig": [2.9, 3.4], "words": [["Go", 3.0, 3.3]]}]
    keep = [(s["start"], s["end"], s["orig"], s["words"]) for s in segs]
    for _ in range(2):
        translate_segments(FakeServer(), segs, "ko", opts={"use_glossary": False})
        assert [(s["start"], s["end"], s["orig"], s["words"]) for s in segs] == keep
