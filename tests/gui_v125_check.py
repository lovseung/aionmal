"""Ver 1.25 시험(실제 화면 + 실제 작업 프로세스): 싱크 보정(원본 음성 기준 정렬 → 비교 창 → 고른 줄 적용 → 되돌리기 → 원본 시각 복원).
실행: runtime\\python.exe tests\\gui_v125_check.py <시험 음성 wav> <정답 json> [언어 ja|en] [캡처 경로]
  정답 json = [[시작, 끝, 원문], ...] (FLEURS 문장을 이어 붙인 음성의 문장별 말 구간)"""
import faulthandler
import copy
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
faulthandler.dump_traceback_later(400, exit=True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui, paths, sync_ui  # noqa: E402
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


tmp = Path(tempfile.mkdtemp(prefix="onmal_v125_"))
shutil.copytree(paths.CONFIG, tmp / "config")
paths.CONFIG = tmp / "config"
media = tmp / "싱크 시험.wav"
shutil.copy(sys.argv[1], media)
gt = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
LANG = sys.argv[3] if len(sys.argv) > 3 else "ja"
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
msgs = []
QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(a[1:3]))
try:
    w = Main()
    w.resize(1500, 950)
    w.show()
    w.add_files([str(media)])
    wait(1500)
    p = w.cur
    shifted = {1: 0.7, 4: -0.6, 7: 0.5}
    segs = [{"start": round(s + shifted.get(n, 0), 3), "end": round(e + shifted.get(n, 0), 3), "text": t, "lang": LANG,
             "tr": ("이건 화면에 다 못 보여 줄 만큼 아주 긴 번역 문장이라서 둘로 나눠야 읽을 수 있습니다 " * 2).strip() if n == 4 else f"번역 {n}"}
            for n, (s, e, t) in enumerate(gt)]
    w.files[p].update(segments=copy.deepcopy(segs), lang=LANG, tgt="ko")      # segs 는 비교 기준(화면이 바꾸지 않게 사본을 넘김)
    w.fill_table()
    w.cb_src.setCurrentIndex(w.cb_src.findData(LANG))
    tools = [a.text() for a in w.b_tools.menu().actions()]
    ok("도구 메뉴에 싱크 보정·원본 시각 되돌리기", any("싱크 보정 — 전체" in x for x in tools) and any("원본 음성 시각으로 되돌리기" in x for x in tools))
    got = {}
    w.open_sync = lambda res, rows: got.update(res=res, rows=rows)      # 결과 창 대신 결과를 잡아 둠(아래에서 직접 염)
    text_before = [(s["text"], s["tr"]) for s in w.segs()]
    w.start_sync(None)
    t0 = time.time()
    while (w.proc or "res" not in got) and time.time() - t0 < 300:
        wait(200)
    res = got.get("res") or {}
    props = {x["row"]: x for x in res.get("props", [])}
    ok("실제 작업 프로세스가 제안을 돌려줌(wav2vec2)", res.get("aligner") == "w2v" and len(props) == len(gt), f"{time.time() - t0:.0f}초")
    ok("정렬만 하고 자막은 안 바뀜", [(s["text"], s["tr"]) for s in w.segs()] == text_before and w.segs()[1]["start"] == segs[1]["start"])
    back = [n for n in shifted if props[n]["change"] and abs(props[n]["new"][0] - gt[n][0]) <= 0.25]
    ok("틀어 놓은 줄 중 2줄 이상 0.25초 안으로 제안", len(back) >= 2, f"{back} / {list(shifted)}")
    still = [n for n in range(len(gt)) if n not in shifted and props[n]["change"]]
    ok("맞는 줄은 거의 안 바꿈(1줄 이하)", len(still) <= 1, str(still))
    ok("긴 번역 줄(4번) 나누기 제안", any(sp["row"] == 4 for sp in res.get("splits", [])), str([sp["row"] for sp in res.get("splits", [])]))

    dlg = sync_ui.SyncDialog(w, res, got["rows"])
    dlg.show()
    wait(300)
    kinds = [dlg.table.item(r, 2).text() for r in range(dlg.table.rowCount())]
    ok("비교 표: 바꿀 줄·나누기만 보임(맞는 줄 숨김)", dlg.table.rowCount() == sum(1 for x in props.values() if x["change"] or x["conf"] < 0.6) + len(res["splits"]), str(kinds))
    played = []
    w.player.seek_to = lambda sec, play=True: played.append(round(sec, 2))
    r1 = next(r for r, (d, row) in enumerate(dlg.items) if row == 1)
    dlg.table.setCurrentCell(r1, 3)                    # 줄을 고르면 본 창도 그 줄로 이동(seek 1번)
    played.clear()
    dlg.listen(False)
    dlg.listen(True)
    ok("지금/제안 시각으로 듣기", len(played) == 2 and played[0] != played[1], str(played))
    if len(sys.argv) > 4:
        dlg.grab().save(sys.argv[4])
    n_before = len(w.segs())
    dlg.apply()
    wait(400)
    S = w.segs()
    ok("적용: 1번 줄이 제안 시각으로", abs(S[1]["start"] - props[1]["new"][0]) < 0.01, f"{S[1]['start']} {props[1]['new']}")
    ok("적용: 원본 시각 보존(보정 전 시각)·단어 시각 저장", S[1]["orig"] == [segs[1]["start"], segs[1]["end"]] and S[1].get("words"))
    ok("적용: 긴 번역 줄 둘로 나눔", len(S) == n_before + 1, f"{n_before} → {len(S)}")
    joined = "".join("".join(s["tr"].split()) for s in S[4:6])
    ok("나눈 번역 글자는 그대로", joined == "".join(segs[4]["tr"].split()))
    ok("원문 글자도 그대로", "".join(s["text"] for s in S[4:6]).replace(" ", "") == segs[4]["text"].replace(" ", ""))
    cut = S[4]["text"].rstrip()[-1:] + "|" + S[5]["text"][:1]
    ok("괄호 안에서 자르지 않음", not cut.startswith("（") and not cut.endswith("）"), cut)
    ok("겹치는 줄 없음", all(S[k]["end"] <= S[k + 1]["start"] for k in range(len(S) - 1)))
    w.undo.undo()
    wait(400)
    ok("Ctrl+Z 한 번으로 모두 원래대로", [(s["start"], s["end"], s["tr"]) for s in w.segs()] == [(s["start"], s["end"], s["tr"]) for s in segs])
    w.undo.redo()
    wait(400)
    w.table.clearSelection()
    w.restore_orig(False)
    wait(400)
    S = w.segs()
    ok("원본 음성 시각으로 되돌리기", abs(S[1]["start"] - segs[1]["start"]) < 0.01 and abs(S[0]["start"] - segs[0]["start"]) < 0.01,
       f"{S[1]['start']} {segs[1]['start']}")
    w.close()
    wait(300)
finally:
    edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== Ver 1.25 시험({LANG}): {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
sys.exit(1 if bad else 0)
