"""Ver 1.27 시험(실제 화면 + 실제 학습): 맞춤 학습 창에서 학습 시작 → 멈춤 → 이어서 → GGUF 변환 → 적용(번역 작업에 붙음) → 전후 비교 → 원본으로 되돌리기.
실행: runtime\\python.exe tests\\gui_v127_check.py <영상·음성 파일> <학습 자료 jsonl> <평가 jsonl> [캡처 경로]
학습 결과는 임시 폴더에만 만든다(models 폴더에 남기지 않음). Hy-MT3 7B 원본·학습 환경이 있어야 한다."""
import faulthandler
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
faulthandler.dump_traceback_later(1500, exit=True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import corrections, edit, gui, lora, paths, train_ui  # noqa: E402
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


def wait_until(cond, sec):
    t = time.time() + sec
    while time.time() < t and not cond():
        wait(200)
    return cond()


tmp = Path(tempfile.mkdtemp(prefix="onmal_v127_"))
shutil.copytree(paths.CONFIG, tmp / "config", ignore=shutil.ignore_patterns("corrections*"))
paths.CONFIG = tmp / "config"
lora.root = lambda k: tmp / "lora" / k                       # 학습 결과는 임시 폴더에
media = tmp / ("학습 시험" + Path(sys.argv[1]).suffix)
shutil.copy(sys.argv[1], media)
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
train = [json.loads(x) for x in Path(sys.argv[2]).read_text(encoding="utf-8").splitlines() if x.strip()][:12]
test = [json.loads(x) for x in Path(sys.argv[3]).read_text(encoding="utf-8").splitlines() if x.strip()][:6]
corrections.save(train + [{**r, "id": "t" + r["id"], "status": "new"} for r in test])        # 평가 줄 = 학습에 안 쓴 '검수 전' 기록
msgs = []
QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(a[2] if len(a) > 2 else ""))
QMessageBox.warning = staticmethod(lambda *a, **k: msgs.append("경고: " + (a[2] if len(a) > 2 else "")))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
try:
    w = Main()
    w.resize(1400, 900)
    w.show()
    w.add_files([str(media)])
    wait(1000)
    tools = [a.text() for a in w.b_tools.menu().actions()]
    ok("도구 메뉴에 '번역 맞춤 학습'", any("맞춤 학습" in x for x in tools))
    dlg = train_ui.TrainDialog(w)
    dlg.show()
    wait(300)
    ok("준비 상태: 학습 환경·원본·번역 모델·그래픽 카드 모두 ✔", dlg.lbl_env.text().count("✔") == 4, dlg.lbl_env.text())   # 1.28: 그래픽 카드 확인 추가
    ok("학습 자료: 승인 12개", "승인한 기록 12개" in dlg.lbl_data.text(), dlg.lbl_data.text())
    ok("처음엔 원본 모델 사용", "원본 모델" in dlg.lbl_active.text())
    dlg.ed_name.setText("화면시험")
    dlg.sp_ep.setCurrentIndex(dlg.sp_ep.findData(2))         # 12개 / 4 × 2회 = 6단계
    t0 = time.time()
    dlg.start_train(False)
    ok("학습 시작", dlg.proc is not None and dlg.mode == "train")
    got = wait_until(lambda: dlg.bar.maximum() == 6 and dlg.bar.value() >= 1, 300)
    ok("진행률·자원 표시(단계·오차·그래픽 메모리·RAM·CPU)", got and all(k in dlg.lbl_prog.text() for k in ("단계", "오차", "그래픽 메모리", "RAM", "CPU")),
       dlg.lbl_prog.text())
    dlg.stop()
    wait_until(lambda: dlg.proc is None, 300)
    ok("멈춤 → 체크포인트 저장, 이어서 가능", bool(lora.unfinished("hy-mt3-7b")) and dlg.b_resume.isEnabled(), dlg.lbl_prog.text())
    dlg.start_train(True)
    wait_until(lambda: dlg.proc is None and dlg.mode == "" and bool(lora.adapters("hy-mt3-7b")), 600)
    wait_until(lambda: dlg.proc is None, 120)
    ads = lora.adapters("hy-mt3-7b")
    ok("이어서 학습 → 끝 → 번역용 파일(GGUF) 변환", bool(ads) and ads[0]["gguf"] is not None and ads[0]["meta"].get("steps") == 6,
       f"{time.time() - t0:.0f}초, {ads[0]['meta'].get('steps') if ads else None}단계")
    ok("이 학습에 쓴 자료를 결과와 함께 보관", (ads[0]["dir"] / "data.jsonl").exists() and len(corrections.load(ads[0]["dir"] / "data.jsonl")) == 12)
    ok("결과 목록에 표시", dlg.table.rowCount() == 1 and "화면시험" in dlg.table.item(0, 0).text())
    dlg.table.selectRow(0)
    dlg.use()
    ok("이 결과로 번역 → 설정에 기록·표시", w.settings.value("lora/hy-mt3-7b") == ads[0]["gguf"].parent.name and "화면시험" in dlg.lbl_active.text())
    w.cb_mt.setCurrentIndex(w.cb_mt.findData("hy-mt3-7b"))
    w.cb_tgt.setCurrentIndex(w.cb_tgt.findData("ko"))
    w.files[w.cur]["segments"] = [{"start": 0, "end": 1, "text": "Hi.", "lang": "en", "tr": ""}]
    job = w.build_job("mt", w.cur)
    ok("번역 작업에 학습 결과가 붙음", job and job.get("lora") == str(ads[0]["gguf"]), str(job and job.get("lora")))
    dlg.compare()
    ok("전후 비교 실행(학습에 안 쓴 검수 전 6줄)", dlg.proc is not None and dlg.mode == "compare")
    wait_until(lambda: dlg.proc is None, 900)
    cd = getattr(dlg, "cmp_dlg", None)
    ct = cd.findChild(train_ui.QTableWidget) if cd else None
    ok("전후 비교 창: 검수 전 6줄 × 원문·내 번역·원본·학습 결과", ct is not None and ct.rowCount() == 6 and ct.columnCount() == 4,
       f"{ct.rowCount() if ct else None}줄 · {dlg.lbl_prog.text()}")
    if cd and len(sys.argv) > 4:
        wait(300)
        cd.grab().save(sys.argv[4].replace(".png", "_비교.png"))
    if cd:
        cd.accept()
    if len(sys.argv) > 4:
        dlg.grab().save(sys.argv[4])
    dlg.restore()
    job = w.build_job("mt", w.cur)
    ok("원본 모델로 되돌리기 → 번역 작업에 안 붙음, 결과 파일은 남음", job and not job.get("lora") and ads[0]["gguf"].exists() and "원본 모델" in dlg.lbl_active.text())
    ok("오류 안내 없음", not any(str(m).startswith("경고") for m in msgs), str(msgs))
    dlg.reject()
    w.close()
    wait(300)
finally:
    edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== Ver 1.27 시험: {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
sys.exit(1 if bad else 0)
