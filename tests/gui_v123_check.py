"""Ver 1.23 시험(실제 화면): 선택 구간 번역(표 오른쪽 메뉴·Ctrl+Shift+T) · 문맥 교정 창의 영상·파형·편집.
실행: runtime\\python.exe tests\\gui_v123_check.py <시험 영상>"""
import faulthandler
import shutil
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
faulthandler.dump_traceback_later(240, exit=True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QPoint, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QAbstractItemView, QApplication  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui, paths  # noqa: E402
from onmal.gui import C_EN, C_ST, C_TR, Main, MultiLineDelegate  # noqa: E402

RES = []


def ok(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("통과 " if cond else "실패 ") + name + (f" — {detail}" if detail else ""), flush=True)


def wait(ms):
    t = time.time() + ms / 1000
    while time.time() < t:
        app.processEvents()
        time.sleep(0.01)


def no_overlap(segs):
    return all(s["end"] > s["start"] for s in segs) and all(segs[k]["end"] <= segs[k + 1]["start"] for k in range(len(segs) - 1))


tmp = Path(tempfile.mkdtemp(prefix="onmal_v123_"))
shutil.copytree(paths.CONFIG, tmp / "config")                 # 설정 폴더 사본을 씀(사용자 설정 파일은 건드리지 않음)
paths.CONFIG = tmp / "config"
ini = paths.CONFIG / "settings.ini"
media = tmp / "시험 영상.mp4"
shutil.copy(sys.argv[1], media)
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
try:
    w = Main()
    w.resize(1500, 950)
    w.show()
    w.add_files([str(media)])
    wait(1500)
    p = w.cur
    SEG = [{"start": 10.0, "end": 12.0, "text": "あっ、そこ", "tr": "아, 거기", "lang": "ja"},
           {"start": 12.5, "end": 14.0, "text": "気持ちいい", "tr": "기분 좋아", "lang": "ja"},
           {"start": 20.0, "end": 23.0, "text": "もっと", "tr": "더", "lang": "ja"},
           {"start": 30.0, "end": 33.0, "text": "イっちゃう", "tr": "가 버려", "lang": "ja"}]
    before = edit.snap(w.files[p])
    w.files[p]["segments"] = [dict(x) for x in SEG]
    w.files[p]["lang"], w.files[p]["tgt"] = "ja", "ko"
    w.stack_for(p).push(edit.Snap(w, p, before, edit.snap(w.files[p]), "시험 자료"))
    w.fill_table()
    wait(500)
    S = lambda: w.files[p]["segments"]   # noqa: E731

    def no_overlap(segs):
        return all(x["end"] > x["start"] for x in segs) and all(segs[k]["end"] <= segs[k + 1]["start"] for k in range(len(segs) - 1))

    # ===== 1) 선택 구간 번역 =====
    i = w.cb_tgt.findData("ko")
    w.cb_tgt.setCurrentIndex(i)
    jobs = []
    real_run = w.run_job
    w.run_job = jobs.append                                  # 실제 모델은 돌리지 않고 넘겨지는 작업만 본다(모델 실행은 sel_e2e 실측)
    from PySide6.QtWidgets import QMenu, QMessageBox, QTableWidgetSelectionRange
    msgs = []
    QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(a[1:3]))   # 안내 창은 띄우지 않고 기록
    w.table.clearSelection()
    w.translate_sel()
    ok("줄을 고르지 않으면 작업을 시작하지 않고 쉬운 안내", not jobs and msgs and "먼저 고르세요" in msgs[-1][1], str(msgs))
    w.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
    w.table.selectRow(1)
    w.table.setRangeSelected(QTableWidgetSelectionRange(2, 0, 2, w.table.columnCount() - 1), True)
    wait(100)
    ok("표에서 2줄 고름", w.sel_rows() == [1, 2], str(w.sel_rows()))
    seen = {}

    def grab():
        m = QApplication.activePopupWidget()
        if isinstance(m, QMenu):
            seen["acts"] = [(a.text(), a.isEnabled(), a.toolTip()) for a in m.actions()]
            m.close()
    from PySide6.QtCore import QTimer
    QTimer.singleShot(300, grab)
    w.row_menu(w.table.visualItemRect(w.table.item(1, 0)).center())
    item = next((a for a in seen.get("acts", []) if "줄만 번역" in a[0]), None)
    ok("오른쪽 메뉴에 '선택한 2줄만 번역' 항목", item and item[0].startswith("선택한 2줄만 번역") and item[1], str(item and item[0]))
    ok("메뉴 항목 말풍선(쉬운 설명)", item and "나머지 줄" in item[2])
    from PySide6.QtGui import QKeySequence
    acts = [a for a in w.actions() if a.shortcut() == QKeySequence("Ctrl+Shift+T")]
    ok("Ctrl+Shift+T 단축키가 하나만 등록됨(겹침 없음)", len(acts) == 1, str(len(acts)))
    acts and acts[0].trigger()                               # 시험 창은 활성 창이 아닐 수 있어 단축키 항목을 직접 실행
    wait(200)
    ok("Ctrl+Shift+T → 번역 작업에 고른 줄 [1, 2]만", jobs and jobs[-1]["mode"] == "mt" and jobs[-1]["only"] == [1, 2], str(jobs and jobs[-1].get("only")))
    ok("작업의 원문·시간은 표 그대로", jobs and [(x["start"], x["text"]) for x in jobs[-1]["segments"]] == [(x["start"], x["text"]) for x in SEG])
    jobs.clear()
    w.start("mt")
    ok("‘번역’ 단추(전체 번역)에는 고른 줄 제한 없음", jobs and "only" not in jobs[-1])
    ok("번역 단추 말풍선에 선택 구간 번역 안내", "Ctrl+Shift+T" in w.b_mt.toolTip())
    w.run_job = real_run

    # ===== 2) 문맥 교정 창: 영상·파형·편집 =====
    from onmal.review_ui import ReviewDialog
    w.player.mp.pause()
    pv_parent, edp_parent = w.pv_split.parentWidget(), w.edp.parentWidget()
    pv_idx, edp_idx = pv_parent.layout().indexOf(w.pv_split), w.mid_split.indexOf(w.edp)
    mid_sizes = w.mid_split.sizes()
    dlg = ReviewDialog(w, None)
    dlg.show()
    wait(600)
    ok("교정 창 오른쪽에 영상·파형이 보임", w.pv_split.window() is dlg and w.pv_split.isVisible() and w.player.isVisible())
    ok("교정 창 오른쪽에 편집 칸(원문·번역·시작·끝)이 보임", w.edp.window() is dlg and w.edp.ed_tr.isVisible() and w.edp.ed_st.isVisible())
    dlg.add_items([{"row": 2, "src": "もっと", "old": "더", "new": "더 해줘", "kind": "fix", "reason": "자연스럽게"},
                   {"row": 3, "src": "イっちゃう", "old": "가 버려", "new": "갈 것 같아", "kind": "fix", "reason": "자연스럽게"}])
    dlg.table.setCurrentCell(1, 2)
    wait(1200)
    if len(sys.argv) > 2:
        dlg.grab().save(sys.argv[2])                         # 화면 확인·가이드 그림용
    ok("제안 줄을 고르면 본 창 표·편집 칸이 그 줄(4번)로", w.sel_rows() == [3] and w.edp.row == 3, f"{w.sel_rows()} {w.edp.row}")
    ok("영상·파형도 그 대사 시작(30초)으로 이동", abs(w.player.mp.position() / 1000 - 30.0) < 0.6 and w.wave.tl.sel_row == 3,
       f"{w.player.mp.position()} {w.wave.tl.sel_row}")
    dlg.table.setCurrentCell(0, 2)
    wait(300)
    w.edp.ed_txt.setPlainText("もっと!")
    w.edp.ed_en.setText(w.edp.ts(24.0))
    w.commit_panel()
    wait(300)
    ok("교정 창 안 편집 칸에서 원문·끝 시간 고침 → 자료에 반영", S()[2]["text"] == "もっと!" and S()[2]["end"] == 24.0, str(S()[2]))
    ok("고친 뒤에도 시간 겹침 없음", no_overlap(S()))
    st = w.stack_for(p)
    st.undo()
    wait(300)
    ok("그 편집도 Ctrl+Z 한 번으로 되돌림", S()[2]["text"] == "もっと" and S()[2]["end"] == 23.0, str(S()[2]))
    infos = []
    QMessageBox.information = staticmethod(lambda *a, **k: infos.append(a[2]))
    n = len(S())
    w.delete_from_wave(3)
    w.on_audio_op("newhere", 36.0, 36.0)
    wait(300)
    ok("교정 창이 열린 동안 파형 삭제·새 자막은 막고 쉬운 안내", len(S()) == n and len(infos) == 2 and "교정 창을 닫은 뒤" in infos[0], str(infos[:1]))
    dlg.table.setCurrentCell(1, 2)
    dlg.items[1]["cb"].setChecked(True)
    dlg.apply()
    wait(300)
    ok("체크한 교정 적용은 그대로 동작", S()[3]["tr"] == "갈 것 같아")
    dlg.close()
    wait(500)
    ok("창을 닫으면 영상·파형이 본 창 제자리로", w.pv_split.parentWidget() is pv_parent and pv_parent.layout().indexOf(w.pv_split) == pv_idx
       and w.pv_split.window() is w)
    ok("편집 칸도 본 창 제자리·크기로", w.edp.parentWidget() is edp_parent and w.mid_split.indexOf(w.edp) == edp_idx
       and w.mid_split.sizes() == mid_sizes, f"{w.mid_split.sizes()} {mid_sizes}")
    ok("닫은 뒤에는 줄 추가가 다시 됨", (w.on_audio_op("newhere", 36.0, 36.0), wait(300), len(S()) == n + 1)[2])
    ok("오른쪽 칸 너비를 기억", w.settings.value("review/hsplit") is not None)
    w.close()
    wait(300)
finally:
    edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== Ver 1.23 시험: {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
sys.exit(1 if bad else 0)
