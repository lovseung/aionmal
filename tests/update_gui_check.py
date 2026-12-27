"""업데이트 창 전체 흐름 시험(오프스크린, 인터넷 필요): 시험용 모델 사본을 '옛 버전'으로 만들어 두고
업데이트 확인 → 선택 항목 업데이트 → 설치 → 실제 불러오기 자체 점검 → 결과 창 까지 화면 경로로 돌린다.
두 번째는 자체 점검이 실패하도록 바꿔 자동 되돌리기를 확인한다. 실제 모델 폴더는 건드리지 않는다.
사용: runtime\\python.exe tests\\update_gui_check.py"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
from onmal import gui, models, paths, update  # noqa: E402

KEY = "whisper-turbo"
import tempfile  # noqa: E402

paths.CONFIG = Path(tempfile.mkdtemp())           # 작업 폴더의 실제 설정을 바꾸지 않게
src = paths.model_dir(models.CATALOG[KEY]["dir"])
test = ROOT / "cache" / "update_gui_test" / "models"


def make_old_copy(docs=False):
    if test.parent.exists():
        shutil.rmtree(test.parent)
    d = test / models.CATALOG[KEY]["dir"]
    for f in [p for p in src.rglob("*") if p.is_file()]:
        (d / f.relative_to(src)).parent.mkdir(parents=True, exist_ok=True)
        (os.link if f.stat().st_size > 50 << 20 else shutil.copy2)(f, d / f.relative_to(src))
    man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    man["revision"] = "0" * 40
    (d / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    if not docs:                                  # 모델이 쓰는 파일도 달라야 실행 검사를 한다
        (d / "config.json").write_text((d / "config.json").read_text(encoding="utf-8") + " ", encoding="utf-8")
    return d


seen, states = [], []


def close_modal():
    m = QApplication.activeModalWidget()
    if m is not None and hasattr(m, "text"):
        seen.append(m.text())
        yes = m.button(m.StandardButton.Yes) if hasattr(m, "button") else None
        (yes.click() if yes else m.accept())          # 설치 확인 창은 '예', 결과 창은 '확인'


closer = QTimer()
closer.timeout.connect(close_modal)
closer.start(300)
w = gui.Main()
w.show()


def wait(task, limit=900):
    loop = QEventLoop()
    task.finished.connect(loop.quit)
    QTimer.singleShot(limit * 1000, loop.quit)
    if task.isRunning():
        loop.exec()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.1)


def run_once(label, docs=False, stop=False):
    d = make_old_copy(docs)
    paths.MODELS_W = test
    gui.models.CATALOG = {KEY: models.CATALOG[KEY]}          # 이 시험은 Whisper 하나만 대상으로
    dlg = gui.UpdateDialog(w)
    dlg.url.setText((ROOT / "cache" / "없는_업데이트정보.json").as_uri())
    dlg.show()
    dlg.check()
    wait(dlg.task)
    assert len(dlg.items) == 1 and dlg.items[0]["kind"] == "model", dlg.logbox.toPlainText()
    seen.clear()
    dlg.apply()
    assert dlg.b_stop.isEnabled()
    if stop:                                      # 실행 검사가 시작되고 2초 뒤 [멈추기]
        t = QTimer(dlg)
        t.timeout.connect(lambda: "실제로 불러와" in dlg.now and time.time() - dlg.since > 2 and (
            states.append((dlg.state.text(), dlg.bar.maximum())), dlg.b_stop.click(), t.stop()))
        t.start(100)
    wait(dlg.task)
    assert not dlg.b_stop.isEnabled() and dlg.state.text() == ""
    time.sleep(1)
    app.processEvents()
    log = dlg.logbox.toPlainText()
    rev = json.loads((d / "manifest.json").read_text(encoding="utf-8"))["revision"]
    backups = sorted(p.name for p in (test / "_backup").iterdir()) if (test / "_backup").exists() else []
    print(f"[{label}] 확인 창: {seen[0].splitlines()[2] if seen else '없음'}")
    print(f"[{label}] 결과 창: {seen[-1].splitlines()[0] if seen else '없음'}")
    print(f"[{label}] 설치 후 커밋 {rev[:8]}, 보관 폴더 {backups}")
    print(f"[{label}] 로그 끝 3줄:\n   " + "\n   ".join(log.splitlines()[-3:]))
    dlg.close()
    return rev, backups, log


orig_catalog = dict(models.CATALOG)
real_rev = json.loads((src / "manifest.json").read_text(encoding="utf-8"))["revision"]
rev, backups, log = run_once("정상 업데이트")
assert "통과" in log, "실행 검사를 하지 않음"
assert rev == real_rev and len(backups) == 1, "업데이트 적용 실패"
models.CATALOG = orig_catalog
rev, backups, log = run_once("문서만 바뀜", docs=True)
assert rev == real_rev and "실행 검사는 하지 않았습니다" in log and "실제로 불러와" not in log, "문서만 바뀌었는데 실행 검사를 함"
models.CATALOG = orig_catalog
rev, backups, log = run_once("실행 검사 중 멈추기", stop=True)
assert rev == "0" * 40 and any("실패본" in b for b in backups) and "멈췄습니다" in log, "멈춘 뒤 되돌리기 실패"
assert states and "초째" in states[0][0] and states[0][1] == 0, f"진행 표시가 멈춘 것처럼 보임: {states}"
print("진행 표시:", states[0][0])
models.CATALOG = orig_catalog
gui.run_selftest = lambda key, log, *a: (log("시험용: 자체 점검을 일부러 실패시킴"), False)[1]
rev, backups, log = run_once("자체 점검 실패 → 자동 되돌리기")
assert rev == "0" * 40 and any("실패본" in b for b in backups), "되돌리기 실패"
shutil.rmtree(test.parent)
print("업데이트 창 흐름 시험: 모두 통과")
