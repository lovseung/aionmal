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
