"""Ver 1.10 시험(실제 화면): 파형 빈 곳(파형·자막 띠) 잡아 끌기 — 위치선 고정·파형 이동, 영상 실시간 동기, 튐 없음, 놓은 자리 유지, 확대·스크롤 ·
자막 상자 가운데 끌기 — 앞뒤 줄과 겹치지 않게 막기, 길이 유지, 끄는 동안 표 시각 실시간, 원문·번역·순서 유지, 되돌리기.
실행: runtime\\python.exe tests\\gui_wave_drag_check.py <시험 영상>"""
import faulthandler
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
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui  # noqa: E402
from onmal.gui import C_ST, Main  # noqa: E402

RES = []


def ok(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("통과 " if cond else "실패 ") + name + (f" — {detail}" if detail else ""), flush=True)


def wait(ms):
    t = time.time() + ms / 1000
    while time.time() < t:
        app.processEvents()
        time.sleep(0.01)


tmp = Path(tempfile.mkdtemp(prefix="onmal_wave_"))
media = tmp / "시험 영상.mp4"
shutil.copy(sys.argv[1], media)
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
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
wait(400)
S, st, tl, mp = (lambda: w.files[p]["segments"]), w.stack_for(p), w.wave.tl, w.player.mp
pairs = lambda: [(x["text"], x["tr"]) for x in S()]   # noqa: E731
yb, yw = int(tl.height() * 0.8), int(tl.height() * 0.3)

# ===== 1) 파형 빈 곳(자막 띠 포함) 잡아 끌기: 위치선은 누른 자리에 고정, 파형이 움직이고 그 시각이 재생 위치 =====
# (이름, y, 처음 t0, span, 누른 시각, 마우스를 옮길 시각(처음 화면 기준), 기대 시각, 기대 t0)
for name, y, t0, span, a, b, want_t, want_t0 in (
        ("자막 띠 빈 곳, 왼쪽으로 밀기", yb, 0.0, 40.0, 15.0, 11.0, 19.0, 4.0),
        ("파형 부분, 왼쪽으로 밀기", yw, 0.0, 40.0, 28.0, 24.0, 32.0, 4.0),
        ("확대·스크롤 상태(18~22초, 4초 폭) 자막 띠 빈 곳, 오른쪽으로 밀기", yb, 18.0, 4.0, 18.4, 19.6, 17.2, 16.8)):
    tl.t0, tl.span = t0, span
    tl.update()
    wait(150)
    X = lambda t: int(round((t - t0) / span * tl.width()))   # noqa: E731
    calls = []
    orig = w.player.seek_to
    w.player.seek_to = lambda t, play=True, _o=orig: (calls.append(t), _o(t, play))[1]
    xa = X(a)
    QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(xa, y))
    p0 = tl.pos
    seen, n = [], 30
    for k in range(1, n + 1):
        x = int(round(xa + (X(b) - xa) * k / n))
        QTest.mouseMove(tl, QPoint(x, y))
        w.on_pos_base(int(a * 1000))                    # 늦게 온 옛 위치 알림을 흉내(위치선을 되돌리면 안 됨)
        app.processEvents()
        seen.append((p0 - (x - xa) / tl.width() * span, tl.pos, tl.x_of(tl.pos)))
        time.sleep(0.005)
    QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(X(b), y))
    wait(900)
    w.player.seek_to = orig
    sign = 1 if want_t > a else -1
    ok(f"[{name}] 끄는 동안 위치선 시각 = 누른 시각 - 끈 거리(정확)", all(abs(e - q) < 1e-6 for e, q, _x in seen), f"최대 차이 {max(abs(e - q) for e, q, _x in seen):.4f}초")
    ok(f"[{name}] 끄는 동안 위치선은 누른 자리에 고정(±1px), 파형이 움직임", all(abs(px - xa) <= 1 for _e, _q, px in seen) and abs(tl.t0 - want_t0) < 0.05,
       f"t0 {tl.t0:.3f}")
    ok(f"[{name}] 한 방향으로만 움직이고 튀지 않음", all((seen[i][1] - seen[i - 1][1]) * sign >= -1e-9 for i in range(1, len(seen))))
    ok(f"[{name}] 놓은 뒤 파형·영상 위치 유지(±60ms)", abs(tl.pos - want_t) < 0.05 and abs(mp.position() / 1000 - tl.pos) <= 0.06 and abs(tl.t0 - want_t0) < 0.05,
       f"영상 {mp.position() / 1000:.3f} 위치선 {tl.pos:.3f}")
    ok(f"[{name}] 영상 이동 요청을 모아 보냄(마우스 {n}번 → 요청 {len(calls)}번, 마지막은 놓은 자리)",
       len(calls) < n and calls and abs(calls[-1] - (p0 - (X(b) - xa) / tl.width() * span)) < 1e-6, str(len(calls)))
    ok(f"[{name}] 구간 선택이 생기지 않음", tl.range == (-1.0, -1.0), str(tl.range))
    ok(f"[{name}] 자막 시각은 그대로", [(x["start"], x["end"]) for x in S()] == [(x["start"], x["end"]) for x in SEG])

# 파형 처음에 닿으면 더 못 밀고 위치선이 움직임(0초 아래로 안 감)
tl.t0, tl.span = 0.0, 40.0
tl.update()
wait(150)
X = lambda t: int(round(t / 40.0 * tl.width()))   # noqa: E731
QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(X(6.0), yw))
QTest.mouseMove(tl, QPoint(X(9.0), yw))
mid = (tl.pos, tl.t0)
QTest.mouseMove(tl, QPoint(X(16.0), yw))
QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(X(16.0), yw))
wait(500)
ok("파형 처음(0초)에 닿으면 파형은 멈추고 위치선이 움직임, 0초 아래로 안 감", abs(mid[0] - 3.0) < 0.05 and mid[1] == 0.0 and tl.pos == 0.0 and tl.t0 == 0.0,
   f"중간 {mid}, 끝 {tl.pos}")

# Shift+끌기는 여전히 구간 선택
tl.t0, tl.span = 0.0, 40.0
tl.update()
wait(100)
QTest.mousePress(tl, Qt.LeftButton, Qt.ShiftModifier, QPoint(int(tl.x_of(15.0)), yb))
QTest.mouseMove(tl, QPoint(int(tl.x_of(18.0)), yb))
QTest.mouseRelease(tl, Qt.LeftButton, Qt.ShiftModifier, QPoint(int(tl.x_of(18.0)), yb))
wait(200)
ok("Shift+끌기는 그대로 구간 선택", abs(tl.range[0] - 15.0) < 0.1 and abs(tl.range[1] - 18.0) < 0.1, str(tl.range))


# ===== 1-2) 구간 선택 해제(Ver 1.13): 빈 곳 클릭 = 해제, 끌기·자막 상자 클릭 = 유지 =====
def mark(a=15.0, b=18.0, y=None):
    y = yb if y is None else y
    QTest.mousePress(tl, Qt.LeftButton, Qt.ShiftModifier, QPoint(int(tl.x_of(a)), y))
    QTest.mouseMove(tl, QPoint(int(tl.x_of(b)), y))
    QTest.mouseRelease(tl, Qt.LeftButton, Qt.ShiftModifier, QPoint(int(tl.x_of(b)), y))
    wait(150)
    return tl.range[0] >= 0 and w.range[0] >= 0


def cleared():
    return tl.range == (-1.0, -1.0) and w.range == (-1.0, -1.0)


for name, y, t_click in (("구간 바깥 자막 띠 빈 곳", yb, 25.0), ("구간 바깥 파형 부분", yw, 5.0), ("구간 바로 옆 바깥", yb, 18.6)):
    tl.t0, tl.span = 0.0, 40.0
    tl.update()
    m = mark()
    QTest.mouseClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(t_click)), y))
    wait(300)
    ok(f"구간 표시 → {name} 클릭 → 해제(위치도 그 자리로)", m and cleared() and abs(tl.pos - t_click) < 0.1, f"{tl.range} 위치 {tl.pos:.2f}")
tl.t0, tl.span = 18.0, 4.0                                        # 확대·스크롤 상태
tl.update()
m = mark(18.5, 19.5)
QTest.mouseClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(19.8)), yb))   # 20초부터는 자막 상자
wait(300)
ok("확대·스크롤 상태에서도 빈 곳 클릭으로 해제", m and cleared(), str(tl.range))
tl.t0, tl.span = 0.0, 40.0
tl.update()
m = mark()
r0 = tl.range
QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(25.0)), yw))
QTest.mouseMove(tl, QPoint(int(tl.x_of(25.0)) - 60, yw))
QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(25.0)) - 60, yw))
wait(300)
ok("끌어서 파형을 밀 때는 구간 유지", m and tl.range == r0 and w.range == r0, str(tl.range))
tl.t0 = 0.0
tl.update()
QTest.mouseClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(21.5)), yb))
wait(300)
ok("자막 상자 클릭은 그 줄만 선택하고 구간 유지", tl.range == r0 and w.sel_rows() == [2], f"{tl.range} {w.sel_rows()}")
tl.setFocus()
cancel_calls = []
orig_cancel = w.cancel
w.cancel = lambda: cancel_calls.append(1)
QTest.keyClick(tl, Qt.Key_Escape)
wait(150)
ok("파형에서 Esc → 구간만 해제(창의 ‘작업 취소’ 단축키보다 먼저)", cleared())
w.cancel = orig_cancel
m = mark()
r0 = tl.range
for name, mod, y, tc in (("자막 띠", Qt.NoModifier, yb, 16.5), ("파형 부분", Qt.NoModifier, yw, 15.3), ("Shift+클릭", Qt.ShiftModifier, yb, 17.5)):
    QTest.mouseClick(tl, Qt.LeftButton, mod, QPoint(int(tl.x_of(tc)), y))
    wait(300)
    ok(f"구간 안쪽 클릭({name}) → 구간 유지, 위치만 그 자리로", m and tl.range == r0 and w.range == r0 and abs(tl.pos - tc) < 0.1, f"{tl.range} 위치 {tl.pos:.2f}")
QTest.mouseClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(25.0)), yb))
wait(300)
ok("안쪽 클릭 뒤에도 바깥 빈 곳 클릭으로 해제", cleared())
m = mark()
QTest.mouseClick(tl, Qt.LeftButton, Qt.ShiftModifier, QPoint(int(tl.x_of(25.0)), yb))
wait(300)
ok("구간 바깥 Shift+클릭으로 해제(전과 같음)", m and cleared())
m = mark()
m2 = mark(5.0, 8.0)
ok("구간을 다시 그리면 새 구간으로 바뀜", m and m2 and abs(tl.range[0] - 5.0) < 0.1 and abs(tl.range[1] - 8.0) < 0.1, str(tl.range))
QTest.mouseClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(25.0)), yb))
wait(300)
ok("다시 그린 구간도 빈 곳 클릭으로 해제", cleared())
ok("해제와 구간 선택은 자막 시각을 바꾸지 않음", [(x["start"], x["end"]) for x in S()] == [(x["start"], x["end"]) for x in SEG])


# ===== 2) 자막 상자 이동: 겹침 막기 =====
def drag_box(i, to_mid, t0=0.0, span=40.0, steps=20, check_live=None):
    tl.t0, tl.span = t0, span
    tl.update()
    wait(150)
    s = S()[i]
    mid = (s["start"] + s["end"]) / 2
    QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(mid)), yb))
    live = []
    for k in range(1, steps + 1):
        QTest.mouseMove(tl, QPoint(int(tl.x_of(mid + (to_mid - mid) * k / steps)), yb))
        wait(40)
        pv = tl.preview
        if pv:
            live.append((pv[1], pv[2], w.table.item(i, C_ST).text()))
    QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.x_of(to_mid)), yb))
    wait(400)
    return live


live = drag_box(1, 5.0)                                  # 2번 줄(12.5~14.0)을 왼쪽 멀리 → 앞 줄 끝 12.0 에서 멈춤
s1 = S()[1]
ok("왼쪽으로 끌면 앞 줄 끝(12.0)에서 멈춤", abs(s1["start"] - 12.0) < 1e-6 and abs(s1["end"] - 13.5) < 1e-6, f"{s1['start']}~{s1['end']}")
ok("끄는 동안 한 번도 앞 줄과 겹치지 않음", all(a >= 12.0 - 1e-9 for a, _b, _t in live), f"가장 앞 {min(a for a, _b, _t in live):.3f}")
ok("끄는 동안 길이 1.5초 유지", all(abs((b - a) - 1.5) < 1e-6 for a, b, _t in live))
ok("끄는 동안 표의 시작 시각이 실시간으로 같음", all(t == gui.ts(a) for a, _b, t in live))
ok("원문·번역 짝과 순서 유지", pairs() == [(x["text"], x["tr"]) for x in SEG])
ok("검사에서 겹침 없음", not any("겹침" in m for _, m in edit.check(S())))
st.undo()
wait(300)
ok("되돌리기 → 원래 자리(12.5~14.0)", (S()[1]["start"], S()[1]["end"]) == (12.5, 14.0))
st.redo()
wait(300)
ok("다시 하기 → 12.0~13.5", (S()[1]["start"], S()[1]["end"]) == (12.0, 13.5))
st.undo()
wait(300)

drag_box(1, 30.0)                                        # 오른쪽 멀리 → 다음 줄 시작 20.0 - 길이 1.5 = 18.5 에서 멈춤
s1 = S()[1]
ok("오른쪽으로 끌면 다음 줄 시작(20.0)에 닿는 곳(18.5~20.0)에서 멈춤", abs(s1["start"] - 18.5) < 1e-6 and abs(s1["end"] - 20.0) < 1e-6, f"{s1['start']}~{s1['end']}")
ok("다음 줄을 넘어가 순서가 바뀌지 않음", [x["text"] for x in S()] == [x["text"] for x in SEG])
st.undo()
wait(300)

drag_box(1, 16.0, t0=11.0, span=8.0)                     # 확대·스크롤 상태: 가운데 13.25 → 16.0 (겹침 없는 자유 이동)
s1 = S()[1]
ok("확대·스크롤 상태에서 이동 시간 정확(가운데 16.0 → 15.25~16.75, ±0.02초)", abs(s1["start"] - 15.25) < 0.02 and abs(s1["end"] - 16.75) < 0.02, f"{s1['start']}~{s1['end']}")
st.undo()
wait(300)
drag_box(1, 11.0, t0=11.0, span=4.0)                     # 확대(4초 폭)에서도 앞 줄 끝에서 멈춤
ok("확대 상태에서도 앞 줄 끝에서 멈춤", abs(S()[1]["start"] - 12.0) < 1e-6, f"{S()[1]['start']}")
st.undo()
wait(300)

drag_box(3, 50.0)                                        # 마지막 줄은 뒤쪽 제한 없음
ok("마지막 줄은 뒤로 자유롭게(길이 유지)", S()[3]["start"] > 33.0 and abs((S()[3]["end"] - S()[3]["start"]) - 3.0) < 1e-6, f"{S()[3]['start']}")
st.undo()
wait(300)
drag_box(0, -10.0)                                       # 첫 줄은 0초 밑으로 안 감
ok("첫 줄은 0초 아래로 안 감", S()[0]["start"] >= 0.0 and abs((S()[0]["end"] - S()[0]["start"]) - 2.0) < 1e-6, f"{S()[0]['start']}")
st.undo()
wait(300)

# 이미 겹쳐 있던 줄: 더 겹치는 쪽으로는 안 가고, 벌어지는 쪽으로는 감
before = edit.snap(w.files[p])
w.files[p]["segments"][1].update(start=11.5, end=13.0)
w.stack_for(p).push(edit.Snap(w, p, before, edit.snap(w.files[p]), "겹친 자료"))
wait(300)
drag_box(1, 5.0)
ok("이미 겹친 줄을 더 겹치는 쪽으로 끌면 그 자리(11.5)에 머묾", abs(S()[1]["start"] - 11.5) < 1e-6, f"{S()[1]['start']}")
drag_box(1, 15.0)
ok("벌어지는 쪽으로는 이동", S()[1]["start"] > 12.0, f"{S()[1]['start']}")
w.close()
wait(300)
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
shutil.rmtree(tmp, ignore_errors=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== 파형 끌기 탐색·겹침 막기 시험: {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
sys.exit(1 if bad else 0)
