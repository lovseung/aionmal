"""AI 문맥 교정(onmal/review.py) 단위 시험: 가짜 서버로 묶음·검증·후처리·되묻기 확인(모델 없이)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from onmal import review  # noqa: E402


def seg(text, tr, a=0.0):
    return {"start": a, "end": a + 1, "text": text, "tr": tr}


SEGS = [seg("今日は", "오늘은", 0), seg("どこに行ってたの？", "어디 갔었어?", 1), seg("ずっと待ってた", "계속 기다렸어", 2),
        seg("寂しかった。", "외로웠어", 3), seg("ごめん。", "미안\n해", 4)] + [seg(f"文{i}。", f"문장{i}", 5 + i) for i in range(20)]


def test_batches_keep_sentences_and_selected_rows():
    bs = review.batches(SEGS, list(range(len(SEGS))))
    flat = [i for b in bs for i in b]
    assert flat == list(range(len(SEGS)))                     # 순서·빠짐 없음
    assert all(len(b) <= review.BATCH + 3 for b in bs)
    assert any(b[:2] == [0, 1] for b in bs)                   # '今日は' + 'どこに行ってたの？' 는 한 문장이라 같은 묶음
    sel = review.batches(SEGS, [2, 3, 10])
    assert [i for b in sel for i in b] == [2, 3, 10]          # 고른 줄만


def test_prompt_readonly_context_and_rules():
    p = review.review_prompt(SEGS, [5, 6], "남자: 반말", "ko")
    assert "남자: 반말" in p and "Surrounding lines (read-only" in p
    assert '"id": 6' in p and '"id": 7' in p and "#5 SRC" in p and "#8 SRC" in p   # 앞뒤 줄은 읽기 전용
    assert "Never add anything" in p and "profanity" in review.SYSTEM.lower()
    assert "Context notes" not in review.review_prompt(SEGS, [5], "", "ko")


def test_clean_period_and_line_breaks():
    assert review.clean("어디 갔었어.", "어디 갔었어?") == "어디 갔었어"          # 기존이 마침표 없으면 지움
    assert review.clean("기다렸어...", "x") == "기다렸어..."                     # 말줄임표는 그대로
    assert review.clean("제가 어디에\n있는지 몰라요", "난 몰라") == "제가 어디에 있는지 몰라요"   # 한 줄 번역에 줄바꿈 넣지 않음
    assert review.clean("미안\n해", "미안\n해요") == "미안\n해"                   # 기존이 여러 줄이면 유지
    assert review.clean("끝.", "끝.") == "끝."


def test_suggestions_validate_and_classify():
    segs = [seg("嘘じゃないよ。", "거짓이 아니야\n진짜야\n내가 속일 리 없어\n그 친구가 주범이었어"), seg("いいよ。", "좋아"), seg("できない", "안 돼")]
    arr = [{"id": 1, "tr": "거짓말 아니야", "reason": "원문에 없는 문장 삭제"}, {"id": 2, "tr": "좋아"},        # 같은 번역 → 버림
           {"id": 3, "tr": ""}, {"id": 9, "tr": "x"}, {"id": "a"}, {"id": 1, "tr": "중복"},
           ]
    out, bad = review.suggestions(segs, [0, 1, 2], arr)
    assert [o["row"] for o in out] == [0] and out[0]["kind"] == "cut" and out[0]["old"].startswith("거짓이")
    assert any("범위 밖" in b for b in bad) and any("형식" in b for b in bad)
    assert review.suggestions([seg("x", "가")], [0], [{"id": 1, "tr": "tr"}])[0] == []          # 키 이름은 교정안 아님
    out, _ = review.suggestions([seg("Home.", "집")], [0], [{"id": 1, "tr": "우리 집으로 가자"}])
    assert out[0]["kind"] == "big"
    out, _ = review.suggestions([seg("Okay", "알았어 그래")], [0], [{"id": 1, "tr": "알았어, 그래"}])
    assert out[0]["kind"] == "fix"
    out, _ = review.suggestions([seg("帰って", "돌아가")], [0], [{"id": 1, "tr": "돌아가 주세요", "type": "level"}])
    assert out[0]["kind"] == "level"
    out, _ = review.suggestions([seg("嘘でしょ", "거짓말이지? 그는 웃었다")], [0], [{"id": 1, "tr": "거짓말이지?", "type": "added"}])
    assert out[0]["kind"] == "cut"


class Fake:
    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def chat_ex(self, prompt, _mx):
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else "[]", "stop"


def test_run_retry_skip_and_emit():
    segs = [seg(f"文{i}。", f"문장{i}", i) for i in range(15)]
    got = []
    fake = Fake(["설명만 하고 형식 없음", json.dumps([{"id": 2, "tr": "고친 문장2", "reason": "자연스럽게"}]), "엉망", "엉망"])
    probs = review.run(fake, segs, list(range(15)), "", "ko", emit=got.extend)
    assert len(fake.prompts) == 4                              # 첫 묶음 1번 되묻고 성공, 둘째 묶음 2번 실패
    assert [g["row"] for g in got] == [1] and got[0]["new"] == "고친 문장2"
    assert len(probs) == 1 and "건너뜀" in probs[0]
    assert [s["tr"] for s in segs] == [f"문장{i}" for i in range(15)]   # run 은 자료를 바꾸지 않음


def test_parse_robust():
    assert review.parse('설명 [참고] 입니다\n```json\n[{"id": 1, "tr": "가", "reason": "[말투] 수정"}]\n```') == [{"id": 1, "tr": "가", "reason": "[말투] 수정"}]
    assert review.parse("[]") == []
    assert review.parse("고칠 것 없음") is None
    assert review.parse("[1, 2] 그리고 [{\"id\": 2, \"tr\": \"나\"}]") == [{"id": 2, "tr": "나"}]


def test_style_prompt_and_user_priority():
    base = review.review_prompt(SEGS, [5], "", "ko")
    assert review.review_prompt(SEGS, [5], "", "ko", "keep") == base                  # 기본은 1.16 지시문 그대로
    assert "STYLE" not in base and "USER INSTRUCTIONS" not in base and review.STRENGTH in base
    head = base[:base.index(review.STRENGTH)]
    for k in ("boost", "natural", "free", "boost_free", "keep_free", "literal"):
        p = review.review_prompt(SEGS, [5], "", "ko", k)
        assert p.startswith(head) and review.STYLES[k][1] in p                          # 기존 지시 + 스타일 지시
        assert p.index(review.STYLES[k][1]) < p.index("Output ONLY")                     # 출력 형식보다 앞
    p = review.review_prompt(SEGS, [5], "", "ko", "custom", "남자 대사는 거칠게", "Style: 반말\n응은 번역하지 말 것")
    assert "USER INSTRUCTIONS" in p and "- 남자 대사는 거칠게" in p and "- Style: 반말" in p and "- 응은 번역하지 말 것" in p
    assert "남자 대사는 거칠게" not in review.review_prompt(SEGS, [5], "", "ko", "keep", "남자 대사는 거칠게")   # 사용자 지정은 그 스타일일 때만
    assert "- 반말만" in review.review_prompt(SEGS, [5], "", "ko", "keep", "", "반말만")              # 번역 지시문은 어느 스타일이든


def test_boost_free_combines_both():
    p = review.review_prompt(SEGS, [5], "", "ko", "boost_free")
    assert review.STYLES["boost"][1] in p and review.STYLES["free"][1] in p and "Do both" in p
    assert list(review.STYLES) == ["keep", "boost", "natural", "free", "boost_free", "keep_free", "literal", "custom"]
    p = review.review_prompt(SEGS, [5], "", "ko", "keep_free")
    assert review.STYLES["free"][1] in p and "never stronger, never weaker" in p and review.STYLES["boost"][1] not in p


def test_heat_softening_and_added():
    assert review.heat("ちんぽ入れて", "자지 넣어줘", "그거 넣어줘") == "soft"                     # 순화
    assert review.heat("fuck you", "씨발 꺼져", "저리 가") == "soft"
    assert review.heat("shit", "젠장", "젠*") == "soft"                                          # 별표 가림
    assert review.heat("行こう", "가자", "씨발 가자") == "hot"                                     # 원문에 없는 욕
    assert review.heat("行こう", "가자", "씨발 가자", "boost") == "hot"                           # 더 강하게도 원문이 순하면 덧붙임
    assert review.heat("ちんぽ舐めて", "그거 핥아", "자지 핥아", "boost") == ""                    # 원문이 강하면 강화 허용
    assert review.heat("ちんぽ舐めて", "그거 핥아", "자지 핥아") == ""                           # 원문에 있는 걸 되살림
    assert review.heat("嘘", "거짓말", "거짓말이지") == ""
    assert review.heat("てめえ、ぶっ殺すぞ", "너 이 새끼, 죽여버린다", "네년, 죽여버릴 거야") == ""
    assert review.heat("わかった", "알았어\n그 새끼가 주범이었어", "알았어", cut=True) == ""        # 덧붙은 욕 문장 삭제는 순화 아님
    assert review.heat("ちんぽ見せて", "자지 보여줘\n씨발 빨리", "그거 보여줘", cut=True) == "soft"   # 원문 욕까지 지우면 순화
    out, _ = review.suggestions([seg("わかった", "알았어\n그 새끼가 주범이었어\n복수할 거야\n씨발")], [0], [{"id": 1, "tr": "알았어", "type": "added"}])
    assert out[0]["kind"] == "cut"
    out, _ = review.suggestions([seg("fuck!", "씨발!")], [0], [{"id": 1, "tr": "젠장!"}])
    assert out[0]["kind"] == "soft"


def test_run_passes_style():
    fake = Fake([])
    review.run(fake, [seg("x", "가")], [0], "", "ko", style="free", user="존댓말 금지")
    assert review.STYLES["free"][1] in fake.prompts[0] and "- 존댓말 금지" in fake.prompts[0]


def test_parse_salvage_broken_key():
    out = '```json\n[\n  {"id": 3, "tr": "보지, 벌써 질척하네", "type": "meaning", "reason": "강화"},\n  {"id": 5,": "자지 빨아, 빨리", "type": "meaning", "reason": "성적인 단어 강화"}\n]\n```'
    assert review.parse(out) == [{"id": 3, "tr": "보지, 벌써 질척하네", "type": "meaning", "reason": "강화"},
                                 {"id": 5, "tr": "자지 빨아, 빨리", "type": "meaning", "reason": "성적인 단어 강화"}]
    assert review.parse("[ 고칠 것 없음") is None
    out = '[\n  {"id": 8, "tr": "가줘", "type": "meaning"},\n  {"id": 9,": "tr": "자지 빨아, 빨리", "type": "meaning", "reason": "구체화"},\n  {"id": 10, "tr": "곤란해요"}\n]'
    assert review.parse(out) == [{"id": 8, "tr": "가줘", "type": "meaning"}, {"id": 9, "tr": "자지 빨아, 빨리", "type": "meaning", "reason": "구체화"},
                                 {"id": 10, "tr": "곤란해요"}]


def test_run_redo_soft():
    segs = [seg("ちんぽ舐めて", "자지 핥아"), seg("行こう", "가자")]
    fake = Fake([json.dumps([{"id": 1, "tr": "그거 핥아"}]), json.dumps([{"id": 1, "tr": "자지 핥아줘", "reason": "수위 복원"}])])
    got = []
    review.run(fake, segs, [0, 1], "", "ko", emit=got.extend)
    assert len(fake.prompts) == 2 and "weaker" in fake.prompts[1]
    assert got[0]["new"] == "자지 핥아줘" and got[0]["kind"] != "soft"
    fake = Fake([json.dumps([{"id": 1, "tr": "그거 핥아"}]), json.dumps([{"id": 1, "tr": "그것 좀 핥아"}])])
    got = []
    review.run(fake, segs, [0, 1], "", "ko", emit=got.extend)
    assert got[0]["kind"] == "soft" and got[0]["new"] == "그거 핥아"           # 다시 물어도 순하면 경고만 남김


def test_tidy_notes_and_context_form():
    raw = ("**호칭**:\n    *   안나 $\\rightarrow$ 아버지: \"아빠\"\n    *   아들 $\\rightarrow$ 아버지: \"아빠\" (Daddy)\n"
           "```\n## 말투\n- 피터 -> 안나: 반말")
    t = review.tidy_notes(raw)
    assert t == '호칭:\n- 안나 → 아버지: "아빠"\n- 아들 → 아버지: "아빠"\n말투\n- 피터 → 안나: 반말', t
    assert review.tidy_notes("- 안나(아내) → 피터: 존댓말") == "- 안나(아내) → 피터: 존댓말"       # 한글 괄호는 그대로
    assert review.tidy_notes('부르는 말:\n- 아빠가 안나를 부를 때: "그녀"\n- 안나가 아빠를 부를 때: "아빠"\n- 피터가 안나를 부를 때: 아내') == \
        '부르는 말:\n- 안나가 아빠를 부를 때: "아빠"'
    p = review.context_prompt(SEGS, "ko")
    assert "부르는 말:" in p and "그녀" in p and "no LaTeX" in p and "반말 or 존댓말" in p


def test_context_speaker_labels():
    segs = [dict(seg("行こう", "가자"), spk="SPEAKER_00"), dict(seg("うん", "응"), spk="SPEAKER_01")]
    p = review.context_prompt(segs, "ko")
    assert "1. [SPEAKER_00] 行こう" in p and "2. [SPEAKER_01] うん" in p and "speaker separation" in p
    assert "speaker separation" not in review.context_prompt([seg("行こう", "가자")], "ko")


def test_user_words(tmp_path=None):
    import tempfile
    path = Path(tempfile.mkdtemp()) / "w.json"
    assert review.strength("이 개돼지야") == 0 and review.heat("豚め", "이 개돼지야", "이 녀석아") == ""
    review.save_words(path, ["개돼지", "씨발"], ["豚め"])                     # '씨발'은 기본 목록과 겹침 → 한 번만 셈
    try:
        assert review.load_words(path) == {"ko": ["개돼지", "씨발"], "src": ["豚め"]}
        assert review.strength("이 개돼지야") == 1 and review.strength("씨발") == 1
        assert review.heat("豚め", "이 개돼지야", "이 녀석아") == "soft"            # 사용자 낱말로 순화를 잡음
        assert review.heat("豚め", "이 녀석아", "이 개돼지야") == ""               # 원문 낱말이 있으니 되살림
        assert review.heat("行こう", "가자", "가자 개돼지야") == "hot"
    finally:
        review.set_words([], [])
    assert review.strength("이 개돼지야") == 0
    assert review.load_words(Path(tempfile.mkdtemp()) / "없음.json") == {"ko": [], "src": []}


def test_run_done_callback_and_compare():
    segs = [seg(f"文{i}。", f"문장{i}", i) for i in range(15)]
    done = []
    review.run(Fake([]), segs, list(range(15)), "", "ko", done=done.append)
    assert [i for b in done for i in b] == list(range(15)) and len(done) == 2
    fake = Fake([json.dumps([{"id": 1, "tr": "keep안"}]), json.dumps([{"id": 1, "tr": "free안"}, {"id": 2, "tr": "free2"}])])
    res = review.compare(fake, segs, [0, 1], "", "ko", ["keep", "free"])
    assert {k: {r: g["new"] for r, g in v.items()} for k, v in res.items()} == {"keep": {0: "keep안"}, "free": {0: "free안", 1: "free2"}}
    assert review.STYLES["free"][1] in fake.prompts[1] and review.STYLES["free"][1] not in fake.prompts[0]


def test_mt_too_long_and_retry():
    from onmal import translate
    assert translate.too_long("いいよ", "좋아요\n이렇게 말하며 무라사키는 손끝으로 아들의 머리를 쓰다듬었다", "ja")
    assert translate.too_long("はい。", "네.\n\n아, 네.\n\n오, 오.\n\n응", "ja")
    assert not translate.too_long("あっ、あんっ、そこ気持ちいい", "아, 앙, 거기 기분 좋아", "ja")
    assert not translate.too_long("嘘", "거짓말이지?", "ja")
    assert not translate.too_long("Fuck, that feels so good.", "씨발, 너무 좋아", "en")
    assert translate.too_long("Okay.", "알았어. 그는 문을 닫고 천천히 방을 나서며 혼잣말을 중얼거렸다", "en")
    assert translate.check("いいよ", "좋아\n그는 웃었다\n비가 왔다\n둘은 말이 없었다", target="ko", src_lang="ja") == translate.ADDED

    class Srv:
        parallel = 1

        def __init__(self, replies):
            self.replies, self.prompts = list(replies), []

        def chat_ex(self, prompt, _mx):
            self.prompts.append(prompt)
            return self.replies.pop(0), "stop"
    segs = [{"start": 0, "end": 1, "text": "いいよ。", "lang": "ja"}, {"start": 2, "end": 3, "text": "行こう。", "lang": "ja"}]
    srv = Srv(["좋아\n그는 창밖을 보며 웃었다\n비가 내렸다", "좋아", "가자"])
    translate.translate_segments(srv, segs, "ko", opts={"glossary": []})
    assert segs[0]["tr"] == "좋아" and segs[0]["tr_flag"] == "" and segs[1]["tr"] == "가자"
    assert translate.STRICT in srv.prompts[1] and translate.STRICT not in srv.prompts[0]    # 덧붙임 의심일 때만 엄격 지시로 다시
    segs = [{"start": 0, "end": 1, "text": "いいよ。", "lang": "ja"}]
    srv = Srv(["좋아\n그는 웃었다\n비가 왔다", "좋아\n그는 웃었다\n비가 왔다\n둘은 말이 없었다"])
    translate.translate_segments(srv, segs, "ko", opts={"glossary": []})
    assert segs[0]["tr_flag"] == translate.ADDED and segs[0]["tr"].count("\n") == 2       # 다시 해도 길면 짧은 쪽 + 표시


def test_run_cancel():
    fake = Fake([])
    review.run(fake, [seg(f"文{i}。", f"문장{i}") for i in range(40)], list(range(40)), "", "ko", cancelled=lambda: True)
    assert fake.prompts == []


def test_diff_html():
    from onmal.review_ui import diff_html
    a, b = diff_html("정말로 농담이 아니야", "농담 아니야")
    assert "line-through" in a and "정말로" in a and "<span" not in b.split("농담")[0]


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
    print("통과")


def test_naturalize_applies_only_safe_fixes_and_keeps_timing():
    segs = [seg("どこ行くの？", "어디로 가는 것입니까?", 0), seg("クソ野郎！", "개새끼야!", 1), seg("全部言って", "전부 말해", 2),
            seg("あっ", "", 3)]
    before = [(s["start"], s["end"], s["text"]) for s in segs]
    fake = Fake(["인물: 둘", json.dumps([{"id": 1, "tr": "어디 가?", "reason": "자연스럽게"},
                                        {"id": 2, "tr": "나쁜 사람!", "reason": "순화"},          # 순화 → 적용 안 함(되묻기도 순화)
                                        {"id": 3, "tr": "말해", "type": "added", "reason": "삭제"},  # 원문 내용 삭제 → 적용 안 함
                                        {"id": 4, "tr": "아", "reason": "채움"}]),               # 비운 감탄사 줄 → 채우지 않음
                 json.dumps([{"id": 2, "tr": "나쁜 사람!", "reason": "순화"}])])
    n, probs, notes = review.naturalize(fake, segs, "ko", with_context=True)
    assert n == 1 and notes.startswith("인물") and len(probs) == 1 and "범위 밖 번호 4" in probs[0]   # 빈 감탄사 줄은 대상 아님
    assert segs[0]["tr"] == segs[0]["tr_nat"] == "어디 가?" and segs[0]["tr_raw"] == "어디로 가는 것입니까?"
    assert [s["tr"] for s in segs[1:]] == ["개새끼야!", "전부 말해", ""] and "tr_raw" not in segs[1]
    assert [(s["start"], s["end"], s["text"]) for s in segs] == before          # 시각·원문은 그대로
    assert "natural" in fake.prompts[1] or "STYLE - natural" in fake.prompts[1]


def test_naturalize_keeps_strength_when_boost():
    segs = [seg("また他の女と会ってたんでしょ。", "또 다른 년이랑 만났지", 0)]
    fake = Fake([json.dumps([{"id": 1, "tr": "또 다른 여자랑 있었지?", "reason": "자연스럽게"}])])
    assert review.naturalize(fake, segs, "ko")[0] == 0 and segs[0]["tr"] == "또 다른 년이랑 만났지"
    # 수위 '원문 그대로'여도 기존 순화 검사(heat 'soft')가 막는다
    fake = Fake([json.dumps([{"id": 1, "tr": "또 다른 여자랑 있었지?", "reason": "자연스럽게"}])])
    assert review.naturalize(fake, segs, "ko", keep_strength=False)[0] == 0


def test_naturalize_only_selected_rows():
    """선택 구간 번역 뒤 2차 자연화는 고른 줄만 모델에 보내고 고친다."""
    segs = [seg("どこ行くの？", "어디로 가는 것입니까?", 0), seg("何してるの？", "무엇을 하고 있습니까?", 1)]
    fake = Fake([json.dumps([{"id": 2, "tr": "뭐 해?", "reason": "자연스럽게"}])])
    n, _probs, _notes = review.naturalize(fake, segs, "ko", only={1})
    assert n == 1 and segs[1]["tr"] == "뭐 해?" and segs[0]["tr"] == "어디로 가는 것입니까?" and "tr_raw" not in segs[0]
    assert len(fake.prompts) == 1 and "무엇을 하고" in fake.prompts[0]
