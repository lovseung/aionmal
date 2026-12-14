"""GUI 처음부터 끝까지 시험(오프스크린): 파일 추가 → 언어·모델 선택 → '목록 전체 처리'(인식+번역+자동 저장) → 저장 파일 검사.
배포본 시험에 쓴다: <배포 폴더>\\runtime\\python.exe tests\\gui_e2e.py <배포 폴더> <출력 폴더> <번역 언어> <미디어...>
(모델이 설치되어 있어야 한다. 처음 실행 안내 창이 뜨면 오프스크린에서 멈추므로 모델이 없으면 바로 실패로 끝낸다.)"""
import sys
import time
from pathlib import Path

root, out, tgt, media = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4:]
sys.path.insert(0, str(root))
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import gui, models, paths  # noqa: E402

assert paths.ROOT == root.resolve(), f"배포본이 아닌 곳의 코드를 쓰고 있음: {paths.ROOT}"
missing = [k for k in models.DEFAULTS if not models.installed(k)]
if missing:
    sys.exit(f"모델 없음: {missing}")
gui.install_korean(app)
w = gui.Main()
w.show()
w.out_dir = str(out)
w.add_files(media)
w.cb_tgt.setCurrentIndex(w.cb_tgt.findData(tgt))
assert w.cb_tgt.currentData() == tgt
t0 = time.time()
w.start_queue()


def poll():
    done = "목록 전체 처리가 끝났습니다." in w.logbox.toPlainText()
    if (done and not w.proc) or time.time() - t0 > 1800:
        app.quit()


timer = QTimer()
timer.timeout.connect(poll)
timer.start(1000)
app.exec()
log = w.logbox.toPlainText()
print(log)
ok = True
for m in media:
    stem = Path(m).stem
    d = w.files[str(Path(m))] if str(Path(m)) in w.files else w.files[m]
    lang = d["lang"]
    want = [f"{stem}.{lang}.srt", f"{stem}.{lang}.vtt", f"{stem}.{lang}.txt", f"{stem}.{tgt}.srt", f"{stem}.{tgt}.vtt",
            f"{stem}.{tgt}.txt", f"{stem}.{lang}+{tgt}.srt", f"{stem}.onmal.json"]
    miss = [f for f in want if not (out / f).exists() or (out / f).stat().st_size == 0]
    segs = d["segments"]
    # 번역은 문장 단위로 하고 줄에 나눠 담으므로, 문장(묶음)마다 번역이 있는지 본다
    from onmal.translate import sentence_groups
    groups = [g for g in sentence_groups(segs) if any(segs[i].get("text") for i in g)]
    empty = [g for g in groups if not any(segs[i].get("tr") for i in g)]
    print(f"[{Path(m).name}] 언어 {lang}, 구간 {len(segs)}개, 문장 {len(groups)}개 중 번역 없는 문장 {len(empty)}개, "
          f"빠진 저장 파일 {miss or '없음'}")
    ok &= not miss and len(segs) > 0 and not empty
print("처음부터 끝까지 시험:", "통과" if ok else "실패", f"({time.time() - t0:.0f}초)")
sys.exit(0 if ok else 1)
