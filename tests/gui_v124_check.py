"""Ver 1.24 시험(실제 화면): 새 인식 모델 목록 · 일본어 전용 모델 안내·차단 · 원본 언어별 추천 조합 · 정밀 정렬 칸.
실행: runtime\\python.exe tests\\gui_v124_check.py <시험 영상> [캡처 경로]"""
import faulthandler
import shutil
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
faulthandler.dump_traceback_later(240, exit=True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui, model_info, models, paths  # noqa: E402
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


tmp = Path(tempfile.mkdtemp(prefix="onmal_v124_"))
shutil.copytree(paths.CONFIG, tmp / "config")                 # 설정 폴더 사본을 씀(사용자 설정 파일은 건드리지 않음)
paths.CONFIG = tmp / "config"
media = tmp / "시험 영상.mp4"
shutil.copy(sys.argv[1], media)
edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
msgs = []
QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(a[1:3]))   # 안내 창은 띄우지 않고 기록
try:
    w = Main()
    w.resize(1500, 950)
    w.show()
    w.add_files([str(media)])
    wait(1500)
    p = w.cur
    for k in ("whisper-large-v3", "whisperx", "kotoba-whisper", "reazon-k2"):   # 시험 설정 사본에서 혹시 꺼 둔 것 켜기
        w.settings.setValue(f"models/{k}", "true")
    w.refresh_choices()
    keys = [w.cb_asr.itemData(i) for i in range(w.cb_asr.count())]
    want = [k for k, m in models.CATALOG.items() if m["kind"] == "asr"]
    ok("인식 모델 목록에 7개 모두", keys == want, str(keys))
    tip = w.cb_asr.itemData(keys.index("reazon-k2"), Qt.ToolTipRole)
    ok("목록 말풍선에 실측 근거", "7.88%" in tip and "근거" in tip)
    ok("새 모델 모두 설치됨(설치 필요 표시 없음)", all("설치 필요" not in w.cb_asr.itemText(i) for i in range(w.cb_asr.count())))

    def pick(cb, key):
        cb.setCurrentIndex(cb.findData(key))
        wait(100)

    pick(w.cb_src, "en")
    pick(w.cb_asr, "kotoba-whisper")
    ok("영어 + 일본어 전용 모델 → 경고 안내", "일본어 전용" in w.lbl_asr.text(), w.lbl_asr.text())
    msgs.clear()
    ok("시작하면 막고 안내 창", w.build_job("asr", p) is None and msgs and "일본어 전용" in msgs[-1][0], str(msgs[-1:]))
    pick(w.cb_src, "")
    ok("자동 감지 + 일본어 전용 모델은 막지 않음(일본어로 처리)", "일본어 전용" not in w.lbl_asr.text() and w.build_job("asr", p) is not None)
    ok("자동 감지면 추천 단추 꺼짐", not w.b_rec.isEnabled())
    pick(w.cb_src, "ja")
    ok("일본어로 바꾸면 경고 사라지고 추천 안내", "일본어 전용" not in w.lbl_asr.text() and "추천" in w.lbl_asr.text(), w.lbl_asr.text())
    job = w.build_job("asr", p)
    ok("일본어 + Kotoba 는 작업 시작 가능", job and job["asr_key"] == "kotoba-whisper" and job["asr"] == "kotoba", str(job and job.get("asr")))
    ok("Kotoba 는 정밀 정렬 칸 켜짐", w.ck_align.isEnabled())
    pick(w.cb_asr, "whisperx")
    ok("WhisperX 방식은 정밀 정렬 칸 꺼짐(자체 정렬)", not w.ck_align.isEnabled())
    pick(w.cb_asr, "reazon-k2")
    ok("ReazonSpeech 는 정밀 정렬 칸 켜짐", w.ck_align.isEnabled())

    w.apply_recommend()
    wait(200)
    r = model_info.RECOMMEND["ja"]
    ok("일본어 추천 조합 적용", w.cb_asr.currentData() == r["asr"] and w.cb_mt.currentData() == r["mt"]
       and w.ck_align.isChecked() == r["align"], f"{w.cb_asr.currentData()} {w.cb_mt.currentData()}")
    ok("적용 뒤 안내는 '쓰는 중'", "쓰는 중" in w.lbl_asr.text(), w.lbl_asr.text())
    ok("추천 근거가 말풍선에", "4.92%" in w.lbl_asr.toolTip())
    pick(w.cb_src, "en")
    pick(w.cb_asr, "whisper-turbo")
    w.apply_recommend()
    wait(200)
    r = model_info.RECOMMEND["en"]
    ok("영어 추천 조합 적용", w.cb_asr.currentData() == r["asr"] and w.ck_align.isChecked() and w.ck_align.isEnabled())
    if len(sys.argv) > 2:
        w.grab().save(sys.argv[2])
    w.close()
    wait(300)
finally:
    edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
bad = [n for n, c, _ in RES if not c]
print(f"\n== Ver 1.24 시험: {len(RES)}개 중 통과 {len(RES) - len(bad)}, 실패 {len(bad)} ==")
sys.exit(1 if bad else 0)
