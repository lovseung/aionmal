"""Ver 1.7 시험(실제 화면): 파형에서 자막 고르기·Delete 삭제·되돌리기 · 출력 폴더 기억·기본값·오류 안내·덮어쓰기 확인·원본 보호 ·
영역 경계선 마우스 끌기·저장·재실행 복원·창 크기 변경·배치 초기화.
실행: runtime\\python.exe tests\\gui_layout_check.py <시험 영상>
설정 파일(config/settings.ini)은 시작 때 복사해 두고 끝나면 되돌린다."""
import faulthandler
import hashlib
import shutil
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
faulthandler.dump_traceback_later(240, exit=True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui, paths  # noqa: E402
from onmal.gui import Main  # noqa: E402

RES = []


def ok(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("통과 " if cond else "실패 ") + name + (f" — {detail}" if detail else ""), flush=True)


def wait(ms):
    t = time.time() + ms / 1000
    while time.time() < t:
        app.processEvents()
        time.sleep(0.01)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


INI = paths.CONFIG / "settings.ini"
INI_BAK = INI.read_bytes() if INI.exists() else None
tmp = Path(tempfile.mkdtemp(prefix="onmal_layout_"))
media = tmp / "시험 영상.mp4"
shutil.copy(sys.argv[1], media)
h0 = sha(media)
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)


def open_main():
    m = Main()
    m.resize(1500, 950)
    m.show()
    m.add_files([str(media)])
    wait(1200)
    return m


try:
    from PySide6.QtCore import QSettings
    s0 = QSettings(str(INI), QSettings.IniFormat)
    s0.remove("job/out_dir")
    for k in ("split3", "split_pv", "split_left", "split_mid", "split_v", "table_cols"):
        s0.remove(f"window/{k}")
    s0.sync()
    w = open_main()
    p = w.cur
    SEG = [{"start": 1.0, "end": 2.0, "text": "あっ", "tr": "あっ", "lang": "ja"},
           {"start": 2.5, "end": 4.0, "text": "そこ気持ちいい", "tr": "거기 기분 좋아", "lang": "ja"},
           {"start": 5.0, "end": 6.5, "text": "もっと", "tr": "더", "lang": "ja"},
           {"start": 7.0, "end": 9.0, "text": "イっちゃう", "tr": "가 버려", "lang": "ja"}]
    before = edit.snap(w.files[p])
    w.files[p]["segments"] = [dict(x) for x in SEG]
    w.files[p]["lang"], w.files[p]["tgt"] = "ja", "ko"
    w.stack_for(p).push(edit.Snap(w, p, before, edit.snap(w.files[p]), "시험 자료"))
    wait(300)
    S, st, tl = (lambda: w.files[p]["segments"]), w.stack_for(p), w.wave.tl
    pairs = lambda: [(x["text"], x["tr"]) for x in S()]   # noqa: E731

    # ===== 1) 파형에서 자막 고르기·Delete =====
    tl.t0, tl.span = 0.0, 10.0
    tl.update()
    wait(100)
    y = int(tl.height() * 0.8)
    QTest.mouseClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(3.25)), y))
    wait(200)
    ok("파형 자막 상자 클릭 → 그 줄 선택(표·파형)", w.sel_rows() == [1] and tl.sel_row == 1, f"표 {w.sel_rows()} 파형 {tl.sel_row}")
    n0 = st.index()
    QTest.keyClick(tl, Qt.Key_Delete)
    wait(300)
    ok("파형에서 Delete → 그 자막만 삭제, 순서·원문/번역 짝 유지",
       pairs() == [("あっ", "あっ"), ("もっと", "더"), ("イっちゃう", "가 버려")] and [x["start"] for x in S()] == [1.0, 5.0, 7.0], str(pairs()))
    ok("표 줄 수도 함께 줄어듦", w.table.rowCount() == 3, str(w.table.rowCount()))
    ok("삭제가 되돌리기 기록에 한 칸으로 들어감", st.index() == n0 + 1 and "삭제" in st.undoText(), st.undoText())
    st.undo()
    wait(300)
    ok("되돌리기 → 지운 자막이 원래 자리로", pairs() == [(x["text"], x["tr"]) for x in SEG] and w.table.rowCount() == 4, str(pairs()))
    st.redo()
    wait(300)
    ok("다시 하기 → 다시 삭제", len(S()) == 3 and ("そこ気持ちいい", "거기 기분 좋아") not in pairs())
    st.undo()
    wait(300)
    # 표에서 2줄 고른 상태로 그중 한 줄을 파형에서 Delete → 고른 2줄 삭제(표의 Delete 와 같게)
    w.select_row(1)
    from PySide6.QtCore import QItemSelectionModel
    m = w.table.model()
    w.table.selectionModel().select(m.index(2, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
    wait(100)
    tl.set_row(2)
    tl.setFocus()
    QTest.keyClick(tl, Qt.Key_Delete)
    wait(300)
    ok("표에서 여러 줄을 고른 상태면 그 줄들을 함께 삭제", pairs() == [("あっ", "あっ"), ("イっちゃう", "가 버려")], str(pairs()))
    st.undo()
    wait(300)
    # 고른 줄 밖의 상자를 파형에서 Delete → 그 줄만
    w.select_row(0)
    tl.set_row(3)
    tl.setFocus()
    QTest.keyClick(tl, Qt.Key_Delete)
    wait(300)
    ok("표 선택과 다른 상자를 파형에서 Delete → 그 상자만 삭제", [x["text"] for x in S()] == ["あっ", "そこ気持ちいい", "もっと"], str(pairs()))
    st.undo()
    wait(300)
    tl.sel_row = -1
    QTest.keyClick(tl, Qt.Key_Delete)
    wait(200)
    ok("고른 상자가 없으면 Delete 는 아무것도 안 지움", len(S()) == 4)
    ok("Space(재생)·Esc 등 파형 기존 키는 그대로", "Space" in tl.toolTip() and "Delete" in tl.toolTip())

    # ===== 2) 출력 폴더 =====
    ok("출력 폴더를 고른 적 없으면 원본 파일 폴더가 기본", w.out_dir == "" and w.out_for(p) == media.parent, str(w.out_for(p)))
    w.save_all(p, ask=False)
    outs = sorted(x.name for x in tmp.iterdir() if x.name != media.name)
    ok("기본 위치(원본과 같은 폴더)에 자막 저장", any(x.endswith(".ko.srt") for x in outs) and any(x.endswith(".ja.srt") for x in outs), str(outs))
    ok("원본 영상은 그대로(덮어쓰지 않음)", sha(media) == h0)
    # 덮어쓰기 확인: 아니오 → 그대로, 예 → 새로 씀
    srt = tmp / "시험 영상.ko.srt"
    srt.write_text("옛 내용", encoding="utf-8")
    asked = []
    QMessageBox.question = staticmethod(lambda *a, **k: (asked.append(a[2]), QMessageBox.No)[1])
    QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
    w.save_all(p, ask=True)
    ok("이미 있는 파일은 덮어쓰기 전에 물음 · ‘아니오’면 그대로", asked and "덮어" in asked[0] and srt.read_text(encoding="utf-8") == "옛 내용")
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    w.save_all(p, ask=True)
    ok("‘예’면 새 내용으로 저장", "거기 기분 좋아" in srt.read_text(encoding="utf-8-sig"))
    # 저장 경로로 원본 파일을 고르면 막음
    warned = []
    QMessageBox.warning = staticmethod(lambda *a, **k: (warned.append(a[2]), QMessageBox.No)[1])
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(media), ""))
    w.save_one("tr", ".srt")
    ok("저장 대화상자에서 원본 파일을 고르면 막고 안내", warned and "원본" in warned[-1] and sha(media) == h0)
    # 직접 고른 폴더 → 저장·재실행 유지
    d1 = tmp / "내 출력"
    d1.mkdir()
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(d1))
    w.pick_out()
    ok("출력 폴더를 고르면 설정에 저장", w.settings.value("job/out_dir") == str(d1) and w.out_for(p) == d1 and str(d1) in w.b_out.toolTip())
    w.save_all(p, ask=False)
    ok("고른 폴더에 저장", (d1 / "시험 영상.ko.srt").exists())
    # 없는·쓸 수 없는 폴더 → 안내, ‘아니오’면 저장 취소
    w.out_dir = "Q:\\없는 드라이브\\출력"
    warned.clear()
    QMessageBox.warning = staticmethod(lambda *a, **k: (warned.append(a[2]), QMessageBox.No)[1])
    ok("출력 폴더를 쓸 수 없으면 안내하고 ‘아니오’면 저장 취소", w.out_for(p) is None and warned and "쓸 수 없습니다" in warned[0], warned[:1])
    d2 = tmp / "새 출력"
    d2.mkdir()
    QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Yes)
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(d2))
    ok("‘예’면 다른 폴더를 골라 그곳으로 저장", w.out_for(p) == d2 and w.settings.value("job/out_dir") == str(d2))
    # 지정 폴더가 지워졌으면 다시 만든다(만들 수 있을 때)
    w.out_dir = str(tmp / "지워진 폴더")
    ok("지정한 폴더가 지워졌으면 다시 만들어 저장", w.out_for(p) == tmp / "지워진 폴더" and (tmp / "지워진 폴더").is_dir())
    w.out_dir = str(d2)
    w.settings.setValue("job/out_dir", str(d2))

    # ===== 3) 영역 크기: 마우스로 경계선 끌기 =====
    def drag(sp, dx, dy):
        """경계선을 마우스로 누르고 dx·dy 만큼 끈다. 끄는 동안 경계선이 움직이므로 좌표는 처음 위치 기준으로 다시 계산."""
        h = sp.handle(1)
        c = QPoint(h.width() // 2, h.height() // 2)
        start = h.pos() + c                                # 경계선 가운데(분할 영역 좌표)
        QTest.mousePress(h, Qt.LeftButton, Qt.NoModifier, c)
        for k in range(1, 6):
            QTest.mouseMove(h, start + QPoint(dx * k // 5, dy * k // 5) - h.pos())
            wait(20)
        QTest.mouseRelease(h, Qt.LeftButton, Qt.NoModifier, start + QPoint(dx, dy) - h.pos())
        wait(150)

    w.resize(2900, 1500)                                   # 끌 여유가 있게(시험 환경 글꼴은 실제보다 커서 영역 최소 크기가 큼)
    wait(300)
    want = {}
    for name, sp, dx, dy in (("가로 세 칸(왼쪽↔가운데)", w.split, 90, 0), ("왼쪽 파일↔설정", w.left_split, 0, -60),
                             ("표↔편집 영역", w.mid_split, 0, -70), ("재생↔파형", w.pv_split, 0, -50), ("작업↔진행 기록", w.v_split, 0, -60)):
        a = sp.sizes()
        drag(sp, dx, dy)
        b = sp.sizes()
        moved = b[0] - a[0]
        ok(f"경계선 마우스 끌기: {name}", abs(moved - (dx or dy)) <= 12, f"{a} → {b}")
        want[name] = (sp, b)
    hh = w.table.horizontalHeader()
    hh.resizeSection(gui.C_ST, 130)
    wait(100)
    ok("편집 영역은 끌어 키운 만큼 글자 상자도 커짐", w.edp.ed_tr.height() > 58, str(w.edp.ed_tr.height()))
    w.edp.b_fold.setChecked(True)
    wait(200)
    ok("편집 영역 접으면 빈자리 없이 표가 넓어짐", w.edp.height() <= w.edp.minimumSizeHint().height() + 2, f"{w.edp.height()}")
    w.edp.b_fold.setChecked(False)
    wait(200)
    w.mid_split.setSizes(want["표↔편집 영역"][1])
    w.resize(1500, 950)                                    # 다시 열 때와 같은 창 크기에서 저장값 비교
    wait(300)
    saved = {k: sp.sizes() for k, (sp, _b) in want.items()}
    w.close()
    wait(500)

    # ===== 4) 다시 실행하면 그대로 =====
    w = open_main()
    pairs_map = {"가로 세 칸(왼쪽↔가운데)": w.split, "왼쪽 파일↔설정": w.left_split, "표↔편집 영역": w.mid_split,
                 "재생↔파형": w.pv_split, "작업↔진행 기록": w.v_split}
    for k, sp in pairs_map.items():
        ok(f"재실행 후 크기 복원: {k}", all(abs(a - b) <= 2 for a, b in zip(sp.sizes(), saved[k])), f"{saved[k]} → {sp.sizes()}")
    ok("재실행 후 표 칸 너비 복원", w.table.columnWidth(gui.C_ST) == 130, str(w.table.columnWidth(gui.C_ST)))
    ok("재실행 후 출력 폴더 유지", w.out_dir == str(d2) and w.out_for(w.cur) == d2, w.out_dir)

    # ===== 5) 창 크기·해상도 변경 =====
    mw = w.minimumSizeHint()
    for W, H in ((1920, 1080), (1600, 900), (1366, 768), (1280, 720)):
        w.resize(W, H)
        wait(250)
        bad = []
        for k, sp in pairs_map.items():
            for i in range(sp.count()):
                c = sp.widget(i)
                if c.width() < c.minimumSizeHint().width() - 1 or c.height() < c.minimumSizeHint().height() - 1 or c.width() <= 0:
                    bad.append(f"{k}[{i}] {c.width()}x{c.height()} < {c.minimumSizeHint().width()}x{c.minimumSizeHint().height()}")
        sc = w.body_scroll
        need = sc.widget().minimumSizeHint()
        fits = (sc.viewport().width() >= need.width() or sc.horizontalScrollBar().maximum() > 0) and \
               (sc.viewport().height() >= need.height() or sc.verticalScrollBar().maximum() > 0)
        ok(f"창 {W}x{H}: 창이 그 크기(또는 최소 크기)로 줄고, 영역은 잘리거나 겹치지 않음(모자라면 스크롤)",
           w.width() == max(W, mw.width()) and w.height() == max(H, mw.height()) and not bad and fits,
           f"실제 창 {w.width()}x{w.height()} " + "; ".join(bad[:3]))
    ok("창 최소 높이가 작아 낮은 해상도에서도 세로가 잘리지 않음", mw.height() <= 200, f"최소 {mw.width()}x{mw.height()}(시험 환경 글꼴)")

    # ===== 6) 배치 초기화 =====
    w.resize(1500, 950)
    wait(200)
    w.reset_layout()
    wait(200)
    r = w.split.sizes()
    ok("배치 초기화: 가로 세 칸이 처음 비율(270:720:470)", abs(r[0] / sum(r) - 270 / 1460) < 0.03, str(r))
    ok("배치 초기화: 표 칸 너비도 처음대로", w.table.columnWidth(gui.C_ST) == 92, str(w.table.columnWidth(gui.C_ST)))
    ok("배치 초기화: 저장된 배치 지움", not w.settings.contains("window/split3"))
    ok("배치 초기화는 출력 폴더를 건드리지 않음", w.out_dir == str(d2))
    w.reset_out()
    ok("출력 폴더를 원본 폴더(기본)로 되돌리기", w.out_dir == "" and not w.settings.contains("job/out_dir") and w.out_for(w.cur) == media.parent)
    w.close()
    wait(300)
finally:
    if INI_BAK is not None:
        INI.write_bytes(INI_BAK)
    edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== 파형 삭제·출력 폴더·영역 크기 시험: {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
sys.exit(1 if bad else 0)
