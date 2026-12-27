"""업데이트 안내 창 시험(오프스크린, 인터넷 불필요). 설정은 임시 폴더에 둔다.
사용: runtime\\python.exe tests\\update_notice_check.py [그림 저장 폴더]"""
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from onmal import gui, models, paths, update  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="onmal_notice_"))
paths.CONFIG = paths.LOGS = paths.CACHE = tmp
models.DEFAULTS = {}
shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
q = QApplication(sys.argv)
APP = {"version": "99.1", "date": "2026-12-27", "code_zip": {"url": "", "size": 1, "sha256": ""},
       "history": [{"version": "99.1", "date": "2026-12-27", "changes": ["새 기능 <1>", "  - 자세한 설명"]},
                   {"version": "99.0", "date": "2026-12-26", "changes": ["고친 문제"]}]}
info = {"app": APP}
calls, fail = [], 0


def fake_info(url):
    calls.append(url)
    if isinstance(info["app"], Exception):
        raise info["app"]
    return info


update.auto_info = fake_info
os.environ["ONMAL_UPDATE_URL"] = "http://127.0.0.1:1/x"


def ok(name, cond):
    global fail
    fail += not cond
    print("통과" if cond else "실패", name)


def spin(sec, until=lambda: False):
    end = time.time() + sec
    while time.time() < end and not until():
        q.processEvents()
        time.sleep(0.01)


def dlg():
    m = QApplication.activeModalWidget()
    return m if isinstance(m, gui.UpdateNotice) else None


w = gui.Main()
w.show()


def opened(sec=6):
    """after_start 는 모달 창을 띄우므로 타이머로 부르고, 창이 뜬 상태에서 확인할 일을 act 로 넘긴다."""
    seen = {}

    def go(act):
        def check():
            d = dlg()
            if d and "d" not in seen:
                seen["d"] = True
                act(d)
        t = gui.QTimer()
        t.timeout.connect(check)
        t.start(50)
        gui.QTimer.singleShot(0, w.after_start)
        spin(sec, lambda: "d" in seen and dlg() is None)
        t.stop()
        return "d" in seen
    return go


def look(d):
    ok("지금·최신 버전과 주요 변경 사항 표시", "새 기능 <1>" in d.notes.toPlainText() and "자세한 설명" not in d.notes.toPlainText())
    spin(1, d.isActiveWindow)                 # 창이 활성화되기 전에는 hasFocus 가 거짓
    ok(f"처음 초점이 단추가 아님({type(d.focusWidget()).__name__}, 활성 {d.isActiveWindow()})", d.focusWidget() is d.notes and d.notes.hasFocus())
    if shots:
        spin(0.3)
        d.grab().save(str(shots / "notice.png"))
    d.b_detail.click()
    ok("자세한 내역: 세부 내용과 건너뛴 버전", all(s in d.notes.toPlainText() for s in ("자세한 설명", "Ver 99.0", "고친 문제")))
    if shots:
        d.grab().save(str(shots / "notice_detail.png"))
    d.b_later.click()


ok("구버전이면 안내 창", opened()(look))
ok("[나중에] → 다음에 다시 안내", opened()(lambda d: d.b_skip.click()))
ok("[이 버전 건너뛰기] → 안내 없음", not opened(2)(lambda d: d.b_later.click()))
APP["version"] = "99.2"
ok("더 새 버전이면 다시 안내", opened()(lambda d: d.b_week.click()))
n = len(calls)
ok("[1주일간 표시하지 않음] → 확인도 안내도 안 함", not opened(2)(lambda d: d.b_later.click()) and len(calls) == n)
w.settings.setValue("update/snooze_until", int(time.time()) - 1)
ok("7일이 지나면 다시 안내", opened()(lambda d: d.b_later.click()))
w.queue = ["x"]
ok("작업 중이면 기다림", not opened(3)(lambda d: d.b_later.click()))
w.queue = []
got = []
t = gui.QTimer()
t.timeout.connect(lambda: dlg() and (got.append(1), dlg().b_later.click()))
t.start(50)
spin(4, lambda: got)
t.stop()
ok("끝나면 안내", bool(got))
info["app"] = OSError("연결 실패")
ok("인터넷 오류 → 조용히 정상 사용", not opened(2)(lambda d: d.b_later.click()) and w.isEnabled())
info["app"] = {"version": gui.VERSION}
ok("최신이면 안내 없음", not opened(2)(lambda d: d.b_later.click()))
info["app"] = APP

started = []
gui.Main.restart_into = lambda self, stage, v: started.append((stage, v))


def slow(app, prog, log, stop):
    for i in range(100):
        if stop():
            raise update.Cancelled("취소했습니다.")
        prog(i, 100)
        time.sleep(0.02)
    raise RuntimeError("원본과 달라 적용하지 않았습니다.")


update.prepare_code_update = slow


def cancel_then_fail(d):
    d.b_now.click()
    spin(3, lambda: d.bar.value() > 5)
    ok("내려받기 진행률", d.bar.isVisible() and d.bar.value() > 5)
    d.b_later.click()
    spin(3, lambda: d.task is None)
    ok("[취소] → 창에 남고 다시 고를 수 있음", "취소했습니다" in d.state.text() and d.b_now.isEnabled() and d.isVisible())
    d.b_now.click()
    spin(5, lambda: d.task is None)
    ok("변조 파일 → 이유 표시, 적용 안 함", "원본과 달라" in d.state.text() and not started)
    if shots:
        d.grab().save(str(shots / "notice_error.png"))
    update.prepare_code_update = lambda *a: Path("stage")
    d.b_now.click()


opened(15)(cancel_then_fail)
ok("다 받으면 다시 시작으로 넘어감", started == [(Path("stage"), "99.2")])
w.close()
print("안내 창 시험:", f"실패 {fail}" if fail else "모두 통과")
sys.stdout.flush()
os._exit(bool(fail))
