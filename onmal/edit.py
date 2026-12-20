"""자막 편집 명령 + 되돌리기(Undo/Redo) + 자동 저장.

모든 편집은 apply() 한 곳을 지난다: 편집 전·후 파일 상태(자막 목록 + 오디오 편집 목록)를 통째로 사진 찍어 QUndoStack 에 넣는다.
원문(text)·번역(tr)·화자(spk)가 한 줄(dict) 안에 같이 있으므로 되돌려도 서로 어긋나지 않고, 번호는 목록 순서라 저절로 다시 매겨진다.
shortcut: 편집마다 전체 사본(1,500줄 영화 기준 수 ms·수백 KB). 줄이 수만 개가 되면 바뀐 줄만 담는 방식으로 바꾼다.
순수 함수(insert_at·split_seg·merge_segs·shift·check)는 Qt 없이 시험한다(tests/test_edit.py)."""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path

KEYS = ("segments", "audio_ops")     # 되돌리기 대상

# 한국어 자막 기준(Netflix Korean Timed Text Style Guide): 줄당 16자(영문·공백·문장부호 0.5자), 최대 2줄,
# 성인물 초당 12자(최대 14), 표시 5/6초~7초, 사이 간격 2프레임(24fps ≈ 0.083초). 원문(라틴 문자)은 줄당 42자.
RULES = {"cpl_cjk": 16, "cpl_latin": 42, "lines": 2, "cps": 14.0, "min_dur": 0.833, "max_dur": 7.0, "min_gap": 0.083}
CJK = re.compile(r"[ᄀ-ᇿ぀-ヿ㄰-㆏㐀-鿿가-힯＀-￯]")


# ---------- 순수 함수 ----------
def snap(d: dict) -> dict:
    return {k: copy.deepcopy(d.get(k, [])) for k in KEYS}


def new_seg(start: float, end: float, **kw) -> dict:
    return {"start": round(start, 3), "end": round(max(end, start + 0.1), 3), "text": "", "tr": "", "uncertain": False, "edited": True, **kw}


def insert_at(segs: list[dict], i: int) -> int:
    """i 번째 줄 앞에 새 줄. 앞뒤 줄 사이 빈 시간에 넣고, 빈 시간이 없으면 0.5초 짜리를 만든다(겹침은 검사에서 보임)."""
    i = max(0, min(i, len(segs)))
    prev_end = segs[i - 1]["end"] if i > 0 else 0.0
    nxt = segs[i]["start"] if i < len(segs) else prev_end + 2.0
    end = nxt if nxt - prev_end >= 0.3 else prev_end + 0.5
    segs.insert(i, new_seg(prev_end, min(end, prev_end + 3.0)))
    return i


def split_seg(segs: list[dict], i: int, text_pos: int | None = None, tr_pos: int | None = None, t: float | None = None) -> None:
    """i 번째 줄을 둘로. 시각 t(없으면 글자 비율로) · 원문은 text_pos · 번역은 tr_pos 에서 나눈다(없으면 가운데 띄어쓰기)."""
    s = segs[i]

    def cut(txt: str, pos: int | None) -> tuple[str, str]:
        if pos is None:
            sp = [m.start() for m in re.finditer(r"\s", txt)]
            pos = min(sp, key=lambda p: abs(p - len(txt) / 2)) if sp else len(txt) // 2
        return txt[:pos].strip(), txt[pos:].strip()

    a_t, b_t = cut(s.get("text") or "", text_pos)
    a_r, b_r = cut(s.get("tr") or "", tr_pos)
    if t is None or not (s["start"] < t < s["end"]):
        n = len(s.get("text") or "") or 1
        t = s["start"] + (s["end"] - s["start"]) * max(0.1, min(0.9, len(a_t) / n))
    t = round(t, 3)
    b = {**copy.deepcopy(s), "start": t, "text": b_t, "tr": b_r, "edited": True}
    s.update(end=t, text=a_t, tr=a_r, edited=True)
    if s.get("words"):                                   # 단어 시각은 나눈 시각 기준으로 갈라 가진다
        s["words"], b["words"] = [w for w in s["words"] if w[1] < t], [w for w in s["words"] if w[1] >= t]
    if s.get("orig"):                                    # 원본 시각: 지금 시각이 원본에서 옮겨진 만큼 빼서 나눈 지점을 원본 기준으로
        o0, o1 = s["orig"]
        ot = round(min(max(t - (s["start"] - o0), o0), o1), 3)
        s["orig"], b["orig"] = [o0, ot], [ot, o1]
    segs.insert(i + 1, b)


def merge_segs(segs: list[dict], i: int, j: int) -> None:
    """i..j 줄을 하나로. 화자가 같으면 이어 쓰고, 다르면(둘 다 정해진 경우) '- ' 줄로 나눠 원문·번역 같은 구조를 지킨다."""
    part = segs[i:j + 1]
    spks = [p.get("spk") for p in part]
    dialog = all(spks) and len(set(spks)) > 1
    nospace = (part[0].get("lang") or "") in ("ja", "zh", "th")

    def join(field: str) -> str:
        xs = [(p.get(field) or "").strip() for p in part]
        if dialog:
            return "\n".join("- " + x for x in xs if x)
        return ("" if nospace and field == "text" else " ").join(x for x in xs if x)

    m = {**part[0], "end": part[-1]["end"], "text": join("text"), "tr": join("tr"), "edited": True,
         "uncertain": any(p.get("uncertain") for p in part), "tr_flag": ""}
    if any(p.get("words") for p in part):
        m["words"] = [w for p in part for w in p.get("words") or []]
    if part[0].get("orig") and part[-1].get("orig"):     # 합친 줄의 원본 구간 = 첫 줄 원본 시작 ~ 끝 줄 원본 끝
        m["orig"] = [part[0]["orig"][0], part[-1]["orig"][1]]
    else:
        m.pop("orig", None)
    if not dialog:
        m["spk"] = spks[0] if len(set(spks)) == 1 else ""
    segs[i:j + 1] = [m]


def shift(segs: list[dict], rows: list[int] | None, sec: float) -> None:
    for r in rows if rows is not None else range(len(segs)):
        segs[r]["start"] = round(max(0.0, segs[r]["start"] + sec), 3)
        segs[r]["end"] = round(max(segs[r]["start"] + 0.1, segs[r]["end"] + sec), 3)
        segs[r]["edited"] = True


NEIGHBOR_MIN = 0.5     # 겹침을 풀려고 앞 줄 끝을 줄일 때 앞 줄에 남기는 최소 길이(초)


def _ts(t: float) -> str:
    m, s = divmod(max(t, 0.0), 60)
    return f"{int(m // 60):02d}:{int(m % 60):02d}:{s:06.3f}"


def fit_timing(segs: list[dict], i: int, st: float, en: float, notes: list | None = None, min_gap: float = RULES["min_gap"]) -> list[str]:
    """i 번째 줄을 (st, en) 으로 바꾸되 앞뒤 줄과 겹치지 않게 맞춘다(시간을 바꾸는 모든 편집이 지남). 맞춘 내용을 notes 에 적는다.
    - 끝 ≤ 시작이면 ValueError(역전 금지).
    - 다음 줄과 겹치면: 다음 줄 시작(말 시작)은 그대로 두고 이 줄 끝을 다음 줄 시작 - min_gap 으로 당긴다.
    - 앞 줄과 겹치면: 앞 줄이 NEIGHBOR_MIN 이상 남으면 앞 줄 끝(말이 끝난 뒤 여운)을 줄이고, 아니면 이 줄 시작을 앞 줄 끝 + min_gap 으로 민다.
    - 그래도 0.1초가 안 남으면 ValueError(자리가 없음 — 사용자가 앞뒤 줄을 직접 고침). 원래 겹치지 않으면 앞뒤 줄은 건드리지 않는다."""
    notes = [] if notes is None else notes
    st, en = round(max(0.0, st), 3), round(en, 3)
    if en <= st:
        raise ValueError(f"{i + 1}번 끝({_ts(en)})이 시작({_ts(st)})보다 빠르거나 같습니다")
    if i + 1 < len(segs) and en > segs[i + 1]["start"]:
        en = round(segs[i + 1]["start"] - min_gap, 3)
        notes.append(f"{i + 1}번 끝을 다음 줄 시작 앞 {_ts(en)} 로 당김")
    prev_cut = None
    if i > 0 and st < segs[i - 1]["end"]:
        p = segs[i - 1]
        if round(st - min_gap, 3) - p["start"] >= NEIGHBOR_MIN:
            prev_cut = round(st - min_gap, 3)
        else:
            st = round(p["end"] + min_gap, 3)
            notes.append(f"{i + 1}번 시작을 앞 줄 끝 뒤 {_ts(st)} 로 밂")
    if en - st < 0.1:
        raise ValueError(f"{i + 1}번은 앞뒤 줄 사이에 자리가 없어 겹치지 않게 맞출 수 없습니다. 앞뒤 줄의 시간을 먼저 줄이세요")
    if prev_cut is not None:
        segs[i - 1].update(end=prev_cut, edited=True)
        notes.append(f"{i}번(앞 줄) 끝을 {_ts(prev_cut)} 로 줄임")
    segs[i].update(start=st, end=en, edited=True)
    return notes


def shift_fit(segs: list[dict], rows: list[int] | None, sec: float, notes: list | None = None) -> list[str]:
    """고른 줄들을 sec 초 옮긴 뒤, 옮긴 묶음의 바깥 경계(앞 줄·다음 줄)와 겹치면 fit_timing 으로 맞춘다."""
    notes = [] if notes is None else notes
    rows = list(range(len(segs))) if rows is None else rows
    shift(segs, rows, sec)
    rs = set(rows)
    for r in sorted(rs):
        if (r - 1 >= 0 and r - 1 not in rs) or (r + 1 < len(segs) and r + 1 not in rs):
            fit_timing(segs, r, segs[r]["start"], segs[r]["end"], notes)
    return notes


def fix_gaps(segs: list[dict], min_gap: float = RULES["min_gap"], bridge: float = 0.5) -> int:
    """겹침·너무 좁은 간격을 min_gap 으로 벌리고, bridge 초보다 짧은 틈은 앞 줄을 늘려 메운다(깜박임 방지). 고친 줄 수."""
    n = 0
    for a, b in zip(segs, segs[1:]):
        gap = b["start"] - a["end"]
        if gap < min_gap or gap < bridge:
            new_end = round(max(a["start"] + 0.1, b["start"] - min_gap), 3)
            if new_end != a["end"]:
                a["end"], a["edited"], n = new_end, True, n + 1
    return n


def width(line: str) -> float:
    """줄 길이: 한·중·일 글자 1, 그 밖(영문·공백·문장부호) 0.5 — 한국어 자막 기준의 셈법."""
    return sum(1.0 if CJK.match(c) else 0.5 for c in line)


def check(segs: list[dict], rules: dict | None = None) -> list[tuple[int, str]]:
    """(줄 번호, 문제) 목록. 고치지는 않는다."""
    r = {**RULES, **(rules or {})}
    out = []
    for i, s in enumerate(segs):
        dur = s["end"] - s["start"]
        if dur <= 0:
            out.append((i, "끝이 시작보다 빠름"))
        elif dur < r["min_dur"]:
            out.append((i, f"너무 짧음 {dur:.2f}초"))
        elif dur > r["max_dur"]:
            out.append((i, f"너무 김 {dur:.1f}초"))
        if i + 1 < len(segs):
            g = segs[i + 1]["start"] - s["end"]
            if g < 0:
                out.append((i, f"다음 줄과 {-g:.2f}초 겹침"))
            elif g < r["min_gap"]:
                out.append((i, f"다음 줄과 간격 {g * 1000:.0f}ms"))
        for field, name in (("text", "원문"), ("tr", "번역")):
            txt = (s.get(field) or "").strip()
            if not txt:
                continue
            lines = txt.split("\n")
            cjk = bool(CJK.search(txt))
            lim = r["cpl_cjk"] if cjk else r["cpl_latin"]
            wide = max((width(x) if cjk else len(x)) for x in lines)
            if len(lines) > r["lines"]:
                out.append((i, f"{name} {len(lines)}줄"))
            if wide > lim:
                out.append((i, f"{name} 줄 길이 {wide:g}자(기준 {lim})"))
            if field == "tr" and dur > 0 and cjk and sum(width(x) for x in lines) / dur > r["cps"]:
                out.append((i, f"읽기 속도 초당 {sum(width(x) for x in lines) / dur:.1f}자"))
        if not (s.get("text") or "").strip() and not (s.get("tr") or "").strip():
            out.append((i, "빈 줄"))
    return out


def find(segs: list[dict], q: str, where: str = "both", case: bool = False, whole: bool = False, regex: bool = False) -> list[int]:
    """검색어가 든 줄 번호들. where = text|tr|both."""
    if not q:
        return []
    pat = q if regex else re.escape(q)
    if whole:
        pat = r"(?<!\w)" + pat + r"(?!\w)"
    rx = re.compile(pat, 0 if case else re.IGNORECASE)
    fields = {"text": ("text",), "tr": ("tr",)}.get(where, ("text", "tr"))
    return [i for i, s in enumerate(segs) if any(rx.search(s.get(f) or "") for f in fields)]


def replace(segs: list[dict], q: str, rep: str, where: str = "both", case: bool = False, whole: bool = False,
            regex: bool = False, rows: list[int] | None = None) -> int:
    pat = q if regex else re.escape(q)
    if whole:
        pat = r"(?<!\w)" + pat + r"(?!\w)"
    rx = re.compile(pat, 0 if case else re.IGNORECASE)
    fields = {"text": ("text",), "tr": ("tr",)}.get(where, ("text", "tr"))
    n = 0
    for i in rows if rows is not None else range(len(segs)):
        for f in fields:
            new, k = rx.subn(rep if regex else rep.replace("\\", "\\\\"), segs[i].get(f) or "")
            if k:
                segs[i][f], segs[i]["edited"], n = new, True, n + k
    return n


def at_time(segs: list[dict], t: float) -> int:
    """t 초에 보이는 줄, 없으면 t 다음에 오는 줄(끝이면 마지막 줄)."""
    for i, s in enumerate(segs):
        if s["start"] <= t < s["end"]:
            return i
    nxt = [i for i, s in enumerate(segs) if s["start"] >= t]
    return nxt[0] if nxt else len(segs) - 1


# ---------- 자동 저장 (원본 영상·음성은 절대 건드리지 않고 cache/projects 에만 씀) ----------
def project_file(proj_dir: Path, media: str) -> Path:
    return Path(proj_dir) / (hashlib.sha1(str(Path(media).resolve()).lower().encode("utf-8")).hexdigest()[:16] + ".onmal.json")


def save_project(proj_dir: Path, media: str, d: dict) -> Path:
    p = project_file(proj_dir, media)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = Path(media).stat()
        sig = [st.st_size, int(st.st_mtime)]
    except OSError:
        sig = None
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"source": media, "sig": sig, **d}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)                                  # 쓰다 꺼져도 이전 파일은 남는다
    return p


def load_project(proj_dir: Path, media: str) -> dict | None:
    """저장해 둔 편집 내용. 원본 파일 크기가 바뀌었으면(다른 파일) 버린다."""
    p = project_file(proj_dir, media)
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        st = Path(media).stat()
        if d.get("sig") and d["sig"][0] != st.st_size:
            return None
        d.pop("source", None)
        d.pop("sig", None)
        return d
    except (OSError, ValueError, KeyError, IndexError):
        return None


# ---------- Qt 되돌리기 ----------
try:
    from PySide6.QtGui import QUndoCommand

    class Snap(QUndoCommand):
        """before/after 사진을 바꿔 끼운다. 처음 push 될 때의 redo 는 이미 적용된 상태라 화면만 다시 그린다."""

        def __init__(self, owner, path: str, before: dict, after: dict, text: str, row: int = -1):
            super().__init__(text)
            self.owner, self.path, self.before, self.after, self.row = owner, path, before, after, row

        def _set(self, st: dict):
            d = self.owner.files.get(self.path)
            if d is None:
                return
            for k in KEYS:
                d[k] = copy.deepcopy(st[k])
            self.owner.after_edit(self.path, self.row)

        def undo(self):
            self._set(self.before)

        def redo(self):
            self._set(self.after)
except ImportError:            # 작업 프로세스(worker)는 Qt 없이 순수 함수만 쓸 수 있게
    Snap = None
