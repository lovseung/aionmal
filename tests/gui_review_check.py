"""Ver 1.16 시험(실제 교정 모델 사용, 기본 Gemma 4 12B): AI 문맥 교정 창 — 문맥 정리 초안, 전체 교정, 제안 검증,
선택 적용·되돌리기·다시 하기, 선택한 줄만 교정, 창을 연 뒤 바뀐 줄 보호, 원문·시각·줄 수 보존, 문맥 메모 저장.
일부러 넣은 오류(원문에 없는 문장 덧붙음·반대 뜻·같은 인물 말투 어긋남)를 잡는지, 멀쩡한 줄을 얼마나 건드리는지 센다.
실행: runtime\\python.exe tests\\gui_review_check.py"""
import faulthandler
import shutil
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
faulthandler.dump_traceback_later(2400, exit=True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui, subtitle  # noqa: E402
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


# 남자(タクヤ)는 반말, 여자(ミキ)는 존댓말로 정한 대화. 번역 칸에 오류 3종을 일부러 넣음
D = [("ミキさん、今日も綺麗だね。", "미키 씨, 오늘도 예쁘네"),
     ("やめてください、タクヤさん。", "그만하세요, 타쿠야 씨"),
     ("冗談じゃないよ。本気だよ。", "농담이야. 장난이야"),                                     # 반대 뜻
     ("夫がもうすぐ帰ってきます。", "남편이 곧 돌아와요"),
     ("じゃあ、急がないとね。", "그럼 서둘러야겠네"),
     ("嘘でしょ。", "거짓말이지?\n그는 창밖을 바라보며 조용히 웃었다\n비가 내리기 시작했고\n둘은 아무 말도 하지 않았다"),   # 덧붙음
     ("嘘じゃないよ。", "거짓말 아니야"),
     ("お願いだから、帰って。", "제발 부탁이니까 돌아가"),                                  # 여자인데 반말(말투 어긋남)
     ("もう少しだけここにいたい。", "조금만 더 여기 있고 싶어"),
     ("困ります、本当に。", "곤란해요, 정말로"),
     ("君も本当は嫌じゃないんだろ？", "너도 사실은 싫지 않잖아?"),
     ("そんなこと…ありません。", "그런 거… 아니에요")]
BAD_MEANING, BAD_ADDED, BAD_LEVEL = 2, 5, 7
tmp = Path(tempfile.mkdtemp(prefix="onmal_review_"))
src = tmp / "대화.srt"
src.write_text("".join(f"{i + 1}\n{subtitle._ts(i * 3, ',')} --> {subtitle._ts(i * 3 + 2.5, ',')}\n{t}\n\n" for i, (t, _k) in enumerate(D)), encoding="utf-8")
edit.project_file(gui.PROJ, str(src)).unlink(missing_ok=True)

w = gui.Main()
w.resize(1500, 950)
w.show()
w.add_files([str(src)])
wait(400)
p = str(src)
w.flist.setCurrentRow(list(w.files).index(p))
wait(300)
before = edit.snap(w.files[p])
for s, (_t, k) in zip(w.files[p]["segments"], D):
    s["tr"] = k
w.files[p]["tgt"] = "ko"
w.stack_for(p).push(edit.Snap(w, p, before, edit.snap(w.files[p]), "시험 번역"))
wait(300)
S = lambda: w.files[p]["segments"]   # noqa: E731
frozen = lambda: [(s["start"], s["end"], s["text"]) for s in S()]   # noqa: E731
base = frozen()
tr0 = [s["tr"] for s in S()]


def run(dlg, task, limit=900):
    dlg.start(task, resume=False) if task == "review" else dlg.start(task)   # 1.19 이어서 교정 확인 창 없이 처음부터
    wait(300)
    t0 = time.time()
    while dlg.job is not None and time.time() - t0 < limit:
        wait(300)
    return time.time() - t0


# ===== 1) 문맥 정리 초안 =====
dlg = ReviewDialog(w, None)
dlg.show()
ok("교정 모델 목록에 지시를 따르는 모델만(Hy-MT3 없음), 기본 Gemma 4 12B",
   dlg.cb_model.count() > 0 and dlg.cb_model.findData("hy-mt3-7b") < 0 and dlg.cb_model.currentData() == "gemma4-12b", dlg.cb_model.currentData())
dlg.split.setSizes([400, 400])
wait(100)
h1 = dlg.notes.height()
dlg.close()
wait(100)
dlg = ReviewDialog(w, None)
dlg.show()
wait(200)
ok("문맥 정리 칸 높이를 경계선으로 바꿀 수 있고(최대 높이 제한 없음), 다시 열면 기억",
   h1 > 300 and dlg.notes.maximumHeight() > 10000 and abs(dlg.notes.height() - h1) < 30, f"{h1} → {dlg.notes.height()}")
dlg.split.setSizes([170, 600])
ok("교정 스타일 8개(더 강하게 + 의역 추가, 원문 수위 유지 + 의역 추가 포함), 기본 ‘원문 수위 유지’, 사용자 지정 칸은 꺼져 있음",
   dlg.cb_style.count() == 8 and dlg.cb_style.findData("boost_free") >= 0 and dlg.cb_style.findData("keep_free") >= 0 and dlg.cb_style.currentData() == "keep" and not dlg.ed_custom.isEnabled())
from onmal import prompt_ui  # noqa: E402
_lo = prompt_ui.load_opts
prompt_ui.load_opts = lambda: {**_lo(), "instructions": "‘응’은 번역하지 말 것", "style": "거친 반말"}
dlg.cb_style.setCurrentIndex(dlg.cb_style.findData("custom"))
dlg.ed_custom.setText("남자 대사는 짧게")
sa = dlg.style_args()
ok("사용자 지정을 고르면 칸이 켜지고, 번역 지시문·문체·사용자 지정이 교정에 넘어감",
   dlg.ed_custom.isEnabled() and sa["style"] == "custom" and sa["custom"] == "남자 대사는 짧게"
   and "‘응’은 번역하지 말 것" in sa["user"] and "Style: 거친 반말" in sa["user"], str(sa))
ok("고른 스타일을 파일에 기억", w.files[p].get("review_style") == "custom" and w.files[p].get("review_custom") == "남자 대사는 짧게")
prompt_ui.load_opts = _lo
dlg.cb_style.setCurrentIndex(dlg.cb_style.findData("keep"))
sec = run(dlg, "notes")
notes = dlg.notes.toPlainText()
ok(f"AI 문맥 정리 초안 만듦({sec:.0f}초)", len(notes) > 20, notes[:160].replace("\n", " / "))
dlg.notes.setPlainText("- 타쿠야(남자): 미키에게 반말, ‘미키 씨’라고 부름\n- 미키(여자, 유부녀): 타쿠야에게 끝까지 존댓말, ‘타쿠야 씨’라고 부름\n- 상황: 남편이 없는 집에 타쿠야가 찾아와 유혹함")

# ===== 2) 전체 교정 =====
sec = run(dlg, "review")
items = {it["row"]: it for it in dlg.items}
print("  제안:", " | ".join(f"#{r + 1}[{it['kind']}] {it['old'][:14]!r}→{it['new'][:24]!r}" for r, it in sorted(items.items())), flush=True)
ok(f"교정 끝({sec:.0f}초), 응답 형식 실패로 건너뛴 묶음 없음", dlg.job is None and "건너뛴" not in dlg.lbl.text(), dlg.lbl.text())
ok("덧붙은 문장 줄을 잡음(원문에 없는 내용 삭제)", BAD_ADDED in items and items[BAD_ADDED]["new"].count("\n") == 0 and len(items[BAD_ADDED]["new"]) < 15,
   items.get(BAD_ADDED, {}).get("new"))
ok("반대 뜻 줄을 잡음(농담 아니야)", BAD_MEANING in items and "아니" in items[BAD_MEANING]["new"], items.get(BAD_MEANING, {}).get("new"))
lv = BAD_LEVEL in items and any(e in items[BAD_LEVEL]["new"] for e in ("요", "세요", "주세요"))
print(f"  참고(합격 기준 아님): 여자 줄 말투 어긋남(반말→존댓말) {'잡음' if lv else '못 잡음'} — {items.get(BAD_LEVEL, {}).get('new')}", flush=True)
good = [r for r in items if r not in (BAD_MEANING, BAD_ADDED, BAD_LEVEL)]
ok(f"멀쩡한 9줄 중 건드린 줄 {len(good)}개(3개 이하면 통과)", len(good) <= 3, str([r + 1 for r in good]))
wrong_checked = [r + 1 for r in good if items[r]["cb"].isChecked()]
print(f"  멀쩡한 줄 제안 중 기본 체크된 것: {wrong_checked} (분류: {[(r + 1, items[r]['kind']) for r in good]})", flush=True)
ok("제안에 마침표로 끝나는 줄 없음(기존 방식)", not any(it["new"].rstrip().endswith(".") and not it["new"].rstrip().endswith("..") for it in dlg.items))
ok("교정만 해도 자료는 그대로(적용 전)", [s["tr"] for s in S()] == tr0 and frozen() == base)
ok("‘말투 변경’·‘원문에 없는 내용 삭제’·‘길이 크게 바뀜’은 체크 꺼짐, ‘교정’은 켜짐",
   all(it["cb"].isChecked() == (it["kind"] == "fix") for it in dlg.items))

# ===== 3) 적용·되돌리기 =====
dlg.check_all(True)
n_apply = len(dlg.items)
undo_n = w.stack_for(p).index()
dlg.apply()
wait(300)
after = [s["tr"] for s in S()]
ok(f"체크한 {n_apply}줄만 번역 바뀜", [r for r in range(len(D)) if after[r] != tr0[r]] == sorted(items), str([r + 1 for r in range(len(D)) if after[r] != tr0[r]]))
ok("원문·시각·줄 수·순서 그대로", frozen() == base and len(S()) == len(D))
ok("적용한 줄은 목록에서 빠짐", len(dlg.items) == 0)
ok("표의 번역 칸에도 반영", all(w.table.item(r, gui.C_TR).text().replace("\n", " ") == after[r].replace("\n", " ") for r in range(len(D))))
ok("적용은 되돌리기 한 번", w.stack_for(p).index() == undo_n + 1)
w.stack_for(p).undo()
wait(200)
ok("되돌리기 → 교정 전 번역", [s["tr"] for s in S()] == tr0 and frozen() == base)
w.stack_for(p).redo()
wait(200)
ok("다시 하기 → 교정 번역", [s["tr"] for s in S()] == after)
w.stack_for(p).undo()
wait(200)
dlg.close()
wait(300)
ok("문맥 메모가 파일에 기억됨", "타쿠야" in w.files[p].get("review_notes", ""))

# ===== 4) 선택한 줄만 + 창을 연 뒤 바뀐 줄 보호 =====
dlg2 = ReviewDialog(w, [BAD_ADDED, BAD_LEVEL])
dlg2.show()
ok("다시 열면 문맥 메모가 채워져 있음", "타쿠야" in dlg2.notes.toPlainText())
ok("1.19 이어서 교정: 앞의 전체 교정에서 검토한 두 줄을 ‘검토함’으로 앎", dlg2.done_rows == {BAD_ADDED, BAD_LEVEL}, str(dlg2.done_rows))
sec = run(dlg2, "review")
rows2 = sorted(it["row"] for it in dlg2.items)
ok(f"선택한 2줄만 교정({sec:.0f}초)", rows2 and set(rows2) <= {BAD_ADDED, BAD_LEVEL}, f"{[r + 1 for r in rows2]} / {dlg2.lbl.text()} / 대상 {dlg2.rows}")
if BAD_ADDED in rows2:
    w.apply(lambda segs, _d: segs[BAD_ADDED].update(tr="사용자가 고침"), "사용자 편집")
    wait(200)
    dlg2.check_all(True)
    dlg2.apply()
    wait(200)
    ok("창을 연 뒤 사용자가 고친 줄은 덮어쓰지 않음", S()[BAD_ADDED]["tr"] == "사용자가 고침")
dlg2.close()
ok("끝까지 원문·시각 그대로", frozen() == base)
w.close()
wait(300)
edit.project_file(gui.PROJ, str(src)).unlink(missing_ok=True)
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n== AI 문맥 교정 시험: {len(RES)}개 중 통과 {sum(RES)}, 실패 {len(RES) - sum(RES)} ==")
sys.exit(0 if all(RES) else 1)
