"""사용자 수정 데이터(두 번째 요청서): AI 번역을 사람이 고친 줄을 모아 검수하고, 나중에 번역 모델 맞춤 학습(LoRA)에 쓴다.
파일 하나(config/corrections.jsonl), 한 줄 = 기록 하나. 이 PC 안에만 저장하고 밖으로 보내지 않는다.
기록 키 = 언어 + 원문 + AI 최초 번역 → 같은 줄을 여러 번 고치면 마지막 수정만 남는다(자동 중복 처리)."""
from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path

from . import paths

STATUS = {"new": "검수 전", "ok": "승인", "skip": "제외"}
CTX_PREV, CTX_NEXT = 2, 1


def file() -> Path:
    return paths.CONFIG / "corrections.jsonl"


def backup_dir() -> Path:
    return paths.CONFIG / "corrections_backup"


def _norm(t: str) -> str:
    return " ".join((t or "").split())


def key(lang: str, tgt: str, src: str, ai: str) -> str:
    return hashlib.sha1("\x1f".join((lang or "", tgt or "", _norm(src), _norm(ai))).encode("utf-8")).hexdigest()[:16]


def load(path: Path | None = None) -> list[dict]:
    p = path or file()
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue                                         # 깨진 줄은 건너뜀(나머지는 살림)
        if isinstance(r, dict) and r.get("id") and r.get("src") is not None and r.get("final") is not None:
            out.append(r)
    return out


def save(recs: list[dict], path: Path | None = None) -> None:
    p = path or file()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
    tmp.replace(p)                                           # 쓰다 꺼져도 이전 파일은 남는다


def collect(name: str, segs: list[dict], lang: str, tgt: str) -> list[dict]:
    """이 파일에서 사람이 AI 번역을 고친 줄 → 기록 후보. AI 최초 번역(tr_raw)이 있는 줄만(직접 쓴 번역·불러온 자막은 비교 대상이 없음)."""
    from .version import VERSION
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    out = []
    for i, s in enumerate(segs):
        ai, final = s.get("tr_raw"), (s.get("tr") or "")
        if ai is None or not (s.get("text") or "").strip() or not final.strip():
            continue
        if _norm(final) in (_norm(ai), _norm(s.get("tr_nat") or "\0")):
            continue                                         # AI(1차·자연화) 결과 그대로 → 사람이 고친 게 아님
        sl = s.get("lang") or lang or ""
        m = s.get("mt") or {}
        out.append({"id": key(sl, tgt, s["text"], ai), "status": "new", "lang": sl, "tgt": tgt or "",
                    "src": s["text"], "ai": ai, "nat": s.get("tr_nat") or "", "final": final,
                    "model": m.get("model", ""), "way": m.get("way", ""), "refine": m.get("refine", ""), "think": bool(m.get("think")),
                    "lora": m.get("lora", ""),
                    "context": {"prev": [x.get("text", "") for x in segs[max(0, i - CTX_PREV):i]],
                                "next": [x.get("text", "") for x in segs[i + 1:i + 1 + CTX_NEXT]]},
                    "file": name, "row": i + 1, "start": s.get("start"), "created": now, "updated": now, "app": VERSION})
    return out


def sync_file(recs: list[dict], name: str, cands: list[dict]) -> tuple[int, int, int]:
    """한 파일의 후보를 기록에 반영. (새로, 바뀜, 지움). 고친 걸 되돌려 후보에서 빠진 '검수 전' 기록은 지운다.
    승인·제외한 기록은 사람이 판단한 것이라 그대로 둔다(최종 수정만 새 값으로)."""
    by = {r["id"]: r for r in recs}
    want = {c["id"]: c for c in cands}
    add = upd = 0
    for k, c in want.items():
        r = by.get(k)
        if r is None:
            recs.append(c)
            add += 1
        elif r["final"] != c["final"] or r.get("context") != c["context"]:
            r.update({x: c[x] for x in ("final", "nat", "context", "file", "row", "start", "updated")})
            if r["status"] == "ok":
                r["status"] = "new"                          # 승인한 뒤 다시 고쳤으면 다시 검수
            upd += 1
    gone = [r for r in recs if r.get("file") == name and r["status"] == "new" and r["id"] not in want]
    for r in gone:
        recs.remove(r)
    return add, upd, len(gone)


def record(name: str, segs: list[dict], lang: str, tgt: str) -> tuple[int, int, int]:
    """자동 저장 때 부름: 파일의 수정 줄을 기록 파일에 반영(바뀐 게 있을 때만 씀)."""
    if not tgt or not any(s.get("tr_raw") is not None for s in segs):
        return 0, 0, 0
    recs = load()
    res = sync_file(recs, name, collect(name, segs, lang, tgt))
    if any(res):
        save(recs)
    return res


def dedupe(recs: list[dict]) -> int:
    """원문과 최종 번역이 같은 기록(AI 번역만 다름)을 하나로: 가장 최근 것만 남김. 지운 개수."""
    keep: dict[tuple, dict] = {}
    for r in recs:
        k = (r.get("lang"), r.get("tgt"), _norm(r["src"]), _norm(r["final"]))
        if k not in keep or r.get("updated", "") >= keep[k].get("updated", ""):
            keep[k] = r
    n = len(recs)
    recs[:] = [r for r in recs if keep[(r.get("lang"), r.get("tgt"), _norm(r["src"]), _norm(r["final"]))] is r]
    return n - len(recs)


def backup(tag: str = "") -> Path | None:
    """지금 기록 파일을 백업 폴더에 복사(날짜·시각 이름). 기록이 없으면 None."""
    if not file().exists():
        return None
    d = backup_dir()
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"corrections_{time.strftime('%Y-%m-%d_%H-%M-%S')}{('_' + tag) if tag else ''}.jsonl"
    n = 1
    while dst.exists():                                      # 같은 초에 두 번 → 덮어쓰지 않음
        dst = dst.with_name(f"{dst.stem}_{n}.jsonl")
        n += 1
    shutil.copy2(file(), dst)
    return dst


def export(recs: list[dict], path: Path, only_ok: bool = False) -> int:
    """only_ok: 학습용(승인한 기록만). 아니면 옮기기·보관용으로 전부(상태 포함)."""
    rows = [r for r in recs if r["status"] == "ok"] if only_ok else list(recs)
    save(rows, path)
    return len(rows)


def import_(recs: list[dict], path: Path) -> tuple[int, int]:
    """다른 PC·백업의 기록을 합침. (새로 넣음, 이미 있어 건너뜀). 같은 키는 더 최근에 고친 쪽을 남김."""
    by = {r["id"]: r for r in recs}
    add = skip = 0
    for r in load(path):
        old = by.get(r["id"])
        if old is None:
            r.setdefault("status", "new")
            recs.append(r)
            by[r["id"]] = r
            add += 1
        else:
            if r.get("updated", "") > old.get("updated", ""):
                old.update(r)
            skip += 1
    return add, skip


def counts(recs: list[dict]) -> dict:
    c = {k: 0 for k in STATUS}
    for r in recs:
        c[r["status"]] = c.get(r["status"], 0) + 1
    c["en"] = sum(1 for r in recs if r.get("lang") == "en")
    c["ja"] = sum(1 for r in recs if r.get("lang") == "ja")
    return c
