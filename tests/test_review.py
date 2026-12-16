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
