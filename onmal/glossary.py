"""용어집: [원문, 번역, 번역 언어('' = 모든 언어), 메모] 목록. CSV(UTF-8, 엑셀 호환 BOM)로 가져오기·내보내기.
번역할 때 원문에 실제로 나오는 용어만 Hy-MT3 공식 Terminology 형식으로 지시문에 넣는다(translate.glossary_hits)."""
from __future__ import annotations

import csv
from pathlib import Path

HEADER = ["원문", "번역", "번역 언어", "메모"]

# 기본 성인물 용어집(→한국어). v1.0 시험 오역(pussy→새끼 등)을 막고 직설적인 단어로 고정한다. 사용자가 자유롭게 고침.
STARTER = [
    ["pussy", "보지", "ko", "영어 — 욕(겁쟁이)일 때는 지워 쓰세요"], ["cunt", "보지", "ko", "영어"], ["cock", "자지", "ko", "영어"],
    ["dick", "자지", "ko", "영어"], ["tits", "젖", "ko", "영어"], ["boobs", "젖가슴", "ko", "영어"], ["nipples", "젖꼭지", "ko", "영어"],
    ["blowjob", "사까시", "ko", "영어"], ["slut", "걸레년", "ko", "영어"], ["whore", "창녀", "ko", "영어"],
    ["ちんぽ", "자지", "ko", "일본어"], ["ちんこ", "자지", "ko", "일본어"], ["おちんちん", "자지", "ko", "일본어"],
    ["おまんこ", "보지", "ko", "일본어"], ["まんこ", "보지", "ko", "일본어"], ["おっぱい", "가슴", "ko", "일본어"],
    ["乳首", "젖꼭지", "ko", "일본어"], ["イク", "갈 것 같아", "ko", "일본어 — 절정"], ["中出し", "질싸", "ko", "일본어"],
    ["鸡巴", "자지", "ko", "중국어"], ["屄", "보지", "ko", "중국어"], ["逼", "보지", "ko", "중국어"], ["傻逼", "병신", "ko", "중국어"], ["奶子", "젖", "ko", "중국어"], ["骚货", "걸레년", "ko", "중국어"],
    ["chatte", "보지", "ko", "프랑스어"], ["bite", "자지", "ko", "프랑스어"], ["nichons", "젖", "ko", "프랑스어"],
    ["salope", "걸레년", "ko", "프랑스어"], ["putain", "씨발", "ko", "프랑스어"],
]


def load(path: Path) -> list[list[str]]:
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.reader(f):
            if not r or r[:2] == HEADER[:2] or not r[0].strip():
                continue
            rows.append([(r[i].strip() if i < len(r) else "") for i in range(4)])
    return rows


def save(path: Path, rows: list[list[str]]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)
