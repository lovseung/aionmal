from onmal import subtitle

SEGS = [
    {"start": 0.0, "end": 1.5, "text": "아 씨발, 진짜.", "tr": "Oh fuck, seriously."},
    {"start": 3661.25, "end": 3662.0, "text": "좆같네", "tr": "", "uncertain": True},
]


def test_srt_roundtrip_keeps_text_exactly():
    back = subtitle.parse_srt(subtitle.to_srt(SEGS))
    assert [b["text"] for b in back] == ["아 씨발, 진짜.", "좆같네"]
    assert back[1]["start"] == 3661.25 and back[1]["end"] == 3662.0


def test_translation_and_both():
    assert "Oh fuck, seriously." in subtitle.to_srt(SEGS, "tr")
    assert subtitle.to_srt(SEGS, "tr").count("-->") == 1          # 번역 없는 구간은 빠짐
    assert "아 씨발, 진짜.\nOh fuck, seriously." in subtitle.to_srt(SEGS, "both")


def test_uncertain_mark_only_when_asked():
    assert "[?]" not in subtitle.to_txt(SEGS)
    assert "[?] 좆같네" in subtitle.to_txt(SEGS, mark=True)


def test_vtt_header_and_dot():
    v = subtitle.to_vtt(SEGS)
    assert v.startswith("WEBVTT") and "01:01:01.250 --> 01:01:02.000" in v


def test_merge_dialog_pairs_short_lines():
    from onmal.subtitle import merge_dialog, to_srt
    segs = [{"start": 159.84, "end": 160.5, "text": "응, 여기", "tr": "Yes, here", "spk": "A"},
            {"start": 160.8, "end": 161.315, "text": "그래", "tr": "Okay", "spk": "B"},
            {"start": 170.0, "end": 175.0, "text": "아주 긴 대사라서 두 줄로 합치면 읽기 어려운 문장입니다", "spk": "A"}]
    m = merge_dialog(segs, "text")
    assert len(m) == 2 and m[0]["text"] == "- 응, 여기\n- 그래" and m[0]["end"] == 161.315
    assert m[0]["tr"] == "- Yes, here\n- Okay"                 # 원문·번역 같은 구조
    assert [x["start"] for x in merge_dialog(segs, "tr")] == [x["start"] for x in m]
    assert segs[0]["text"] == "응, 여기"            # 원본은 그대로
    assert "00:02:39,840 --> 00:02:41,315\n- 응, 여기\n- 그래" in to_srt(m)


def test_merge_dialog_needs_known_different_speakers():
    from onmal.subtitle import merge_dialog
    a = {"start": 0.0, "end": 1.0, "text": "응"}
    b = {"start": 1.2, "end": 2.0, "text": "그래"}
    assert len(merge_dialog([{**a, "spk": "A"}, {**b, "spk": "A"}], "text")) == 2       # 같은 화자 → 하이픈 없음
    assert len(merge_dialog([{**a, "spk": "A"}, {**b, "spk": ""}], "text")) == 2        # 불확실 → 하이픈 없음
    assert len(merge_dialog([a, b], "text")) == 2                                        # 화자 정보 없음


def test_diarize_assign_rules():
    from onmal.diarize import assign
    segs = [{"start": 0.0, "end": 2.0}, {"start": 2.0, "end": 4.0}, {"start": 4.0, "end": 6.0}, {"start": 9.0, "end": 10.0}]
    turns = [(0.0, 2.1, 5), (2.1, 4.0, 7), (4.0, 5.0, 5), (5.0, 6.0, 7)]
    assign(segs, turns)
    assert [s["spk"] for s in segs] == ["A", "B", "", ""]     # 처음 나온 순서로 A,B / 두 사람 섞임·말 없음 → 빈 값
