"""용어집: [원문, 번역, 번역 언어('' = 모든 언어), 메모, 원문 언어('' = 모든 언어)] 목록. CSV(UTF-8, 엑셀 호환 BOM)로 가져오기·내보내기.
번역할 때 원문에 실제로 나오는 용어만 Hy-MT3 공식 Terminology 형식으로 지시문에 넣는다(translate.glossary_hits)."""
from __future__ import annotations

import csv
from pathlib import Path

HEADER = ["원문", "번역", "번역 언어", "메모", "원문 언어"]   # 원문 언어 '' = 모든 원문

STARTER_FILE = Path(__file__).parent / "assets" / "glossary_starter.csv"


def alts(tr: str) -> list[str]:
    """'보지/씹' → ['보지', '씹']. 지시문에는 첫 번째, 검사는 하나라도 있으면 통과."""
    return [x.strip() for x in tr.split("/") if x.strip()] or [tr]


def merge_starter(rows: list[list[str]]) -> tuple[list[list[str]], int]:
    """사용자 줄은 그대로 두고, 없는 기본 용어만 덧붙인다. 예전(원문 언어 칸 없던) 기본 줄에는 원문 언어만 채운다."""
    src_of: dict = {}
    for r in STARTER:                                   # 같은 글자가 두 언어에 있으면(肉棒 일·중) 정하지 않음
        src_of[(r[0], r[2])] = r[4] if (r[0], r[2]) not in src_of else ""
    for r in rows:
        if not r[4] and src_of.get((r[0], r[2])):
            r[4] = src_of[(r[0], r[2])]
    have = {(r[0], r[2], r[4]) for r in rows} | {(r[0], r[2], s) for r in rows if not r[4] for s in ("en", "ja", "zh", "fr", "es", "de")}
    new = [list(r) for r in STARTER if (r[0], r[2], r[4]) not in have]
    return rows + new, len(new)


def load(path: Path) -> list[list[str]]:
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.reader(f):
            if not r or r[:2] == HEADER[:2] or not r[0].strip():
                continue
            rows.append([(r[i].strip() if i < len(r) else "") for i in range(5)])
    return rows


def save(path: Path, rows: list[list[str]]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)


def _starter() -> list[list[str]]:
    """기본 성인물 용어집(→한국어). Wiktionary 비속어 분류 등을 참고해 고름. 흔한 낱말 속에 섞여 오탐하는 짧은 말은 뺌."""
    return load(STARTER_FILE) if STARTER_FILE.exists() else []


STARTER = _starter()
STARTER_VER = "1.3"     # 기본 목록을 바꾸면 올린다 → 사용자 용어집에 빠진 것만 한 번 덧붙임
