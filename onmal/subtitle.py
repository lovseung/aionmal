"""자막 저장: SRT / VTT / TXT. 세그먼트 = {'start','end','text','tr'(번역, 없을 수 있음),'uncertain'}.
글자는 절대 바꾸지 않는다(검열·순화 금지). 불확실 구간 표시는 사용자가 켠 경우에만 앞에 붙인다."""
from __future__ import annotations

from pathlib import Path

UNCERTAIN_MARK = "[?] "


def _ts(t: float, sep: str) -> str:
    ms = int(round(max(t, 0) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def _line(seg: dict, field: str, mark: bool) -> str:
    text = (seg.get(field) or "").strip()
    return (UNCERTAIN_MARK if mark and seg.get("uncertain") else "") + text


def _pick(seg: dict, which: str, mark: bool) -> str:
    if which == "both":     # 원문 위, 번역 아래 2줄
        return "\n".join(x for x in (_line(seg, "text", mark), _line(seg, "tr", False)) if x)
    return _line(seg, "tr" if which == "tr" else "text", mark)


def to_srt(segs: list[dict], which: str = "text", mark: bool = False) -> str:
    out = []
    for i, s in enumerate(x for x in segs if _pick(x, which, mark)):
        out.append(f"{i + 1}\n{_ts(s['start'], ',')} --> {_ts(s['end'], ',')}\n{_pick(s, which, mark)}\n")
    return "\n".join(out)


def to_vtt(segs: list[dict], which: str = "text", mark: bool = False) -> str:
    body = [f"{_ts(s['start'], '.')} --> {_ts(s['end'], '.')}\n{_pick(s, which, mark)}\n"
            for s in segs if _pick(s, which, mark)]
    return "WEBVTT\n\n" + "\n".join(body)


def to_txt(segs: list[dict], which: str = "text", mark: bool = False) -> str:
    return "\n".join(p for p in (_pick(s, which, mark) for s in segs) if p) + "\n"


WRITERS = {".srt": to_srt, ".vtt": to_vtt, ".txt": to_txt}


def merge_dialog(segs: list[dict], which: str, max_chars: int = 16, max_gap: float = 1.0, max_len: float = 6.0) -> list[dict]:
    """짧은 대사 두 줄을 한 자막에 '- 대사' 두 줄로 합친다(사용자 예시 SRT 형식). 저장용 사본만 만들고 원본은 건드리지 않는다.
    두 줄 모두 max_chars 글자 이하, 사이 간격 max_gap 초 이하, 합친 길이 max_len 초 이하일 때만 합친다. 'both'(2개 언어)는 합치지 않는다."""
    if which == "both":
        return segs
    field = "tr" if which == "tr" else "text"
    out, i = [], 0
    while i < len(segs):
        a = segs[i]
        b = segs[i + 1] if i + 1 < len(segs) else None
        ta, tb = (a.get(field) or "").strip(), ((b or {}).get(field) or "").strip()
        if (b and ta and tb and len(ta) <= max_chars and len(tb) <= max_chars and "\n" not in ta + tb
                and b["start"] - a["end"] <= max_gap and b["end"] - a["start"] <= max_len):
            out.append({**a, "end": b["end"], field: f"- {ta}\n- {tb}", "uncertain": a.get("uncertain") or b.get("uncertain")})
            i += 2
        else:
            out.append(a)
            i += 1
    return out


def save(segs: list[dict], path: Path, which: str = "text", mark: bool = False, dialog: bool = False) -> Path:
    path = Path(path)
    if dialog:
        segs = merge_dialog(segs, which)
    path.write_text(WRITERS[path.suffix.lower()](segs, which, mark), encoding="utf-8-sig" if path.suffix.lower() == ".srt" else "utf-8")
    return path


def parse_srt(text: str) -> list[dict]:
    """왕복 시험·불러오기용 간단 파서."""
    segs = []
    for block in text.replace("\r\n", "\n").lstrip("﻿").strip().split("\n\n"):
        lines = block.split("\n")
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        a, b = (x.strip() for x in lines[1].split("-->"))

        def sec(t: str) -> float:
            h, m, rest = t.replace(",", ".").split(":")
            return int(h) * 3600 + int(m) * 60 + float(rest)
        segs.append({"start": sec(a), "end": sec(b), "text": "\n".join(lines[2:])})
    return segs
