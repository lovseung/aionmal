"""WhisperX 방식 글자 시각 채우기 시험(모델을 띄우지 않음)."""
from onmal.asr import char_items


def test_unknown_chars_fill_between_known_neighbors_in_order():
    # '7' 과 '분' 을 정렬 모델이 모름 → 앞 글자 끝(1.0)과 다음 아는 글자 시작(2.0) 사이를 반씩
    out = char_items("약7분후", {0: (0.5, 1.0), 3: (2.0, 2.5)}, 0.0, 3.0)
    assert [c for c, *_ in out] == list("약7분후")
    assert out[1][1:] == (1.0, 1.5) and out[2][1:] == (1.5, 2.0)
    assert all(a <= b for _, a, b in out) and all(out[i][2] <= out[i + 1][1] + 1e-9 for i in range(len(out) - 1))


def test_unknown_tail_uses_segment_end_and_empty_text():
    out = char_items("ab!", {0: (0.0, 0.2)}, 0.0, 1.0)
    assert out[-1][2] == 1.0
    assert char_items("", {}, 0.0, 1.0) == []
