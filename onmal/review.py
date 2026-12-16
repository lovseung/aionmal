"""AI 문맥 교정(Ver 1.16): 번역문만 다듬는다. 원문·시각·줄 수·순서는 절대 바꾸지 않는다(제안만 만들고 적용은 사용자가 고름).

방식(Subtitle Edit 5.1 AI Review 참고, 설치 모델 실측 2026-12-17):
1) 문맥 정리: 자막 전체(앞부분 최대 300줄)를 읽혀 상황·인물·관계·말투(반말/존댓말)·호칭을 짧게 정리 → 사용자가 확인·수정.
2) 교정: 문장 단위로 묶은 12줄 안팎 묶음 + 앞 4줄·뒤 2줄 읽기 전용 문맥 + 1)의 정리. 고칠 줄만 JSON [{id, ko, reason}] 로 받는다.
3) 검증·후처리: 묶음 밖 번호·빈 번역·같은 번역은 버림, 줄 끝 마침표는 기존 번역 방식(마침표 없음)이면 지움,
   기존 번역이 한 줄인데 줄바꿈을 넣었으면 한 줄로(원문 줄바꿈 따라 하기 방지), 길이가 크게 바뀐 제안은 '확인 필요'로 표시.
교정 모델: 지시를 따르는 LLM(engine 'llm')만. 번역 전용 Hy-MT3 는 실측에서 제안 0개·가짜 문장을 더 덧붙여 제외.
검열·순화 금지(욕설·성적 표현 강도 그대로)는 번역과 같다.
"""
from __future__ import annotations

import json
import re

from .translate import LANG_NAMES, sentence_groups, strip_period

BATCH, PREV, NEXT = 12, 4, 2
GEN = {"temperature": 0.1}            # 교정은 일관성이 중요(기본 0.8 이면 같은 자막도 실행마다 제안이 달라짐, 실측)

SYSTEM = ("You are a professional subtitle editor reviewing machine-translated subtitles (often adult films). "
          "Never censor, soften, or mask profanity or sexual words; keep their strength exactly as in the source.")


def one_line(s: str) -> str:
    return (s or "").replace("\n", " / ")


def context_prompt(segs: list[dict], tgt: str, limit: int = 300) -> str:
    dump = "\n".join(f"{i + 1}. {one_line(s.get('text'))}" for i, s in enumerate(segs[:limit]) if (s.get("text") or "").strip())
    return (f"Below is a subtitle dialogue (source language). In Korean, in at most 8 short bullet lines, describe: the situation, "
            f"each speaker (as far as you can tell) and their relationship, and which speech level each speaker should use in {LANG_NAMES.get(tgt, tgt)} "
            "(for Korean: 반말 or 존댓말) and how they address each other. Write '불분명' when it is not clear. "
            "Do not invent names that are not in the text.\n\n" + dump)


def batches(segs: list[dict], rows: list[int]) -> list[list[int]]:
    """고칠 줄(rows)을 문장 묶음을 깨지 않게 BATCH 줄 안팎으로 나눈다."""
    want = set(rows)
    out, cur = [], []
    for g in sentence_groups(segs):
        g = [i for i in g if i in want]
        if not g:
            continue
        if cur and len(cur) + len(g) > BATCH:
            out.append(cur)
            cur = []
        cur += g
    if cur:
        out.append(cur)
    return out


def review_prompt(segs: list[dict], ids: list[int], notes: str, tgt: str) -> str:
    tname = LANG_NAMES.get(tgt, tgt)
    ctx_ids = sorted(set(range(max(0, ids[0] - PREV), ids[0])) | set(range(ids[-1] + 1, min(len(segs), ids[-1] + 1 + NEXT))))
    ro = [f"#{i + 1} SRC: {one_line(segs[i].get('text'))}\n    TR: {one_line(segs[i].get('tr'))}" for i in ctx_ids if i not in ids]
    cur = [json.dumps({"id": i + 1, **({"speaker": segs[i]["spk"]} if segs[i].get("spk") else {}),   # 화자 분리 결과가 있으면 함께
                       "src": segs[i].get("text") or "", "tr": segs[i].get("tr") or ""}, ensure_ascii=False) for i in ids]
    return ((f"Context notes (confirmed by the user, authoritative):\n{notes.strip()}\n\n" if notes.strip() else "")
            + ("Surrounding lines (read-only, never edit these):\n" + "\n".join(ro) + "\n\n" if ro else "")
            + f"Lines to review (JSON, one per line; tr is the {tname} translation):\n" + "\n".join(cur) + "\n\n"
            f"Review each {tname} line (tr) against its source (src) and the surrounding dialogue. Fix ONLY real problems: mistranslation, "
            "translationese, unnatural word order or particles, wrong pronouns, a sentence split over several lines that no longer connects, "
            "speech level that does not match the speaker (for every line, first work out who is speaking from the source, the "
            "surrounding lines and the context notes; if the notes give that speaker a speech level, e.g. 존댓말, and the tr line uses "
            "the other one, fix the endings; if the notes say 불분명 or do not cover it, do NOT change the speech level), and text that "
            "is NOT in the source (remove such added content). Change pronouns or forms of address only when they contradict the "
            "source or the context notes. "
            "Keep meaning, nuance, emotion, tone and the strength of profanity/sexual words exactly. Never add anything that is not in "
            "the source. Keep interjections that belong to the sentence. Do not copy the source's line breaks; keep the tr line breaks. "
            "Do not add a period at the end of a line. If unsure, leave the line unchanged.\n"
            "Output ONLY a JSON array of the changed lines: [{\"id\": <id>, \"tr\": \"<new translation>\", \"type\": \"meaning|fluency|level|added\", "
            "\"reason\": \"<Korean, at most 25 characters>\"}] where type is meaning = mistranslation fixed, fluency = more natural wording, "
            "level = only the speech level / form of address changed, added = text not in the source removed. "
            "Output [] if nothing needs fixing.")


def parse(out: str) -> list | None:
    """응답에서 JSON 배열을 찾는다. '[' 가 나오는 자리마다 차례로 읽어 보고 처음으로 읽히는 배열(앞뒤 설명·```json 울타리·이유 속 대괄호 무시)."""
    out = out or ""
    dec = json.JSONDecoder()
    for m in re.finditer(r"\[", out):
        try:
            arr, _end = dec.raw_decode(out, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(arr, list) and all(isinstance(x, dict) for x in arr):
            return arr
    return None


def clean(new: str, old: str) -> str:
    """후처리: 기존 번역이 한 줄이면 한 줄로, 기존 번역 끝에 마침표가 없으면 줄마다 끝 마침표를 지운다."""
    new = "\n".join(ln.strip() for ln in new.replace("\r\n", "\n").split("\n") if ln.strip())
    if "\n" not in (old or "").strip():
        new = " ".join(new.split("\n"))
    if not (old or "").rstrip().endswith("."):
        new = "\n".join(strip_period(ln) for ln in new.split("\n"))
    return new.strip()


def suggestions(segs: list[dict], ids: list[int], arr: list) -> tuple[list[dict], list[str]]:
    """모델 응답 → 제안 목록. 묶음 밖 번호·빈 번역·같은 번역은 버린다.
    kind: 'fix' 교정 | 'level' 말투만 바뀜(화자 추정이 틀릴 수 있어 확인) | 'cut' 원문에 없는 내용 삭제 | 'big' 길이 크게 바뀜."""
    out, bad, seen = [], [], set()
    for x in arr:
        try:
            i = int(x["id"]) - 1
            raw = str(x.get("tr", x.get("ko", "")))
        except (KeyError, TypeError, ValueError):
            bad.append(f"형식이 다른 항목: {str(x)[:80]}")
            continue
        if i not in ids or i in seen:
            if i not in ids:
                bad.append(f"고칠 범위 밖 번호 {i + 1}")
            continue
        old = segs[i].get("tr") or ""
        new = clean(raw, old)
        if not new or new == old.strip():
            continue
        seen.add(i)
        ratio = len(new) / max(len(old.strip()), 1)
        typ = str(x.get("type", "")).lower()
        kind = ("cut" if (ratio < 0.4 and old.count("\n") > new.count("\n")) or (typ == "added" and ratio < 0.8) else
                "level" if typ == "level" and 0.5 <= ratio <= 2.5 else          # 짧은 줄은 어미만 바꿔도 길이가 크게 늘어남
                "big" if ratio > 1.6 or ratio < 0.5 else "fix")
        out.append({"row": i, "src": segs[i].get("text") or "", "old": old, "new": new, "reason": str(x.get("reason", ""))[:80], "kind": kind})
    return out, bad


def run(server, segs: list[dict], rows: list[int], notes: str, tgt: str, emit=None, progress=None, cancelled=None) -> list[str]:
    """rows 를 교정해 묶음마다 emit(제안 목록) 을 부른다. 형식이 틀린 응답은 한 번 다시 묻고, 그래도 틀리면 그 묶음은 건너뛴다(기록만)."""
    probs = []
    bs = batches(segs, rows)
    for k, ids in enumerate(bs):
        if cancelled and cancelled():
            break
        arr = None
        for _try in range(2):
            out, reason = server.chat_ex(review_prompt(segs, ids, notes, tgt), 1800)
            arr = parse(out)
            if arr is not None:
                break
        if arr is None:
            probs.append(f"{ids[0] + 1}~{ids[-1] + 1}번: 응답 형식이 맞지 않아 건너뜀({reason}) — 응답 앞부분: {one_line(out)[:160]}")
        else:
            sugg, bad = suggestions(segs, ids, arr)
            probs += [f"{ids[0] + 1}~{ids[-1] + 1}번: {b}" for b in bad]
            if emit and sugg:
                emit(sugg)
        if progress:
            progress(k + 1, len(bs))
    return probs
