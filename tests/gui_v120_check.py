"""Ver 1.20 시험(실제 화면): 파형 세로 크기(설정 기억·시간 불변) · 재생 중인 줄 표시(고른 줄과 구분) ·
자막 시간 겹침 방지(표·편집 영역·파형 끌기·전체 이동·반복 편집) · 파형에서 새 자막 추가 후 바로 입력.
실행: runtime\\python.exe tests\\gui_v120_check.py <시험 영상>"""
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


tmp = Path(tempfile.mkdtemp(prefix="onmal_v120_"))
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
    wait(500)
    S, st, tl = (lambda: w.files[p]["segments"]), w.stack_for(p), w.wave.tl
    times = lambda: [(x["start"], x["end"]) for x in S()]   # noqa: E731

    # ===== 2) 파형 세로 크기 =====
    tl.set_vzoom(1.0)
    t_before, t0_before, span_before = times(), tl.t0, tl.span
    w.wave.b_vup.click()
    w.wave.b_vup.click()
    ok("파형 크기 + 두 번 → 1.5배·2배 순서로 커짐", tl.vzoom == 2.0, f"{tl.vzoom}")
    ok("배율 글자 표시", w.wave.lb_vz.text() == "파형 2배", w.wave.lb_vz.text())
    ok("설정 파일에 저장", float(w.settings.value("wave/vzoom")) == 2.0)
    tl.setFocus()
    QTest.qWait(50)
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QWheelEvent
    ev = QWheelEvent(QPointF(50, 20), tl.mapToGlobal(QPointF(50, 20)), QPoint(), QPoint(120, 0), Qt.NoButton, Qt.AltModifier,
                     Qt.NoScrollPhase, False)            # Windows 는 Alt+휠을 가로 휠로 보냄
    app.sendEvent(tl, ev)
    ok("Alt+휠(가로 값으로 옴)로 한 단계 커짐", tl.vzoom == 3.0, f"{tl.vzoom}")
    for _ in range(20):
        w.wave.b_vup.click()
    ok("최대 16배에서 멈춤", tl.vzoom == 16.0)
    img_big = tl.grab().toImage()
    ok("크기를 바꿔도 자막 시간·보이는 범위 그대로", times() == t_before and (tl.t0, tl.span) == (t0_before, span_before))
    for _ in range(20):
        w.wave.b_vdn.click()
    ok("최소 0.5배에서 멈춤", tl.vzoom == 0.5)
    w.wave.lb_vz.mouseDoubleClickEvent(None)
    ok("배율 글자 두 번 누르기 → 1배", tl.vzoom == 1.0)
    w.wave.b_vup.click()
    s2 = QSettings(str(ini), QSettings.IniFormat)
    ok("껐다 켠 것처럼 새 설정 파일 객체로 읽어도 1.5배", float(s2.value("wave/vzoom")) == 1.5)
    from onmal.wave import WavePanel
    wp = WavePanel(s2)
    ok("새 파형 화면이 저장된 배율(1.5배)로 시작", wp.tl.vzoom == 1.5 and wp.lb_vz.text() == "파형 1.5배")
    wp.deleteLater()

    # ===== 3) 재생 중인 줄 표시 =====
    d = w.table.itemDelegate()
    w.select_row(0, seek=False)
    w.on_play_row(2)
    wait(200)
    ok("재생 줄 번호가 대리자에 기록", isinstance(d, MultiLineDelegate) and d.play_row == 2)
    w.select_row(0, seek=False)                     # 멈춘 뒤 다른 줄을 고름
    wait(200)
    img = w.table.viewport().grab().toImage()
    img.save(str(Path(sys.argv[2]) / "v120_play_row.png")) if len(sys.argv) > 2 else None
    dpr = img.devicePixelRatio()                                                   # 화면 배율(125% 등): 논리 좌표 → 그림 픽셀
    tb = w.table
    xc = tb.columnViewportPosition(C_TR) + tb.columnWidth(C_TR) // 2
    yt = lambda r: tb.rowViewportPosition(r) + 1                                   # noqa: E731
    ym = lambda r: tb.rowViewportPosition(r) + tb.rowHeight(r) // 2                # noqa: E731
    px = lambda x, y: QColor(img.pixel(int(x * dpr), int(y * dpr)))               # noqa: E731
    yel = px(xc, yt(2) + 0.5)
    top0 = px(xc, yt(0) + 0.5)
    ok("재생 줄 위 테두리가 노란색", yel.red() > 200 and yel.green() > 160 and yel.blue() < 90, yel.name())
    ok("고른 줄(0번)은 노란 테두리가 아님(구분됨)", not (top0.red() > 200 and top0.green() > 160 and top0.blue() < 90), top0.name())
    ok("고른 줄은 0번 그대로", w.sel_rows() == [0])
    mid2 = px(xc - 30, ym(2))
    other = px(xc - 30, ym(3))
    ok("재생 줄 바탕이 다른 줄보다 밝음(대비)", mid2.lightness() > other.lightness(), f"{mid2.name()} vs {other.name()}")
    w.on_play_row(-1)

    # ===== 5) 겹침 방지 =====
    # 표: 1번 끝을 2번 안(13.0)으로 → 2번 시작(12.5)은 그대로, 1번 끝을 12.5-간격으로
    w.table.item(0, C_EN).setText("00:00:13.000")
    wait(300)
    ok("표: 끝을 다음 줄 안으로 → 다음 줄 시작 그대로·끝이 당겨짐", S()[1]["start"] == 12.5 and S()[0]["end"] == round(12.5 - edit.RULES["min_gap"], 3), str(times()[:2]))
    st.undo()
    wait(300)
    ok("되돌리기 한 번에 원래대로", times() == [(x["start"], x["end"]) for x in SEG])
    # 표: 끝을 시작보다 앞으로 → 거부
    w.table.item(2, C_EN).setText("00:00:19.000")
    wait(300)
    ok("표: 끝 < 시작(역전) 거부, 그대로", times() == [(x["start"], x["end"]) for x in SEG])
    # 표: 3번 시작을 2번 안(13.0)으로 → 2번(12.5~14.0)은 0.5초 못 남으므로 3번 시작을 2번 끝 뒤로
    w.table.item(2, C_ST).setText("00:00:13.000")
    wait(300)
    ok("표: 시작을 앞 줄 안으로(앞 줄이 짧음) → 이 줄 시작을 앞 줄 끝 뒤로", S()[1]["end"] == 14.0 and S()[2]["start"] == round(14.0 + edit.RULES["min_gap"], 3), str(times()))
    st.undo()
    wait(300)
    # 편집 영역: 4번 시작을 21.0 으로(3번 20~23 은 0.5초 넘게 남음) → 3번 끝을 줄임
    w.select_row(3, seek=False)
    wait(200)
    w.edp.ed_st.setText("00:00:21.000")
    w.commit_panel()
    wait(300)
    ok("편집 영역: 시작을 앞 줄 안으로 → 앞 줄 끝을 줄임", S()[3]["start"] == 21.0 and S()[2]["end"] == round(21.0 - edit.RULES["min_gap"], 3), str(times()))
    ok("작업 기록에 자동으로 맞춘 내용 알림", "겹치지 않게 맞춤" in w.logbox.toPlainText())
    st.undo()
    wait(300)
    # 파형: 1번 상자 끝을 다음 줄 너머(16초)까지 끌기 → 다음 줄 시작 앞에서 멈춤
    tl.t0, tl.span = 0.0, 40.0
    tl.update()
    wait(150)
    X = lambda t: int(round(t / 40.0 * tl.width()))   # noqa: E731
    yb = int(tl.height() * 0.8)
    QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(X(12.0), yb))
    for t in (12.5, 13.5, 15.0, 16.0):
        QTest.mouseMove(tl, QPoint(X(t), yb))
    prev_preview = tl.preview
    QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(X(16.0), yb))
    wait(400)
    ok("파형: 끝 끌기는 다음 줄 시작 앞에서 멈춤(미리보기 = 결과)", S()[0]["end"] < S()[1]["start"] and prev_preview and abs(prev_preview[2] - S()[0]["end"]) < 1e-6,
       f"{times()[:2]} 미리보기 {prev_preview}")
    st.undo()
    wait(300)
    # 전체 이동 후에도 겹침 없음
    w.apply(lambda sg, _d: edit.shift_fit(sg, [1], 1.5), "시험 이동")
    wait(300)
    ok("고른 줄 이동이 다음 줄과 겹치면 끝을 당김", no_overlap(S()), str(times()))
    st.undo()
    wait(300)
    # 반복 편집
    import random
    rnd = random.Random(3)
    for _ in range(60):
        i = rnd.randrange(len(S()))
        a = S()[i]["start"] + rnd.uniform(-4, 4)
        w.on_timeline_timing(i, round(max(0, a), 3), round(max(0, a) + rnd.uniform(0.2, 6), 3))
    wait(400)
    ok("파형 시간 편집 60번 반복 뒤에도 겹침·역전 없음", no_overlap(S()), str(times()))
    ok("반복 편집 뒤에도 글자·순서 그대로", [(x["text"], x["tr"]) for x in S()] == [(x["text"], x["tr"]) for x in SEG])
    while st.canUndo() and st.index() > 1:
        st.undo()
    wait(300)
    ok("되돌리기로 시험 자료 상태 복원", times() == [(x["start"], x["end"]) for x in SEG], str(times()))

    # ===== 6) 파형에서 새 자막 추가 + 바로 입력 =====
    n0 = len(S())
    tl.range = (16.0, 18.0)
    tl.setFocus()
    QTest.keyClick(tl, Qt.Key_Insert)
    wait(500)
    new = [x for x in S() if x["start"] == 16.0]
    ok("구간(16~18초) + Insert → 새 줄 추가", len(S()) == n0 + 1 and new and new[0]["end"] == 18.0, str(times()))
    i_new = next(k for k, x in enumerate(S()) if x["start"] == 16.0)
    ok("새 줄은 시간 순서 자리(3번째)", i_new == 2)
    ok("표의 번역 칸이 바로 입력 상태로 열림", w.table.state() == QAbstractItemView.EditingState and w.table.currentRow() == i_new and w.table.currentColumn() == C_TR)
    fw = tb.viewport().findChild(gui.LineEditor)          # 시험 환경은 창이 활성화되지 않아 focusWidget 이 비어 있을 수 있음
    ok("입력 칸(편집기)이 만들어짐", fw is not None)
    fw.insertPlainText("새로 넣은 대사")                   # 한글은 QTest.keyClicks 로 못 넣음(Qt 가 프로세스를 끝냄, gui_edit_check 참고)
    QTest.keyClicks(fw, " ok")
    QTest.keyClick(fw, Qt.Key_Return, Qt.ControlModifier)
    wait(400)
    ok("입력한 글자가 새 줄 번역으로 저장", S()[i_new]["tr"] == "새로 넣은 대사 ok" and S()[i_new]["text"] == "", repr(S()[i_new]))
    ok("새 줄 추가 후에도 겹침 없음", no_overlap(S()))
    # 구간 없이 재생 위치에서 Insert → 2초, 다음 줄과 겹치면 끝을 당김
    tl.range = (-1.0, -1.0)
    tl.pos = 28.8
    tl.setFocus()
    QTest.keyClick(tl, Qt.Key_Insert)
    wait(500)
    k = next(j for j, x in enumerate(S()) if x["start"] == 28.8)
    ok("구간 없이 Insert → 재생 위치부터, 다음 줄(30초) 앞에서 끝남", S()[k]["end"] == round(30.0 - edit.RULES["min_gap"], 3) and no_overlap(S()), str(S()[k]))
    ok("이 줄도 바로 입력 상태", w.table.state() == QAbstractItemView.EditingState and w.table.currentRow() == k)
    QTest.keyClick(tb.viewport().findChild(gui.LineEditor), Qt.Key_Escape)
    wait(200)
    # 오른쪽 메뉴의 '여기에 새 자막'과 같은 경로(빈 곳 36초)
    w.on_audio_op("newhere", 36.0, 36.0)
    wait(500)
    ok("메뉴 '여기에 새 자막 추가' → 36~38초 새 줄", (36.0, 38.0) in times())
    QTest.keyClick(tb.viewport().findChild(gui.LineEditor), Qt.Key_Escape)
    wait(200)
    m = len(S())
    st.undo()
    wait(300)
    ok("새 자막 추가도 Ctrl+Z 한 번으로 되돌림", len(S()) == m - 1)
    w.close()
    wait(300)
finally:
    edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== Ver 1.20 편집기 시험: {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
sys.exit(1 if bad else 0)
