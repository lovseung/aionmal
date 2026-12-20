"""Ver 1.26 시험(실제 화면): 번역 칸을 고치면 사용자 수정 데이터에 모이고, 관리 창에서 검수·거르기·중복 정리·내보내기·불러오기·백업.
실행: runtime\\python.exe tests\\gui_v126_check.py <영상·음성 파일> [캡처 경로]"""
import faulthandler
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
faulthandler.dump_traceback_later(200, exit=True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import corrections, corrections_ui, edit, gui, paths  # noqa: E402
from onmal.gui import C_TR, Main  # noqa: E402

RES = []


def ok(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("통과 " if cond else "실패 ") + name + (f" — {detail}" if detail else ""), flush=True)


def wait(ms):
    t = time.time() + ms / 1000
    while time.time() < t:
        app.processEvents()
        time.sleep(0.01)


tmp = Path(tempfile.mkdtemp(prefix="onmal_v126_"))
shutil.copytree(paths.CONFIG, tmp / "config", ignore=shutil.ignore_patterns("corrections*"))
paths.CONFIG = tmp / "config"
media = tmp / ("수정 시험" + Path(sys.argv[1]).suffix)
shutil.copy(sys.argv[1], media)
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
msgs = []
QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(a[2] if len(a) > 2 else ""))
try:
    w = Main()
    w.resize(1500, 950)
    w.show()
    w.add_files([str(media)])
    wait(1200)
    p = w.cur
    meta = {"model": "hy-mt3-7b", "way": "natural", "refine": "gemma4-12b", "think": False}
    segs = [{"start": 1, "end": 2, "text": "Shut up.", "lang": "en", "tr": "조용히 해.", "tr_raw": "조용히 해.", "mt": meta},
            {"start": 3, "end": 4, "text": "うるさい", "lang": "ja", "tr": "시끄러워.", "tr_raw": "시끄럽다.", "tr_nat": "시끄러워.", "mt": meta},
            {"start": 5, "end": 6, "text": "Go.", "lang": "en", "tr": "가라.", "tr_raw": "가라.", "mt": meta}]
    w.files[p].update(segments=segs, lang="en", tgt="ko")
    w.fill_table()
    wait(200)
    w.table.item(0, C_TR).setText("닥쳐.")                   # 실제 표 칸 고치기(on_edit 경로)
    wait(200)
    w.table.item(1, C_TR).setText("시끄러, 진짜.")
    wait(200)
    w.flush_saves()
    recs = corrections.load()
    ok("표에서 고친 번역 2줄이 수정 데이터에 모임", sorted(r["src"] for r in recs) == ["Shut up.", "うるさい"], str([r["src"] for r in recs]))
    r0 = next((r for r in recs if r["src"] == "Shut up."), {})
    ok("기록 필드: AI 최초·최종·모델·설정·문맥·언어", r0.get("ai") == "조용히 해." and r0.get("final") == "닥쳐." and r0.get("model") == "hy-mt3-7b"
       and r0.get("refine") == "gemma4-12b" and r0.get("context", {}).get("next") == ["うるさい"] and r0.get("lang") == "en" and r0.get("tgt") == "ko")
    r1 = next((r for r in recs if r["src"] == "うるさい"), {})
    ok("자연화 결과도 기록", r1.get("nat") == "시끄러워." and r1.get("ai") == "시끄럽다.")
    ok("고치지 않은 줄은 기록 안 함", not any(r["src"] == "Go." for r in recs))
    w.undo.undo()                                            # 두 번째 고침 되돌림 → 그 기록은 빠짐
    wait(300)
    w.flush_saves()
    ok("되돌리면 검수 전 기록도 빠짐", sorted(r["src"] for r in corrections.load()) == ["Shut up."])
    w.undo.redo()
    wait(300)
    w.flush_saves()
    tools = [a.text() for a in w.b_tools.menu().actions()]
    ok("도구 메뉴에 '내 수정 데이터'", any("내 수정 데이터" in x for x in tools))

    dlg = corrections_ui.CorrectionsDialog(w)
    dlg.show()
    wait(300)
    ok("관리 창: 2개 표시, 검수 전 2", dlg.table.rowCount() == 2 and "검수 전 2" in dlg.lbl.text(), dlg.lbl.text())
    dlg.cb_lang.setCurrentIndex(dlg.cb_lang.findData("ja"))
    ok("일본어만 거르기", dlg.table.rowCount() == 1 and dlg.table.item(0, 2).text() == "うるさい")
    dlg.table.selectRow(0)
    dlg.set_status("ok")
    dlg.cb_lang.setCurrentIndex(0)
    ok("승인 → 파일에 저장", [r["status"] for r in corrections.load() if r["src"] == "うるさい"] == ["ok"] and "승인 1" in dlg.lbl.text())
    out_all, out_ok = tmp / "전체.jsonl", tmp / "학습.jsonl"
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(out_all), ""))
    dlg.export(False)
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(out_ok), ""))
    dlg.export(True)
    ok("내보내기: 전체 2·학습용(승인) 1", len(corrections.load(out_all)) == 2 and [r["src"] for r in corrections.load(out_ok)] == ["うるさい"])
    other = tmp / "다른PC.jsonl"
    corrections.save([{"id": "zz1", "status": "new", "lang": "ja", "tgt": "ko", "src": "黙れ", "ai": "조용히", "final": "닥쳐", "updated": "2026-12-20 00:00:00"},
                      {**corrections.load(out_all)[0], "ai": "다른 AI 번역", "id": "zz2"}], other)
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(other), ""))
    dlg.import_()
    ok("불러오기: 새 기록 2개 합침", len(corrections.load()) == 4, str(len(corrections.load())))
    before_dup = len(corrections.load())
    dlg.dedupe()
    ok("중복 정리: 원문·최종 같은 기록 1개 합침", len(corrections.load()) == before_dup - 1, str(len(corrections.load())))
    bk = sorted(corrections.backup_dir().glob("*.jsonl"))
    ok("불러오기·중복 정리 전 자동 백업", any("불러오기전" in b.name for b in bk) and any("중복정리전" in b.name for b in bk), str([b.name for b in bk]))
    dlg.backup()
    ok("지금 백업", len(sorted(corrections.backup_dir().glob("*.jsonl"))) == len(bk) + 1)
    if len(sys.argv) > 2:
        dlg.grab().save(sys.argv[2])
    dlg.accept()
    w.close()
    wait(300)
finally:
    edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== Ver 1.26 시험: {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
sys.exit(1 if bad else 0)
