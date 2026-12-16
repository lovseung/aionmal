"""Ver 1.4 전문 편집 기능 통합 시험(실제 화면).
실행: runtime\\python.exe tests\\gui_pro_check.py <시험 영상>
확인: 표 아래 편집 영역(불러오기·확정·되돌리기·Esc·Ctrl+Enter·±100ms·잘못된 시각) · Alt+↓ 확정 후 다음 줄 ·
편집 중 단축키 허용(Ctrl+Space·Alt+↓) · 커서에서 나누기 · F5·F9·F10·F11·F12·Ctrl+[ · F8 · 프레임 이동 · ms 표시 ·
선택 줄 표시(✎ 색 유지·왼쪽 막대) · 위치선 보간 · 2000줄 편집 속도 · 다시 열기."""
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
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui  # noqa: E402
from onmal.gui import C_NUM, C_TR, LineEditor, Main  # noqa: E402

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


tmp = Path(tempfile.mkdtemp(prefix="onmal_pro_"))
media = tmp / "시험 영상.mp4"
shutil.copy(sys.argv[1], media)
h0 = sha(media)
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
w = Main()
w.resize(1500, 950)
w.show()
w.add_files([str(media)])
wait(1500)
p = w.cur
segs = [{"start": 10.0, "end": 12.0, "text": "今日は何をしていたの？", "tr": "오늘 뭐 하고 있었어?", "lang": "ja", "spk": "A"},
        {"start": 12.5, "end": 14.0, "text": "ずっと家にいたよ。", "tr": "계속 집에 있었어.", "lang": "ja", "spk": "B"},
        {"start": 20.0, "end": 23.0, "text": "本当に？嘘でしょう", "tr": "정말? 거짓말이지", "lang": "ja", "spk": "A"},
        {"start": 30.0, "end": 33.0, "text": "もう一回して", "tr": "한 번 더 해 줘", "lang": "ja", "spk": "A"}]
before = edit.snap(w.files[p])
w.files[p]["segments"] = [dict(s) for s in segs]
w.files[p]["lang"], w.files[p]["tgt"] = "ja", "ko"
w.stack_for(p).push(edit.Snap(w, p, before, edit.snap(w.files[p]), "시험 자료"))
wait(300)
T, E, S = w.table, w.edp, lambda: w.files[p]["segments"]
st = w.stack_for(p)
mp = w.player.mp

# 1) 고른 줄이 편집 영역에 뜸
w.select_row(2)
wait(200)
ok("편집 영역에 고른 줄이 뜸", E.row == 2 and E.ed_tr.toPlainText() == "정말? 거짓말이지" and E.ed_st.text() == "00:00:20.000", E.lbl_row.text())

# 2) 입력 중에는 자료가 바뀌지 않고, 재생이 줄을 넘어가도 고른 줄이 그대로
E.ed_tr.setFocus()
E.ed_tr.moveCursor(E.ed_tr.textCursor().MoveOperation.End)
E.ed_tr.insertPlainText(" 진짜로")
n0 = st.index()
ok("입력 중에는 자료가 그대로(확정 전)", S()[2]["tr"] == "정말? 거짓말이지" and st.index() == n0)
w.on_play_row(3)
wait(100)
ok("편집 영역 입력 중 재생이 다음 줄로 가도 고른 줄 유지", w.sel_rows() == [2] and E.ed_tr.toPlainText().endswith("진짜로"))

# 3) Ctrl+Enter 확정(인식 작업 시작 안 함) → 되돌리기 1단계
QTest.keyClick(E.ed_tr, Qt.Key_Return, Qt.ControlModifier)
wait(300)
ok("편집 영역 Ctrl+Enter 로 확정, 인식 작업은 시작 안 함", S()[2]["tr"] == "정말? 거짓말이지 진짜로" and w.proc is None and st.index() == n0 + 1)
ok("확정한 줄에 ✎ 표시", S()[2].get("edited") is True and "✎" in T.item(2, 6).text())
ok("편집 영역에서 Enter 줄바꿈 가능(Ctrl 없이)", (E.ed_tr.setFocus(), QTest.keyClick(E.ed_tr, Qt.Key_Return), "\n" in E.ed_tr.toPlainText())[2])

# 4) Esc = 고치기 전으로(작업 취소 단축키가 뜨지 않음)
QTest.keyClick(E.ed_tr, Qt.Key_Escape)
wait(100)
ok("편집 영역 Esc 로 고치기 전으로", E.ed_tr.toPlainText() == "정말? 거짓말이지 진짜로" and not E.dirty())

# 5) Alt+↓ = 확정하고 다음 줄
E.ed_tr.moveCursor(E.ed_tr.textCursor().MoveOperation.End)
E.ed_tr.insertPlainText("!")
QTest.keyClick(E.ed_tr, Qt.Key_Down, Qt.AltModifier)
wait(400)
ok("Alt+↓ 로 확정하고 다음 줄", S()[2]["tr"].endswith("!") and w.sel_rows() == [3] and E.row == 3, f"{w.sel_rows()} {S()[2]['tr']!r}")
QTest.keyClick(E.ed_tr, Qt.Key_Up, Qt.AltModifier)
wait(400)
ok("Alt+↑ 로 앞 줄", w.sel_rows() == [2] and E.row == 2)

# 6) Ctrl+Z 로 편집 영역 고침 되돌리기
T.setFocus()
QTest.keyClick(T, Qt.Key_Z, Qt.ControlModifier)
wait(300)
ok("편집 영역 고침도 Ctrl+Z 로 되돌림(편집 영역에도 반영)", S()[2]["tr"] == "정말? 거짓말이지 진짜로" and E.ed_tr.toPlainText() == S()[2]["tr"], f"{S()[2]['tr']!r} / {E.ed_tr.toPlainText()!r} 선택 {w.sel_rows()} 영역 {E.row}")

# 7) ±100ms 단추·잘못된 시각
w.select_row(1)
wait(100)
E.nudged.emit("end", 100)
wait(300)
ok("끝 +100ms", abs(S()[1]["end"] - 14.1) < 1e-6 and E.ed_en.text() == "00:00:14.100", f"{S()[1]['end']} {E.ed_en.text()} 영역 {E.row}")
E.ed_st.setText("가나다")
E.committed.emit()
wait(200)
ok("잘못된 시각은 반영하지 않고 원래 값으로", S()[1]["start"] == 12.5 and E.ed_st.text() == "00:00:12.500", f"{S()[1]['start']} {E.ed_st.text()}")
E.ed_st.setText("00:00:15.000")
E.committed.emit()
wait(200)
ok("끝보다 늦은 시작은 거부", S()[1]["start"] == 12.5)

# 8) 커서에서 나누기(Ctrl+Alt+V): 번역 커서 위치에서, 재생 위치가 줄 밖이면 글자 비율
w.select_row(0)
wait(200)
mp.setPosition(0)
wait(200)
E.ed_tr.setFocus()
c = E.ed_tr.textCursor()
c.setPosition(len("오늘 뭐"))
E.ed_tr.setTextCursor(c)
QTest.keyClick(E.ed_tr, Qt.Key_V, Qt.ControlModifier | Qt.AltModifier)
wait(400)
ok("Ctrl+Alt+V 커서 위치에서 번역 나눔", len(S()) == 5 and S()[0]["tr"] == "오늘 뭐" and S()[1]["tr"] == "하고 있었어?", f"{[x['tr'] for x in S()[:2]]}")
ok("나눈 두 줄 시각이 이어짐", S()[0]["end"] == S()[1]["start"] and 10 < S()[0]["end"] < 12, f"영역 {E.row} 선택 {w.sel_rows()} 줄 {len(S())}")
T.setFocus()
QTest.keyClick(T, Qt.Key_Z, Qt.ControlModifier)
wait(300)
ok("나누기 되돌림", len(S()) == 4)

# 9) 표 안 편집기: Alt+↓ 가 확정 후 다음 줄, Ctrl+Space 는 재생(글자 안 들어감)
w.select_row(0)
wait(100)
T.setCurrentCell(0, C_TR)
T.editItem(T.item(0, C_TR))
ed = None
for _ in range(20):
    wait(100)
    ed = next((x for x in T.findChildren(LineEditor) if x.isVisible()), None)
    if ed:
        break
ed.setFocus()
ed.insertPlainText("~")
s0 = mp.playbackState()
QTest.keyClick(ed, Qt.Key_Space, Qt.ControlModifier)
wait(500)
s1 = mp.playbackState()
QTest.keyClick(ed, Qt.Key_Space, Qt.ControlModifier)
wait(300)
ok("표 편집 중 Ctrl+Space 로 재생/멈춤", s0 != s1 and "~" in ed.toPlainText() and " " not in ed.toPlainText()[-2:], f"{s0}->{s1}")
QTest.keyClick(ed, Qt.Key_Down, Qt.AltModifier)
wait(400)
ok("표 편집 중 Alt+↓ 로 확정하고 다음 줄", S()[0]["tr"].endswith("~") and w.sel_rows() == [1], f"{w.sel_rows()} {S()[0]['tr']!r}")

# 10) 타이밍 키: 고른 줄 기준
if mp.playbackState() == type(mp).PlaybackState.PlayingState:
    mp.pause()
w.select_row(2)
wait(100)
mp.setPosition(19500)
wait(300)
T.setFocus()
QTest.keyClick(T, Qt.Key_F11)
wait(300)
ok("F11 = 지금 위치를 고른 줄 시작으로", abs(S()[2]["start"] - mp.position() / 1000) < 0.002, f"{S()[2]['start']} {mp.position()}")
mp.setPosition(23400)
wait(300)
QTest.keyClick(T, Qt.Key_BracketRight, Qt.ControlModifier)
wait(300)
ok("Ctrl+] = 고른 줄 끝(재생 중인 줄이 아니라)", abs(S()[2]["end"] - mp.position() / 1000) < 0.002, f"{S()[2]['end']}")
mp.setPosition(22800)
wait(300)
QTest.keyClick(T, Qt.Key_F10)
wait(400)
ok("F10 = 끝 지정 후 다음 줄", abs(S()[2]["end"] - 22.8) < 0.05 and w.sel_rows() == [3], f"{S()[2]['end']} {w.sel_rows()}")
old = [(x["start"], x["end"]) for x in S()]
mp.setPosition(31000)
wait(300)
QTest.keyClick(T, Qt.Key_F9)
wait(300)
dt = S()[3]["start"] - old[3][0]
ok("F9 = 시작 지정하고 그 뒤 줄 전부 같은 만큼", abs(dt - (mp.position() / 1000 - 30.0)) < 0.002 and S()[2]["start"] == old[2][0], f"{dt:.3f}")
QTest.keyClick(T, Qt.Key_Z, Qt.ControlModifier)
wait(300)
ok("F9 되돌림", [(x["start"], x["end"]) for x in S()] == old)
w.select_row(1)
wait(100)
QTest.keyClick(T, Qt.Key_F5)
wait(600)
ok("F5 = 고른 줄 처음부터 재생", mp.playbackState() == type(mp).PlaybackState.PlayingState and 12.4 <= mp.position() / 1000 < 14.5, f"{mp.position()} {mp.playbackState()} 선택 {w.sel_rows()}")

# 11) 위치선 보간: 재생 중 위치선 값이 위치 알림보다 자주 바뀜
seen, pos_ev = set(), []
mp.positionChanged.connect(pos_ev.append)
t_end = time.time() + 0.6
while time.time() < t_end:
    app.processEvents()
    seen.add(round(w.wave.tl.pos, 3))
    time.sleep(0.005)
mp.positionChanged.disconnect(pos_ev.append)
ok("재생 중 위치선이 부드럽게(위치 알림보다 자주) 움직임", len(seen) > len(pos_ev) + 5, f"위치선 {len(seen)}번 · 알림 {len(pos_ev)}번")
mp.pause()
wait(300)

# 12) 프레임 이동 · ms 표시
fps = w.player.fps()
p0 = mp.position()
QTest.keyClick(T, Qt.Key_Period)
wait(300)
p1 = mp.position()
QTest.keyClick(T, Qt.Key_Comma)
wait(300)
ok(f". / , = 한 프레임({fps:g}fps) 앞뒤", abs((p1 - p0) - 1000 / fps) <= 2 and abs(mp.position() - p0) <= 2, f"{p0}->{p1}->{mp.position()}")
ok("플레이어 시각 밀리초 표시", len(w.player.lbl_t.text()) == 12 and w.player.lbl_t.text()[8] == ".", w.player.lbl_t.text())

# 13) F8 다음 문제 줄
w.files[p]["segments"][3]["start"] = 22.0                    # 2번과 겹치게(자료 직접 → 표 다시 그림)
w.fill_table()
w.select_row(0)
wait(200)
bad = sorted({i for i, _ in edit.check(S())})
QTest.keyClick(T, Qt.Key_F8)
wait(200)
ok("F8 = 다음 문제 줄", w.sel_rows() == [next(i for i in bad if i > 0)], f"{bad} {w.sel_rows()}")

# 14) 선택 줄 표시: ✎ 칸 색이 선택돼도 보이고, 왼쪽 막대
w.select_row(0)
wait(300)
img = T.viewport().grab().toImage()
rc = T.visualItemRect(T.item(0, C_TR))
px = QColor(img.pixel(rc.center().x(), rc.top() + 3))
edc, sel = QColor(w.colors["edit"]), QColor(w.colors["sel"])
dist = lambda a, b: abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())  # noqa: E731
ok("선택돼도 ✎(직접 고침) 칸 색이 남음", dist(px, sel) > 20 and dist(px, edc) < dist(sel, edc), f"{px.name()} 선택 {sel.name()} 고침 {edc.name()}")
rn = T.visualItemRect(T.item(0, C_NUM))
bar = QColor(img.pixel(rn.left() + 1, rn.center().y()))
ok("선택 줄 왼쪽 막대", dist(bar, QColor(w.colors["accent"])) < 40, bar.name())

# 15) 2000줄 편집 1회 속도(바뀐 줄만 갱신)
big = [{"start": i * 2.0, "end": i * 2.0 + 1.5, "text": f"せりふ{i}", "tr": f"대사 {i}", "lang": "ja"} for i in range(2000)]
before = edit.snap(w.files[p])
w.files[p]["segments"] = big
w.stack_for(p).push(edit.Snap(w, p, before, edit.snap(w.files[p]), "2000줄"))
wait(800)
w.select_row(1000)
wait(200)
t0 = time.perf_counter()
w.apply(lambda sg, _d: sg[1000].update(tr="고침", edited=True), "속도 시험", 1000)
w.fill_table(keep_row=1000)
dt = (time.perf_counter() - t0) * 1000
ok("2000줄에서 한 줄 고침 후 표 갱신 100ms 미만", dt < 100 and T.item(1000, C_TR).text() == "고침", f"{dt:.0f}ms")
t0 = time.perf_counter()
st.undo()
w.fill_table()
dt = (time.perf_counter() - t0) * 1000
ok("2000줄 되돌리기 후 표 갱신 100ms 미만", dt < 100 and T.item(1000, C_TR).text() == "대사 1000", f"{dt:.0f}ms")

# 16) 다시 열기
st.undo()
wait(500)
want = [dict(x) for x in S()]
w.close()
wait(500)
ok("원본 영상은 바뀌지 않음", sha(media) == h0)
w2 = Main()
w2.add_files([str(media)])
wait(800)
ok("다시 열면 고친 내용 그대로", w2.files[str(media)]["segments"] == want)
w2.close()
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== 전문 편집 시험: {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if bad else 0)
