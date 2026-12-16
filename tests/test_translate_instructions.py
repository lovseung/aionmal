"""번역 지시문 시험(2026-12-16 사용자 신고: '감탄사는 번역하지 말 것' 이 무시됨)."""


def test_user_instructions_override_base_rules():
    from onmal.translate import build_prompt
    p = build_prompt("Hmm.", "ko", [], {"instructions": "감탄사는 번역하지 말 것\n\n반말로"})
    assert "override every other rule" in p and "- 감탄사는 번역하지 말 것\n- 반말로" in p and "output nothing" in p
    assert "USER INSTRUCTIONS" not in build_prompt("Hmm.", "ko", [], {})          # 지시문이 없으면 그대로(프로그램이 따로 넣는 지시 없음)


def test_user_instruction_empty_reply_not_flagged():
    from onmal.translate import check
    assert check("Hmm.", "", allow_empty=True) == "" and check("Hmm.", "") == "빈 번역"
