"""취소 시험(오프스크린): 긴 파일을 인식+번역으로 돌리다 지정한 단계에서 '취소' → 작업 프로세스와 llama-server 가 모두 끝나고
GPU 메모리가 돌아오는지, 화면이 '취소됨' 상태로 돌아오는지 확인한다.
사용: <배포 폴더>\\runtime\\python.exe tests\\gui_cancel.py <배포 폴더> <미디어> <취소할 단계: asr|mt>"""
import subprocess
import sys
import time
from pathlib import Path

root, media, at = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
sys.path.insert(0, str(root))
import psutil  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
from onmal import gui  # noqa: E402


def vram():
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True)
    return int(r.stdout.split()[0])


base = vram()
w = gui.Main()
w.show()
w.add_files([media])
w.cb_tgt.setCurrentIndex(w.cb_tgt.findData("en"))
w.start("all")
pid = w.proc.processId()
state = {"cancel_t": None, "peak": 0, "children": []}
t0 = time.time()


def poll():
    state["peak"] = max(state["peak"], vram())
    if state["cancel_t"] is None and w.stage == at and time.time() - w.stage_t0 > 15:
        try:
            state["children"] = [c.pid for c in psutil.Process(pid).children(recursive=True)]
        except psutil.Error:
            pass
        state["cancel_t"] = time.time()
        w.cancel()
    if (state["cancel_t"] and not w.proc) or time.time() - t0 > 900:
        app.quit()


timer = QTimer()
timer.timeout.connect(poll)
timer.start(500)
app.exec()
time.sleep(3)
alive = [p for p in [pid] + state["children"] if psutil.pid_exists(p)]
after = vram()
print(w.logbox.toPlainText())
print(f"취소한 단계: {at}, 취소 전 GPU 최고 {state['peak']}MB, 시작 전 {base}MB, 취소 3초 뒤 {after}MB")
print(f"자식 프로세스(llama-server 등) {len(state['children'])}개, 취소 뒤 남은 프로세스 {alive or '없음'}, 상태 표시 '{w.lbl_stage.text()}'")
ok = state["cancel_t"] is not None and not alive and w.lbl_stage.text() == "취소됨" and after <= base + 300
print("취소 시험:", "통과" if ok else "실패")
sys.exit(0 if ok else 1)
