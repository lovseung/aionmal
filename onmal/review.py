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

from .translate import LANG_NAMES, is_interj, sentence_groups, strip_period

BATCH, PREV, NEXT = 12, 4, 2
GEN = {"temperature": 0.1}            # 교정은 일관성이 중요(기본 0.8 이면 같은 자막도 실행마다 제안이 달라짐, 실측)

# 교정 스타일(Ver 1.17). 'keep' 은 1.16 지시문 그대로(덧붙이는 글 없음). 나머지는 1.16 지시 뒤에 스타일 지시를 붙인다.
STYLES = {
    "keep": ("원문 수위 유지", ""),
    "boost": ("더 강하게", "STYLE - stronger: besides real problems, also rewrite lines whose tr sounds weaker, tamer or more polite than "
              "the source: make them more direct, blunt and intense (more vivid, explicit, vulgar native wording in sexual, crude or "
              "violent lines), keeping the source's meaning, situation and speaker. Do not invent events, insults or acts that are "
              "not in the source, and do not add profanity to lines whose source is neutral."),
    "natural": ("순화 없이 자연스럽게", "STYLE - natural, uncensored: besides real problems, also rephrase stiff or bookish lines into natural, "
                "casual spoken Korean dialogue a native speaker would really say in that scene. Every swear word, insult and "
                "explicit sexual word must stay in, at the same strength."),
    "free": ("의역 추가", "STYLE - free adaptation: do not stick to literal wording. Freely restructure lines so they convey the meaning, "
             "intent and situation naturally as subtitle dialogue (you may reorder or reword whole sentences). Keep every piece of "
             "information and the same intensity; do not add new information."),
    # 사용자 요청(2026-12-17): '더 강하게'와 '의역 추가'를 합친 스타일. 두 지시를 그대로 이어 붙인다(따로 쓰는 두 스타일은 그대로).
    "boost_free": ("더 강하게 + 의역 추가", ""),
    "keep_free": ("원문 수위 유지 + 의역 추가", ""),
    "literal": ("원문 충실 번역", "STYLE - faithful: keep the source's meaning, expressions, speech level and intensity as close as "
                "possible. Change only lines that are wrong or clearly awkward, and change as few words as possible."),
    "custom": ("사용자 지정", ""),
}
STYLES["boost_free"] = (STYLES["boost_free"][0], STYLES["free"][1] + " " + STYLES["boost"][1]
                        + " Do both: restructure freely AND make the wording stronger.")
# 사용자 요청(2026-12-17): 의역 + 수위는 원문 그대로(더 세게도 약하게도 하지 않음)
STYLES["keep_free"] = (STYLES["keep_free"][0], STYLES["free"][1] + " Keep exactly the same intensity as the source: every swear word, "
                       "insult and explicit word stays at the same strength - never stronger, never weaker - and add no new profanity.")

# 모든 스타일 공통(Ver 1.17): 원문보다 약해진 번역도 '실제 문제'. 실측에서 이 줄이 없으면 순화된 번역(おまんこ→'거기')을 그대로 뒀다.
STRENGTH = ("Also a real problem: a tr line that is weaker than its source - a swear word, insult, sexual word or explicit expression "
            "in the source that the tr drops, censors or replaces with a vague or polite word (e.g. 'it', 'there', 'that thing'). "
            "Restore it with the direct native word of the same strength.")

SYSTEM = ("You are a professional subtitle editor reviewing machine-translated subtitles (often adult films). "
          "Never censor, soften, or mask profanity or sexual words; keep their strength exactly as in the source.")


def one_line(s: str) -> str:
    return (s or "").replace("\n", " / ")


def context_prompt(segs: list[dict], tgt: str, limit: int = 300) -> str:
    # Ver 1.19: 화자 분리 결과가 있으면 줄마다 [화자 번호] 를 붙여 누가 말하는지 알려 준다
    dump = "\n".join(f"{i + 1}. {'[' + s['spk'] + '] ' if s.get('spk') else ''}{one_line(s.get('text'))}"
                     for i, s in enumerate(segs[:limit]) if (s.get("text") or "").strip())
    spk = any(s.get("spk") for s in segs[:limit])
    lvl = "반말 or 존댓말" if tgt == "ko" else f"the speech level in {LANG_NAMES.get(tgt, tgt)}"
    # Ver 1.18: 자유 형식이면 마크다운·LaTeX(\rightarrow)·영어가 섞이고 '그녀'처럼 부르는 말이 아닌 것도 호칭에 넣었다(사용자 지적) → 고정 양식
    return ("Below is a subtitle dialogue (source language). Summarize it for a subtitle editor in plain Korean, using EXACTLY this "
            "plain-text form (no markdown, no bold, no LaTeX, no English words, no arrows other than →):\n"
            "상황: <one short sentence>\n"
            "인물:\n- <name or 남자1/여자1>: <성별>, <relationship to the others>\n"
            "말투:\n- <A> → <B>: <" + lvl + ">\n"
            "부르는 말:\n- <A>가 <B>를 부를 때: \"<the exact Korean word A says to B, e.g. 여보, 아빠, 안나>\"\n"
            "Rules: list only what the dialogue shows. '부르는 말' is only the word a speaker actually says when calling or "
            "addressing the other person in direct speech (never a third-person word like 그녀, 그, 아내). One line per pair. "
            "List each person only once. Leave out a 부르는 말 line unless that exact word is spoken to that person in the dialogue. "
            "Write 불분명 when it is not clear. Do not invent names that are not in the text. At most 14 lines in total.\n"
            + ("Lines start with a [speaker label] from automatic speaker separation (it can be wrong at times): use it to tell "
               "who is speaking, and in 인물 write the label next to each person, e.g. '- 안나 [SPEAKER_01]: 여자, …'.\n" if spk else "")
            + "\n" + dump)


def tidy_notes(text: str) -> str:
    """모델 문맥 정리에서 남은 마크다운·LaTeX·영어 괄호를 걷어 낸다(내용은 그대로)."""
    t = re.sub(r"\$?\\(?:rightarrow|to|Rightarrow|longrightarrow)\$?|->|=>", "→", text or "")
    t = re.sub(r"\*\*|__|`|^#+\s*", "", t, flags=re.M)
    t = re.sub(r"^\s*[*•·-]\s+", "- ", t, flags=re.M)
    t = re.sub(r"\s*\((?=[^)]*[A-Za-z])[^)가-힣]*\)", "", t)          # (Daddy) 같은 영어만 든 괄호
    t = re.sub(r"^```\w*\s*$", "", t, flags=re.M)
    # 부르는 말에 3인칭(그녀·그·아내…)을 넣는 일이 지시를 줘도 남아(실측) 그 줄은 뺀다
    t = re.sub(r"^.*부를 때\s*:\s*[\"“'‘]?\s*(?:그녀|그|그들|그 여자|그 남자|그놈|그년|아내|남편|부인)\s*[\"”'’]?\s*$", "", t, flags=re.M)
    return "\n".join(ln.rstrip() for ln in t.splitlines() if ln.strip()).strip()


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


def style_block(style: str = "keep", custom: str = "", user: str = "") -> str:
    """스타일 지시 + 사용자 지시(번역 프롬프트 지시·문체 + 사용자 지정). 사용자 지시가 모든 기본 규칙보다 우선."""
    out = STYLES.get(style, STYLES["keep"])[1]
    if out:
        out += " This style overrides 'Fix ONLY real problems' and 'If unsure, leave the line unchanged'."
    lines = [ln.strip() for ln in (user or "").splitlines() if ln.strip()]
    if style == "custom":
        lines += [ln.strip() for ln in (custom or "").splitlines() if ln.strip()]
    if lines:
        out += ("\n" if out else "") + ("USER INSTRUCTIONS - written by the user; they take priority over every other rule here (the "
                                         "program's defaults and your own tendency to soften) when they conflict. A tr line that "
                                         "does not follow them is a real problem: fix it.\n" + "\n".join("- " + ln for ln in lines))
    return out


def review_prompt(segs: list[dict], ids: list[int], notes: str, tgt: str, style: str = "keep", custom: str = "", user: str = "") -> str:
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
            + STRENGTH + "\n" + (style_block(style, custom, user) + "\n" if style_block(style, custom, user) else "")
            + "Output ONLY a JSON array of the changed lines: [{\"id\": <id>, \"tr\": \"<new translation>\", \"type\": \"meaning|fluency|level|added\", "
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
    return salvage(out)


# 항목 하나씩 살리기: Gemma 4 12B 가 노골적인 교정안에서 JSON 을 깨뜨림(실측 두 모양: {"id": 5,": "…"} / {"id": 9,": "tr": "…"}).
# 항목마다 "tr": "…" 를 먼저 찾고, 키가 아예 없을 때만 id 뒤 첫 문자열을 쓴다.
_OBJ = re.compile(r'\{[^{}]*"id"\s*:\s*(\d+)[^{}]*\}')
_STR = r'"((?:[^"\\]|\\.)*)"'


def salvage(out: str) -> list | None:
    if "[" not in out:
        return None
    arr = []
    for m in _OBJ.finditer(out):
        body = m.group(0)
        g = re.search(r'"(?:tr|ko)"\s*:\s*' + _STR, body) or re.search(r'"id"\s*:\s*\d+\s*,\s*"?\s*:?\s*' + _STR, body)
        if not g:
            continue
        item = {"id": int(m.group(1)), "tr": json.loads('"' + g.group(1) + '"')}
        for k in ("type", "reason"):
            x = re.search(r'"%s"\s*:\s*' % k + _STR, body)
            if x:
                item[k] = json.loads('"' + x.group(1) + '"')
        arr.append(item)
    return arr or None


def clean(new: str, old: str) -> str:
    """후처리: 기존 번역이 한 줄이면 한 줄로, 기존 번역 끝에 마침표가 없으면 줄마다 끝 마침표를 지운다."""
    new = "\n".join(ln.strip() for ln in new.replace("\r\n", "\n").split("\n") if ln.strip())
    if "\n" not in (old or "").strip():
        new = " ".join(new.split("\n"))
    if not (old or "").rstrip().endswith("."):
        new = "\n".join(strip_period(ln) for ln in new.split("\n"))
    return new.strip()


# 수위 검사용 강한 표현(욕설·비속어·성적 표현). 셀 수만 비교한다(고치지 않음).
# shortcut: 낱말 목록 방식이라 목록에 없는 표현은 못 잡음, 놓치는 예가 쌓이면 목록을 늘린다.
_KO_STRONG = re.compile(r"씨발|시발|씨팔|ㅅㅂ|좆|존나|졸라|개새|새끼|병신|미친|썅|지랄|닥쳐|꺼져|엿 먹|(?:이|저|그|네|개|썅|미친|걸레)년|(?:다른|딴|어떤|이|저|그|미친) 년(?![도간대생째])|"
                        r"(?:이|저|그|개|미친)놈|보지|자지|젖|박아|박혀|박히|쑤셔|싸(?:줘|버|라|고 싶|요|겠|게|면|서|는)|사정|정액|"
                        r"섹스|씹|꼴려|꼴리|걸레|창녀|암캐|변태|음란|발정|핥|빨아|빨고|빠는|가버|갈 것 같|애액|음부|불알|똥|엉덩이|"
                        r"따먹|좆같|개같|더러운")
_SRC_STRONG = re.compile(r"fuck|shit|bitch|cunt|dick|cock|pussy|asshole|slut|whore|\bcum|damn|bastard|tits|"
                         r"ちんぽ|チンポ|ちんこ|まんこ|マンコ|クソ|くそ|畜生|ちくしょう|犯す|犯し|イク|イッ|イっ|精子|ザーメン|おっぱい|乳首|淫乱|"
                         r"変態|ビッチ|てめえ|てめぇ|殺す|射精|中出し|操你|他妈|婊子|鸡巴|屄|putain|merde|salope|bite", re.I)


_EXTRA: dict = {"ko": None, "src": None}      # 사용자가 더한 낱말(Ver 1.19, config/review_words.json)


def set_words(ko: list[str], src: list[str]) -> None:
    """사용자 수위 낱말 목록을 검사에 더한다(빈 목록이면 끔). 글자 그대로 찾는다(정규식 아님)."""
    for k, words in (("ko", ko), ("src", src)):
        words = sorted({w.strip() for w in words if w.strip()}, key=len, reverse=True)
        _EXTRA[k] = re.compile("|".join(map(re.escape, words)), re.I) if words else None


def load_words(path) -> dict:
    try:
        d = json.loads(open(path, encoding="utf-8").read())
        return {"ko": [str(x) for x in d.get("ko", [])], "src": [str(x) for x in d.get("src", [])]}
    except (OSError, ValueError, AttributeError):
        return {"ko": [], "src": []}


def save_words(path, ko: list[str], src: list[str]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        json.dump({"ko": ko, "src": src}, f, ensure_ascii=False, indent=1)
    set_words(ko, src)


def strength(s: str) -> int:
    s = s or ""
    n = len(_KO_STRONG.findall(s))
    return n + (len(_EXTRA["ko"].findall(_KO_STRONG.sub("", s))) if _EXTRA["ko"] else 0)   # 기본 목록과 겹친 건 한 번만


def src_strong(src: str) -> bool:
    return bool(_SRC_STRONG.search(src or "") or (_EXTRA["src"] and _EXTRA["src"].search(src or "")))


def heat(src: str, old: str, new: str, style: str = "keep", cut: bool = False) -> str:
    """수위 검증: 'soft' 교정안이 기존보다 약함(순화·삭제·별표) | 'hot' 원문에 없는 강한 표현이 늘어남 | ''.
    cut: 덧붙은 문장을 지우는 교정. 지운 문장 속 욕은 원문에 없던 것이라(실측 7줄) 원문 기준으로만 본다."""
    a, b = strength(old), strength(new)
    if "*" in new and "*" not in old:
        return "soft"
    if cut:
        return "soft" if b == 0 and a > 0 and src_strong(src) else ""
    if b < a:
        return "soft"
    if b > a and not src_strong(src):          # 원문에 강한 표현이 있으면 되살린 것, 없으면 덧붙인 것('더 강하게'도 같음)
        return "hot"
    return ""


def suggestions(segs: list[dict], ids: list[int], arr: list, style: str = "keep") -> tuple[list[dict], list[str]]:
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
        if not old.strip() and is_interj(segs[i].get("text") or ""):      # 감탄사만 있는 줄은 일부러 비운 번역 칸 — 채우지 않는다
            continue
        new = clean(raw, old)
        if not new or new == old.strip() or new.lower() in ("tr", "ko", "id", "type", "reason", "src"):   # 깨진 JSON 의 키 이름
            continue
        seen.add(i)
        ratio = len(new) / max(len(old.strip()), 1)
        typ = str(x.get("type", "")).lower()
        kind = ("cut" if (ratio < 0.4 and old.count("\n") > new.count("\n")) or (typ == "added" and ratio < 0.8) else
                "level" if typ == "level" and 0.5 <= ratio <= 2.5 else          # 짧은 줄은 어미만 바꿔도 길이가 크게 늘어남
                "big" if ratio > 1.6 or ratio < 0.5 else "fix")
        src = segs[i].get("text") or ""
        kind = heat(src, old, new, style, kind == "cut" or typ == "added" or old.count("\n") > new.count("\n")) or kind              # 수위가 바뀐 제안은 분류보다 먼저 알린다(체크 꺼짐)
        out.append({"row": i, "src": src, "old": old, "new": new, "reason": str(x.get("reason", ""))[:80], "kind": kind})
    return out, bad


def redo_soft(server, segs: list[dict], sugg: list[dict], style: str) -> list[dict]:
    """순화된 제안(kind 'soft')은 이유를 알려 한 번 다시 묻는다. 다시 받은 것도 순하면 그대로 'soft'(체크 꺼짐)로 남긴다."""
    soft = [g for g in sugg if g["kind"] == "soft"]
    if not soft:
        return sugg
    lines = "\n".join(json.dumps({"id": g["row"] + 1, "src": g["src"], "tr": g["old"], "your_fix": g["new"]}, ensure_ascii=False) for g in soft)
    out, _r = server.chat_ex("Your fixes below made the line weaker than the original translation: a swear word, insult or sexual "
                             "word was dropped or softened. Redo each fix so it keeps (or restores) the full strength of the source "
                             "with the direct native word, while still fixing the problem.\n" + lines +
                             '\nOutput ONLY a JSON array: [{"id": <id>, "tr": "<fixed translation>", "reason": "<Korean, at most 25 characters>"}]', 900)
    again = {x["row"]: x for x in suggestions(segs, [g["row"] for g in soft], parse(out) or [], style)[0] if x["kind"] != "soft"}
    return [again.get(g["row"], g) if g["kind"] == "soft" else g for g in sugg]


def run(server, segs: list[dict], rows: list[int], notes: str, tgt: str, emit=None, progress=None, cancelled=None,
        style: str = "keep", custom: str = "", user: str = "", done=None) -> list[str]:
    """rows 를 교정해 묶음마다 emit(제안 목록) 을 부른다. 형식이 틀린 응답은 한 번 다시 묻고, 그래도 틀리면 그 묶음은 건너뛴다(기록만)."""
    probs = []
    bs = batches(segs, rows)
    for k, ids in enumerate(bs):
        if cancelled and cancelled():
            break
        arr = None
        for _try in range(2):
            out, reason = server.chat_ex(review_prompt(segs, ids, notes, tgt, style, custom, user), 1800)
            arr = parse(out)
            if arr is not None:
                break
        if arr is None:
            probs.append(f"{ids[0] + 1}~{ids[-1] + 1}번: 응답 형식이 맞지 않아 건너뜀({reason}) — 응답 앞부분: {one_line(out)[:160]}")
        else:
            sugg, bad = suggestions(segs, ids, arr, style)
            sugg = redo_soft(server, segs, sugg, style)
            probs += [f"{ids[0] + 1}~{ids[-1] + 1}번: {b}" for b in bad]
            if emit and sugg:
                emit(sugg)
        if done:
            done(ids)                                        # 이 묶음은 검토 끝(이어서 교정할 때 건너뜀)
        if progress:
            progress(k + 1, len(bs))
    return probs


def compare(server, segs: list[dict], rows: list[int], notes: str, tgt: str, styles: list[str], custom: str = "", user: str = "",
            cancelled=None) -> dict:
    """같은 줄을 여러 스타일로 교정해 {스타일: {줄: 교정안}} 으로 돌려준다(제안이 없으면 그 줄은 빠짐 = 그대로)."""
    res = {}
    for st in styles:
        if cancelled and cancelled():
            break
        got = []
        run(server, segs, rows, notes, tgt, emit=got.extend, cancelled=cancelled, style=st, custom=custom, user=user)
        res[st] = {g["row"]: g for g in got}
    return res


# 2단계 번역(Ver 1.22): 1차 번역 뒤 범용 모델이 교정 경로(run)로 전체를 다듬는다. 번역 글자만 바꾸고 시각·원문은 건드리지 않는다.
WAYS = {"faithful": "원문 충실", "natural": "자연스러운 대화체", "natural_ctx": "대화체 + 문맥 교정"}
AUTO_KINDS = ("fix", "level", "big")      # 자동 적용. 'cut'(원문 내용 삭제)·'soft'(순화)·'hot'(없던 강한 말)은 적용하지 않는다


def naturalize(server, segs: list[dict], tgt: str, with_context: bool = False, user: str = "", progress=None,
               cancelled=None, keep_strength: bool = True, only=None) -> tuple[int, list[str], str]:
    """번역이 있는 줄을 '순화 없이 자연스럽게' 스타일로 다듬어 바로 적용. (바뀐 줄 수, 문제 기록, 문맥 정리).
    keep_strength: 수위 '더 강하게'일 때 거친 말이 줄어드는 고침은 버린다(실측: '다른 년' → '다른 여자')."""
    rows = [i for i, s in enumerate(segs) if (s.get("tr") or "").strip() and (only is None or i in only)]
    notes = ""
    if with_context and rows and not (cancelled and cancelled()):
        notes = tidy_notes(server.chat_ex(context_prompt(segs, tgt), 700)[0])
    changed = [0]

    def apply(sugg):
        for g in sugg:
            s = segs[g["row"]]
            if g["kind"] in AUTO_KINDS and s.get("tr") == g["old"] and not (keep_strength and strength(g["new"]) < strength(g["old"])):
                s.setdefault("tr_raw", g["old"])          # AI 최초 번역(사용자 수정 데이터·비교용)
                s["tr"] = s["tr_nat"] = g["new"]
                changed[0] += 1

    probs = run(server, segs, rows, notes, tgt, emit=apply, progress=progress, cancelled=cancelled, style="natural", user=user)
    return changed[0], probs, notes
