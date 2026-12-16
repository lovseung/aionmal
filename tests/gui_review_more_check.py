"""Ver 1.19 시험(실제 교정 모델, 기본 Gemma 4 12B): 교정 창 개선 6가지.
① 교정안 직접 고치기 ② 교정 중 먼저 적용 ③ 멈춘 뒤 창을 다시 열어 이어서 교정 ④ 수위 낱말 사용자 목록
⑤ 스타일 비교 ⑥ 화자 분리 결과를 문맥 정리에 사용. 원문·시각·줄 수 보존과 되돌리기도 함께 본다.
실행: runtime\\python.exe tests\\gui_review_more_check.py"""
import faulthandler
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
faulthandler.dump_traceback_later(2400, exit=True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui, review, review_ui, subtitle  # noqa: E402
from onmal.review_ui import ReviewDialog  # noqa: E402

RES = []


def ok(name, cond, detail=""):
    RES.append(bool(cond))
    print(("통과 " if cond else "실패 ") + name + (f" — {detail}" if detail else ""), flush=True)


def wait(ms):
    t = time.time() + ms / 1000
    while time.time() < t:
        app.processEvents()
        time.sleep(0.02)


D = [("ミキさん、今日も綺麗だね。", "미키 씨, 오늘도 예쁘네", "SPEAKER_00"),
     ("やめてください、タクヤさん。", "그만하세요, 타쿠야 씨", "SPEAKER_01"),
     ("冗談じゃないよ。本気だよ。", "농담이야. 장난이야", "SPEAKER_00"),
     ("夫がもうすぐ帰ってきます。", "남편이 곧 돌아와요", "SPEAKER_01"),
     ("じゃあ、急がないとね。", "그럼 서둘러야겠네", "SPEAKER_00"),
     ("嘘でしょ。", "거짓말이지?\n그는 창밖을 바라보며 조용히 웃었다\n비가 내리기 시작했고", "SPEAKER_01"),
     ("おまんこ、もうびしょびしょだよ", "거기 벌써 흠뻑 젖었네", "SPEAKER_00"),
     ("お願いだから、帰って。", "제발 부탁이니까 돌아가", "SPEAKER_01"),
     ("ちんぽ舐めろよ、早く", "빨리 그거 입에 넣어", "SPEAKER_00"),
     ("困ります、本当に。", "곤란해요, 정말로", "SPEAKER_01"),
     ("君も本当は嫌じゃないんだろ？", "너도 사실은 싫지 않잖아?", "SPEAKER_00"),
     ("そんなこと…ありません。", "그런 거… 아니에요", "SPEAKER_01")]
D = D + [(t, k, s) for t, k, s in D]          # 24줄 = 묶음 2개 이상(이어서 교정 시험)
tmp = Path(tempfile.mkdtemp(prefix="onmal_review2_"))
src = tmp / "대화2.srt"
src.write_text("".join(f"{i + 1}\n{subtitle._ts(i * 3, ',')} --> {subtitle._ts(i * 3 + 2.5, ',')}\n{t}\n\n" for i, (t, _k, _s) in enumerate(D)), encoding="utf-8")
edit.project_file(gui.PROJ, str(src)).unlink(missing_ok=True)
words_bak = review_ui.WORDS.read_bytes() if review_ui.WORDS.exists() else None

w = gui.Main()
w.resize(1500, 950)
w.show()
w.add_files([str(src)])
wait(400)
p = str(src)
w.flist.setCurrentRow(list(w.files).index(p))
wait(300)
before = edit.snap(w.files[p])
for s, (_t, k, sp) in zip(w.files[p]["segments"], D):
    s["tr"], s["spk"] = k, sp
w.files[p]["tgt"] = "ko"
w.stack_for(p).push(edit.Snap(w, p, before, edit.snap(w.files[p]), "시험 번역"))
wait(300)
S = lambda: w.files[p]["segments"]   # noqa: E731
frozen = lambda: [(s["start"], s["end"], s["text"]) for s in S()]   # noqa: E731
base = frozen()
tr0 = [s["tr"] for s in S()]
NOTES = "- 타쿠야 [SPEAKER_00]: 남자, 미키에게 반말\n- 미키 [SPEAKER_01]: 여자, 타쿠야에게 존댓말"


def run_job(dlg, limit=900):
    t0 = time.time()
    while dlg.job is not None and time.time() - t0 < limit:
        wait(200)
    return time.time() - t0


# ===== ⑥ 화자 분리 결과로 문맥 정리 =====
dlg = ReviewDialog(w, None)
dlg.show()
dlg.notes.setPlainText("")
dlg.start("notes")
sec = run_job(dlg)
notes = dlg.notes.toPlainText()
ok(f"⑥ 화자 번호가 든 문맥 정리({sec:.0f}초): 인물 옆에 화자 번호", "SPEAKER_00" in notes and "SPEAKER_01" in notes, notes.replace("\n", " / ")[:220])
dlg.notes.setPlainText(NOTES)

# ===== ② 교정 중 먼저 적용 + ③ 멈춤 =====
first = {}


def on_found(_s):
    if not first:                          # 첫 묶음 제안이 나오자마자: 먼저 적용하고 멈춤
        first["t"] = True
        first["apply_enabled"] = dlg.b_apply.isEnabled()
        dlg.job.stop = True


dlg.start("review", resume=False)
dlg.job.found.connect(on_found, Qt.DirectConnection)     # 작업 스레드에서 바로(화면 쪽 신호는 늦게 도착)
run_job(dlg)
ok("② 교정 중에도 ‘체크한 것 적용’ 단추가 켜져 있음", first.get("apply_enabled") is True)
done1 = set(dlg.done_rows)
ok(f"③ 첫 묶음 뒤 멈춤: 검토 {len(done1)}/{len(dlg.rows)}줄, 진행 상황이 파일에 저장됨",
   0 < len(done1) < len(dlg.rows) and sorted(w.files[p]["review_progress"]["done"]) == sorted(done1))
n_items1 = len(dlg.items)

# ===== ① 교정안 직접 고치기 =====
ok("① 멈춘 시점에 제안이 있음", n_items1 > 0, str(n_items1))
r0 = dlg.items[0]["row"]
dlg.check_all(False)
dlg.edit_item(0, "  직접 고친 교정안  ")
it = dlg.items[0]
ok("① 교정안 직접 고치기: 내용·표·이유 갱신, 자동 체크", it["new"] == "직접 고친 교정안" and it["cb"].isChecked()
   and "직접 고친 교정안" in re.sub("<[^>]+>", "", dlg.table.cellWidget(0, 4).text()) and dlg.table.item(0, 5).text().count("직접 고침") == 1)
dlg.edit_item(0, "직접 고친 교정안 2")
ok("① 두 번 고쳐도 ‘직접 고침’ 표시는 한 번", dlg.table.item(0, 5).text().count("직접 고침") == 1)
undo_n = w.stack_for(p).index()
dlg.apply()
wait(200)
ok("① 고친 교정안이 그대로 적용, 원문·시각 그대로", S()[r0]["tr"] == "직접 고친 교정안 2" and frozen() == base)
w.stack_for(p).undo()
wait(200)
ok("① 되돌리기 한 번으로 원래 번역", S()[r0]["tr"] == tr0[r0] and w.stack_for(p).index() == undo_n)
left = len(dlg.items)
dlg.close()
wait(300)

# ===== ③ 다시 열어 이어서 =====
dlg2 = ReviewDialog(w, None)
dlg2.show()
wait(200)
ok("③ 다시 열면 검토한 줄과 남은 제안을 불러옴", dlg2.done_rows == done1 and len(dlg2.items) == left and "지난 교정" in dlg2.lbl.text(),
   f"{len(dlg2.items)}/{left} · {dlg2.lbl.text()}")
rem = dlg2.remaining()
dlg2.start("review", resume=True)
job_rows = list(dlg2.job.rows) if dlg2.job else []
sec = run_job(dlg2)
ok(f"③ 이어서 교정: 남은 {len(rem)}줄만 검토({sec:.0f}초), 끝나면 전부 검토", job_rows == rem and dlg2.done_rows == set(dlg2.rows), f"{len(job_rows)}줄")
ok("③ 앞서 남은 제안은 유지되고 새 제안이 더해짐", len(dlg2.items) >= left, f"{left} → {len(dlg2.items)}")
ok("원문·시각·줄 수 그대로(교정만으로는 번역도 그대로)", frozen() == base and [s["tr"] for s in S()] == tr0)

# ===== ④ 수위 낱말 =====
dlg2.edit_words(ko=["개돼지", " ", "씨발"], src=["豚め"])
ok("④ 수위 낱말 저장(빈 줄 무시) → 파일과 검사에 반영", review.load_words(review_ui.WORDS) == {"ko": ["개돼지", "씨발"], "src": ["豚め"]}
   and review.strength("이 개돼지야") == 1 and review.heat("豚め", "이 개돼지야", "이 녀석아") == "soft")
dlg2.close()
wait(200)
review.set_words([], [])
dlg3 = ReviewDialog(w, None)
ok("④ 창을 다시 열면 저장한 낱말을 다시 읽음", review.strength("이 개돼지야") == 1)
dlg3.close()

# ===== ⑤ 스타일 비교 =====
dlg4 = ReviewDialog(w, [6, 7, 8, 9])
dlg4.show()
dlg4.notes.setPlainText(NOTES)
dlg4.open_compare(["keep", "boost_free", "keep_free"])
sec = run_job(dlg4)
cd = dlg4.cmp_dlg
ok(f"⑤ 스타일 비교 창({sec:.0f}초): 4줄 × (번호·원문·기존 + 스타일 3개)", cd is not None and dlg4.cmp_table.rowCount() == 4 and dlg4.cmp_table.columnCount() == 6)
cells = [[dlg4.cmp_table.cellWidget(r, c).text() for c in (3, 4, 5)] for r in range(4)] if cd else []
print("  비교 결과:", [[re.sub("<[^>]+>", "", x.split("<br>")[0]) for x in row] for row in cells], flush=True)
ok("⑤ 각 칸에 교정안 또는 ‘(그대로)’(깨진 응답의 키 이름 없음)", cells and all(x for row in cells for x in row)
   and not any(re.sub("<[^>]+>", "", x.split("<br>")[0]).strip() in ("tr", "ko", "reason") for row in cells for x in row))
ok("⑤ 비교만 하고 자료는 그대로", [s["tr"] for s in S()] == tr0 and frozen() == base)
if cd:
    b = [x for x in cd.findChildren(QPushButton) if x.text().startswith("더 강하게 + 의역 추가")]
    b[0].click()
    wait(200)
    ok("⑤ ‘쓰기’ 단추 → 교정 스타일이 바뀌고 비교 창 닫힘", dlg4.cb_style.currentData() == "boost_free" and not cd.isVisible())
dlg4.close()
w.close()
wait(300)
if words_bak is None:
    review_ui.WORDS.unlink(missing_ok=True)
else:
    review_ui.WORDS.write_bytes(words_bak)
edit.project_file(gui.PROJ, str(src)).unlink(missing_ok=True)
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n== 교정 창 개선 시험: {len(RES)}개 중 통과 {sum(RES)}, 실패 {len(RES) - sum(RES)} ==")
sys.exit(0 if all(RES) else 1)
