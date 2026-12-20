"""사용자 수정 데이터(F2) 순수 논리 시험."""
from onmal import corrections as C, paths


def segs():
    return [{"start": 0, "end": 1, "text": "Hello.", "lang": "en", "tr": "안녕하세요.", "tr_raw": "안녕하세요."},
            {"start": 1, "end": 2, "text": "Shut up.", "lang": "en", "tr": "닥쳐.", "tr_raw": "조용히 해.",
             "mt": {"model": "hy-mt3-7b", "way": "natural", "refine": "", "think": False}},
            {"start": 2, "end": 3, "text": "Go.", "lang": "en", "tr": "가.", "tr_raw": "가라.", "tr_nat": "가."},   # 자연화 결과 그대로
            {"start": 3, "end": 4, "text": "Hi.", "lang": "en", "tr": "직접 씀"}]                                  # AI 번역 없음


def test_collect_only_human_changed_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "CONFIG", tmp_path)
    c = C.collect("a.mp4", segs(), "en", "ko")
    assert [r["src"] for r in c] == ["Shut up."]
    r = c[0]
    assert r["ai"] == "조용히 해." and r["final"] == "닥쳐." and r["model"] == "hy-mt3-7b" and r["status"] == "new"
    assert r["context"] == {"prev": ["Hello."], "next": ["Go."]} and r["row"] == 2


def test_record_update_undo_and_keep_reviewed(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "CONFIG", tmp_path)
    s = segs()
    assert C.record("a.mp4", s, "en", "ko") == (1, 0, 0)
    assert C.record("a.mp4", s, "en", "ko") == (0, 0, 0)               # 같은 내용 → 쓰지 않음
    s[1]["tr"] = "입 닥쳐."
    assert C.record("a.mp4", s, "en", "ko") == (0, 1, 0) and C.load()[0]["final"] == "입 닥쳐."
    s[1]["tr"] = "조용히 해."                                          # 되돌림 → 검수 전 기록은 지움
    assert C.record("a.mp4", s, "en", "ko") == (0, 0, 1) and C.load() == []
    s[1]["tr"] = "닥쳐."
    C.record("a.mp4", s, "en", "ko")
    recs = C.load()
    recs[0]["status"] = "skip"
    C.save(recs)
    s[1]["tr"] = "조용히 해."
    C.record("a.mp4", s, "en", "ko")
    assert C.load()[0]["status"] == "skip"                            # 사람이 판단한 기록은 남김


def test_dedupe_export_import_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "CONFIG", tmp_path)
    a = {"id": "1", "status": "ok", "lang": "ja", "tgt": "ko", "src": "うるさい", "ai": "시끄러워", "final": "닥쳐", "updated": "2026-01-01"}
    b = {**a, "id": "2", "ai": "시끄럽다", "updated": "2026-02-01", "status": "new"}
    c = {**a, "id": "3", "src": "黙れ", "status": "skip"}
    recs = [a, b, c]
    assert C.dedupe(recs) == 1 and [r["id"] for r in recs] == ["2", "3"]
    C.save(recs)
    assert C.backup().exists()
    out = tmp_path / "x.jsonl"
    assert C.export(recs, out, only_ok=False) == 2
    recs[0]["status"] = "ok"
    assert C.export(recs, tmp_path / "y.jsonl", only_ok=True) == 1
    mine = [{**c, "updated": "2025-01-01", "final": "옛"}]
    assert C.import_(mine, out) == (1, 1) and mine[0]["final"] == "닥쳐"   # 같은 키는 더 최근 쪽
    (tmp_path / "bad.jsonl").write_text('{"id": "9"\nnot json\n', encoding="utf-8")
    assert C.load(tmp_path / "bad.jsonl") == []                           # 깨진 줄은 건너뜀
    assert C.counts(recs)["ja"] == 2
