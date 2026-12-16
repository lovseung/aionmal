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


def tidy(text: str) -> str:
    """자막 글의 줄바꿈은 그대로 두고 빈 줄과 줄 끝 공백만 뺀다(SRT 는 빈 줄을 자막 끝으로 읽는다)."""
    return "\n".join(ln.rstrip() for ln in (text or "").replace("\r\n", "\n").split("\n") if ln.strip())


def _line(seg: dict, field: str, mark: bool) -> str:
    text = tidy(seg.get(field) or "")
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
    """화자가 바뀌는 짧은 대사 두 줄을 한 자막에 '- 대사' 두 줄로 합친다(넷플릭스 대화 자막). 저장용 사본만 만든다.
    합치는 조건: 두 줄 모두 화자(spk)가 정해져 있고 서로 다름(화자가 불확실하면 합치지 않음), 간격 max_gap 초 이하,
    합친 길이 max_len 초 이하, 원문·번역 각각 한 줄이고 화면 폭 max_chars 이하(라틴 글자·공백은 0.5).
    원문과 번역 조건을 함께 봐서 원문 파일과 번역 파일의 자막 구조(합친 위치)가 같다. 'both'(2개 언어)는 합치지 않는다."""
    if which == "both":
        return segs
    from .edit import width
    field = "tr" if which == "tr" else "text"
    fields = [f for f in ("text", "tr") if any((x.get(f) or "").strip() for x in segs)] or [field]

    def short(a: dict, b: dict, f: str) -> bool:
        ta, tb = (a.get(f) or "").strip(), (b.get(f) or "").strip()
        return bool(ta and tb) and "\n" not in ta + tb and width(ta) <= max_chars and width(tb) <= max_chars

    out, i = [], 0
    while i < len(segs):
        a = segs[i]
        b = segs[i + 1] if i + 1 < len(segs) else None
        if (b and a.get("spk") and b.get("spk") and a["spk"] != b["spk"] and all(short(a, b, f) for f in fields)
                and b["start"] - a["end"] <= max_gap and b["end"] - a["start"] <= max_len):
            m = {**a, "end": b["end"], "spk": "", "uncertain": a.get("uncertain") or b.get("uncertain")}
            for f in fields:
                m[f] = f"- {a[f].strip()}\n- {b[f].strip()}"
            out.append(m)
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
    """SRT·VTT 읽기: 블록마다 '-->' 가 있는 줄을 시각으로, 그 아래 줄들을 글로 본다(번호 줄·WEBVTT 머리·NOTE·STYLE 은 건너뜀).
    시각은 시:분:초 또는 분:초, 소수점은 , 또는 . — VTT 의 시각 뒤 설정(align:start 등)은 무시. 글의 줄바꿈은 그대로."""
    segs = []
    for block in text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff").strip().split("\n\n"):
        lines = block.split("\n")
        k = next((j for j, ln in enumerate(lines[:3]) if "-->" in ln), -1)
        if k < 0:
            continue
        a, b = lines[k].split("-->", 1)

        def sec(t: str) -> float:
            parts = t.strip().split()[0].replace(",", ".").split(":")
            parts = ["0"] * (3 - len(parts)) + parts
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        try:
            st, en = sec(a), sec(b)
        except (ValueError, IndexError):
            continue
        text_lines = [ln for ln in lines[k + 1:] if ln.strip()]
        if text_lines:
            segs.append({"start": st, "end": en, "text": "\n".join(text_lines)})
    return segs


def _odd(text: str) -> int:
    """잘못된 인코딩으로 읽었을 때 흔한 글자 수: 자주 안 쓰는 한글 음절(KS X 1001 2350자 밖)·반각 가타카나."""
    n = 0
    for ch in text:
        if "\uff61" <= ch <= "\uff9f":
            n += 1
        elif "\uac00" <= ch <= "\ud7a3":
            n += len(ch.encode("euc_kr")) != 2              # 2350자 밖 음절은 8바이트 조합으로 바뀜
    return n


def read_file(path) -> list[dict]:
    """자막 파일(SRT/VTT)을 읽는다. 글자 인코딩: UTF-8(BOM 포함)·UTF-16(BOM) 먼저. 아니면 CP949(한국어)·CP932(일본어)로 둘 다 읽어 보고
    깨진 글자가 적은 쪽(두 인코딩은 바이트 범위가 겹쳐 오류 없이 엉뚱하게 읽히므로 순서만으로는 못 가림)."""
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return parse_srt(raw.decode("utf-16"))
    try:
        return parse_srt(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        pass
    texts = []
    for enc in ("cp949", "cp932"):
        try:
            texts.append(raw.decode(enc))
        except UnicodeDecodeError:
            continue
    return parse_srt(min(texts, key=_odd) if texts else raw.decode("utf-8", errors="replace"))
