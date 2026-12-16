"""Ver 1.11~1.12 시험(실제 Windows 화면 필요, offscreen 불가): 파일을 연 직후(정지 상태) 파형 빈 곳을 잡아 끌 때 영상 화면이 실제로 따라 바뀌는지.
실행: runtime\\python.exe tests\\gui_wave_real_video_check.py <시험 영상>"""
from pathlib import Path
import sys, time, shutil, tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv); QApplication.setStyle("Fusion")
from onmal import edit, gui
def wait(ms):
    t = time.time() + ms / 1000
    while time.time() < t: app.processEvents(); time.sleep(0.005)
tmp = Path(tempfile.mkdtemp()); media = tmp / "v.mp4"; shutil.copy(sys.argv[1], media)
w = gui.Main(); w.resize(1500, 950); w.show(); w.add_files([str(media)]); wait(2500)
RES = []
def ok(n, c, d=""):
    RES.append(c); print(("통과 " if c else "실패 ") + n + (f" — {d}" if d else ""), flush=True)
ok("파일을 연 직후는 정지 상태(시험 조건)", w.player.mp.playbackState() == type(w.player.mp).PlaybackState.StoppedState)
tl, mp = w.wave.tl, w.player.mp
frames = []
w.player.view.video.videoSink().videoFrameChanged.connect(lambda f: frames.append((time.monotonic(), f.startTime() / 1e6)))
for label, t0, span, a, b, step_ms in (("보통 속도", 0, 60, 45, 5, 16), ("빠르게·오른쪽으로", 100, 60, 110, 150, 4), ("확대 4초폭", 20, 4, 23.7, 20.3, 16)):
    tl.t0, tl.span = t0, span; tl.update(); wait(300)
    y = int(tl.height() * 0.8)
    QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl.width() * (a - t0) / span), y))
    frames.clear(); n = 60; lag = []
    t_start = time.monotonic()
    for k in range(1, n + 1):
        QTest.mouseMove(tl, QPoint(int(tl.width() * ((a + (b - a) * k / n) - t0) / span), y))
        wait(step_ms)
        if frames: lag.append(abs(frames[-1][1] - tl.pos))
    dur = time.monotonic() - t_start
    nf = len(frames)
    xr = int(tl.width() * (b - t0) / span); QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(xr, y)); wait(1200)
    back = sum(1 for i in range(1, nf) if (frames[i][1] - frames[i-1][1]) * (1 if b < a else -1) < -0.05)
    ok(f"[{label}] 끄는 동안 영상 화면이 계속 바뀜(초당 8장 이상)", nf / dur >= 8, f"{nf}장 / {dur:.2f}초")
    ok(f"[{label}] 화면이 반대로 튀지 않음", back == 0)
    ok(f"[{label}] 놓은 뒤 마지막 화면이 놓은 자리(±0.15초)", frames and abs(frames[-1][1] - tl.pos) <= 0.15 and abs(mp.position() / 1000 - tl.pos) <= 0.06)
    print(f"  [{label}] 끈 시간 {dur:.2f}초 동안 영상 프레임 {nf}장 바뀜(초당 {nf/dur:.0f}장), 반대로 튄 프레임 {back}장, "
          f"끄는 중 화면-위치선 차이 평균 {sum(lag)/max(len(lag),1):.2f}초 최대 {max(lag or [0]):.2f}초 | 놓은 뒤 영상 {mp.position()/1000:.3f} / 위치선 {tl.pos:.3f} / 마지막 프레임 {frames[-1][1] if frames else -1:.3f}")
w.close(); wait(300); edit.project_file(gui.PROJ, str(media)).unlink(missing_ok=True); shutil.rmtree(tmp, ignore_errors=True)
print(f"\n== 실제 화면 영상 따라가기 시험: {len(RES)}개 중 통과 {sum(RES)}, 실패 {len(RES) - sum(RES)} ==")
sys.exit(0 if all(RES) else 1)
