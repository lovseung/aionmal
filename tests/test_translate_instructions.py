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
    assert [s["tr"] for s in segs] == ["Hmm.", "[Oh, don't listen to him.]", "Wow."] and not any(s.get("tr_flag") for s in segs)  # 원문 그대로
    assert [src for src, _ in srv.limits] == ["Oh, don't listen to him."]          # 감탄사 줄은 모델에 보내지 않음
    segs2 = [{"text": "Hmm.", "lang": "en"}]
    translate_segments(FakeServer(), segs2, "ko", opts={"use_glossary": False, "skip_interj": False})      # 끄면 예전처럼 번역
    assert segs2[0]["tr"] == "[Hmm.]"
