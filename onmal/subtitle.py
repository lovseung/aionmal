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


def save(segs: list[dict], path: Path, which: str = "text", mark: bool = False) -> Path:
    path = Path(path)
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
