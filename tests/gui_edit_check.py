"""자막 편집 기능 통합 시험(실제 화면 — 재생·파형이 실제로 돌아야 하므로 offscreen 아님).
실행: runtime\\python.exe tests\\gui_edit_check.py <시험 영상>
확인: Enter 줄바꿈 · Space(편집 중/아닐 때) · Ctrl+Z(편집칸 안/밖) · 추가·삭제·나누기·합치기·화자 · 되돌리기/다시 실행 반복 ·
검색→줄·재생 위치 · 시각 입력 이동 · 타임라인 끌기 · 소리 편집 · 자동 저장 후 다시 열기 · 원본 파일 그대로."""
import faulthandler
import hashlib
faulthandler.enable()
faulthandler.dump_traceback_later(90, exit=True)
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QAbstractItemView, QApplication  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui  # noqa: E402
from onmal.gui import C_EN, C_NUM, C_ST, C_TR, C_TXT, LineEditor, Main  # noqa: E402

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


tmp = Path(tempfile.mkdtemp(prefix="onmal_edit_"))
media = tmp / "시험 영상.mp4"
shutil.copy(sys.argv[1], media)
h0 = sha(media)
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)

w = Main()
w.resize(1500, 900)
w.show()
w.out_dir = str(tmp / "out")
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
T = w.table

# 1) Enter 줄바꿈 + Ctrl+Enter 확정 (인식+번역 단축키가 돌면 안 됨)
T.setCurrentCell(0, C_TR)
T.editItem(T.item(0, C_TR))
wait(200)
ed = T.findChild(LineEditor)
ok("번역 칸 여러 줄 편집기 열림", ed is not None)
ed.setFocus()
QTest.keyClick(ed, Qt.Key_End, Qt.ControlModifier)
QTest.keyClick(ed, Qt.Key_Return)
ed.insertPlainText("둘째 줄")              # 한글은 QTest.keyClicks 로 못 넣음(Qt 가 프로세스를 끝냄) → 글자 삽입
QTest.keyClick(ed, Qt.Key_Space)                      # 편집 중 Space = 공백
QTest.keyClicks(ed, "xyz")
QTest.keyClick(ed, Qt.Key_Z, Qt.ControlModifier)      # 편집칸 안 Ctrl+Z = 글자 되돌리기(자막 되돌리기 아님)
n_undo_inside = w.stack_for(p).index()
ed.insertPlainText("끝")
QTest.keyClick(ed, Qt.Key_Return, Qt.ControlModifier)
wait(300)
tr0 = w.files[p]["segments"][0]["tr"]
ok("Enter 로 줄바꿈 · 편집 중 Space 는 공백 · 칸 안 Ctrl+Z 는 글자만 되돌림", tr0.startswith("오늘 뭐 하고 있었어?\n") and tr0.endswith("끝") and "xyz" not in tr0, repr(tr0))
ok("칸 안 Ctrl+Z 가 자막 편집 기록을 되돌리지 않음", n_undo_inside == 1, str(n_undo_inside))
ok("편집 중 Ctrl+Enter 가 인식 작업을 시작하지 않음", w.proc is None)
ok("줄바꿈 뒤 시각·원문 유지", w.files[p]["segments"][0]["start"] == 10.0 and w.files[p]["segments"][0]["text"] == segs[0]["text"])
ok("두 줄은 자막 기준 안(경고 없음)", not [m for i, m in edit.check(w.files[p]["segments"]) if i == 0 and "줄" in m])

# 2) 편집 중이 아닐 때 Space = 재생/멈춤
T.setFocus()
T.selectRow(1)
st0 = w.player.mp.playbackState()
QTest.keyClick(T, Qt.Key_Space)
wait(800)
st1 = w.player.mp.playbackState()
QTest.keyClick(T, Qt.Key_Space)
wait(300)
ok("표에서 Space = 재생/멈춤", st0 != st1 and w.player.mp.playbackState() != st1, f"{st0}→{st1}→{w.player.mp.playbackState()}")
ok("표에서 Space 가 편집을 시작하지 않음", T.state() != QAbstractItemView.EditingState)

# 3) 편집칸 밖 Ctrl+Z / Ctrl+Y = 자막 되돌리기
QTest.keyClick(T, Qt.Key_Z, Qt.ControlModifier)
wait(300)
ok("Ctrl+Z 로 줄바꿈 편집 되돌림", w.files[p]["segments"][0]["tr"] == "오늘 뭐 하고 있었어?")
QTest.keyClick(T, Qt.Key_Y, Qt.ControlModifier)
wait(300)
ok("Ctrl+Y 로 다시 실행", w.files[p]["segments"][0]["tr"] == tr0)

# 4) 추가·삭제·나누기·합치기·화자 + 번호 재정렬
T.clearSelection()
T.selectRow(1)
print("줄 추가 전 선택", w.sel_rows(), flush=True)
w.insert_row(1)
wait(400)
eds = [e for e in T.findChildren(LineEditor) if e.isVisible()]
ok("새 줄은 바로 글자 편집 상태", T.state() == QAbstractItemView.EditingState and len(eds) == 1)
QTest.keyClick(eds[0], Qt.Key_Escape)
wait(200)
ok("Esc 로 편집 취소(새 줄은 빈 채 남음)", T.state() != QAbstractItemView.EditingState)
s = w.files[p]["segments"]
ok("아래에 줄 추가 → 5줄, 번호 재정렬", (len(s), T.rowCount(), T.item(4, C_NUM).text() if T.item(4, C_NUM) else None, s[2]["text"], s[3]["tr"]) == (5, 5, "5", "", "정말? 거짓말이지"), str((len(s), T.rowCount(), T.item(4, C_NUM).text() if T.item(4, C_NUM) else None, s[2].get("text"), s[3].get("tr"))))
ok("새 줄 자리", len(s) == 5 and T.rowCount() == 5 and T.item(4, C_NUM).text() == "5" and s[2]["text"] == "" and s[3]["tr"] == "정말? 거짓말이지")
ok("새 줄 시간은 앞뒤 줄 사이", s[1]["end"] <= s[2]["start"] < s[2]["end"] <= s[3]["start"])
T.selectRow(2)
QTest.keyClick(T, Qt.Key_Delete)
wait(300)
ok("Delete 로 줄 삭제 → 다시 4줄, 짝 유지", [x["tr"] for x in w.files[p]["segments"]][1:] == ["계속 집에 있었어.", "정말? 거짓말이지", "한 번 더 해 줘"], str([x["tr"] for x in w.files[p]["segments"]]))
T.selectRow(2)
w.split_row(False)
wait(300)
s = w.files[p]["segments"]
ok("가운데에서 나누기(원문·번역 각각 나뉨, 시각 이어짐)", len(s) == 5 and s[2]["end"] == s[3]["start"] and (s[2]["text"], s[3]["text"]) == ("本当に？", "嘘でしょう") and (s[2]["tr"], s[3]["tr"]) == ("정말?", "거짓말이지"), f"{s[2]['text']}|{s[3]['text']} / {s[2]['tr']}|{s[3]['tr']}")
T.selectRow(2)
w.merge_rows()
wait(300)
s = w.files[p]["segments"]
ok("다음 줄과 합치기(같은 화자 → 하이픈 없음)", len(s) == 4 and not s[2]["tr"].startswith("-") and s[2]["end"] == 23.0, s[2]["tr"])
T.clearSelection()
T.selectRow(0)
T.selectRow(1)
from PySide6.QtCore import QItemSelectionModel  # noqa: E402
T.selectionModel().select(T.model().index(0, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
w.merge_rows()
wait(300)
s = w.files[p]["segments"]
ok("다른 화자 두 줄 합치기 → 원문·번역 모두 '- ' 로 시작하는 화자별 줄", s[0]["text"] == "- 今日は何をしていたの？\n- ずっと家にいたよ。" and s[0]["tr"].startswith("- 오늘") and "\n- 계속 집에 있었어." in s[0]["tr"], repr(s[0]["text"]) + " / " + repr(s[0]["tr"]))
n_hist = w.stack_for(p).count()
for _ in range(n_hist - 1):
    w.undo.undo()
wait(300)
ok("끝까지 되돌리면 처음 자료와 같음", w.files[p]["segments"] == segs, f"{len(w.files[p]['segments'])}줄")
for _ in range(n_hist - 1):
    w.undo.redo()
wait(300)
ok("끝까지 다시 실행하면 마지막 상태", len(w.files[p]["segments"]) == 3 and w.files[p]["segments"][0]["text"].startswith("- "))
ok("화면 표와 데이터 일치", all(T.item(r, C_TR).text() == x.get("tr", "") and T.item(r, C_ST).text() == gui.ts(x["start"])
                              for r, x in enumerate(w.files[p]["segments"])) and T.rowCount() == len(w.files[p]["segments"]))

# 5) 검색 → 줄 선택 + 재생 위치
w.ed_find.setText("한 번 더")
w.run_find()
wait(800)
r = w.sel_rows()
ok("검색 결과로 줄 선택", r == [2], str(r))
ok("검색 결과 목록 표시(원문|번역)", w.results.isVisible() and "もう一回して  |  한 번 더 해 줘" in w.results.item(1).text())
ok("검색 결과로 재생 위치 이동", abs(w.player.mp.position() / 1000 - 30.0) < 0.15, f"{w.player.mp.position()}ms")
w.ed_find.setText("집")
w.cb_where.setCurrentIndex(1)                      # 원문에서만 → 없음
w.run_find()
ok("원문에서만 찾기(번역에만 있는 말은 안 나옴)", w.hits == [])
w.cb_where.setCurrentIndex(0)

# 6) 시각 입력 이동
w.ed_time.setText("0:00:20.500")
w.goto_time()
wait(800)
ok("시각 입력 → 재생 위치", abs(w.player.mp.position() - 20500) <= 100, f"{w.player.mp.position()}ms")
ok("시각 입력 → 그 시각 자막 선택", w.sel_rows() == [1], str(w.sel_rows()))
w.ed_time.setText("#3")
w.goto_time()
wait(500)
ok("#번호 입력 → 그 줄", w.sel_rows() == [2])

# 7) 타임라인: 자막 상자 끝을 끌어 길이 바꾸기 + 되돌리기
tl = w.wave.tl
tl.span, tl.t0 = 20.0, 15.0
tl.update()
wait(300)
s1 = w.files[p]["segments"][1]
y = int(tl.height() * 0.8)
x_end = int(tl.x_of(s1["end"]))
QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x_end, y))
QTest.mouseMove(tl, QPoint(x_end + int(tl.width() / 20), y))
QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x_end + int(tl.width() / 20), y))
wait(300)
new_end = w.files[p]["segments"][1]["end"]
ok("타임라인 끝 끌기 → 끝 시각 약 +1초", 0.8 < new_end - 23.0 < 1.2, f"{new_end}")
x_mid = int(tl.x_of(21.5))
QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x_mid, y))
QTest.mouseMove(tl, QPoint(x_mid - int(tl.width() * 7 / 20), y))
QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x_mid - int(tl.width() * 7 / 20), y))
wait(300)
s1 = w.files[p]["segments"][1]
ok("타임라인 가운데 끌기 → 줄 전체 약 -7초 이동(길이 유지)", abs(s1["start"] - 13.0) < 0.2 and abs((s1["end"] - s1["start"]) - (new_end - 20.0)) < 0.01, f"{s1['start']}~{s1['end']}")
ok("앞 줄과 겹침을 검사에서 알림", any(i == 0 and "겹침" in m for i, m in edit.check(w.files[p]["segments"])))
w.undo.undo()
w.undo.undo()
wait(300)
ok("타임라인 편집 되돌리기", w.files[p]["segments"][1]["start"] == 20.0 and w.files[p]["segments"][1]["end"] == 23.0)
w.player.seek_to(w.files[p]["segments"][1]["start"], play=False)
wait(800)
ok("줄 시작으로 이동 → 재생 위치 정확(±50ms)", abs(w.player.mp.position() - 20000) <= 50, f"{w.player.mp.position()}ms")
ok("재생 위치의 자막이 표에 선택됨", w.player.row == 1)

# 8) 소리 편집(비파괴) + 되돌리기 + 새 영상
w.on_audio_op("mute", 10.0, 12.0)
w.on_audio_op("gain-6", 20.0, 23.0)
wait(200)
ok("소리 편집 2개 기록", len(w.files[p]["audio_ops"]) == 2)
w.undo.undo()
ok("소리 편집 되돌리기", len(w.files[p]["audio_ops"]) == 1)
out = gui.media.remux_with_audio(str(media), w.files[p]["audio_ops"], tmp / "out" / "edited.mp4")
ok("소리 바꾼 새 영상 만들어짐", out.exists() and out != media)

# 9) 자동 저장 → 다시 열기
want = [dict(x) for x in w.files[p]["segments"]]
w.close()
wait(500)
ok("원본 영상은 바뀌지 않음", sha(media) == h0)
w2 = Main()
w2.add_files([str(media)])
wait(800)
ok("다시 열면 고친 내용 그대로", w2.files[str(media)]["segments"] == want and len(w2.files[str(media)]["audio_ops"]) == 1)
w2.close()
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== 편집 통합 시험: {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if bad else 0)
