"""GUI 자동 점검(오프스크린): 화면 생성, 다크/라이트·모델 관리 캡처, 툴팁 누락, 버튼 상태, 표 편집 반영.
실행: set QT_QPA_PLATFORM=offscreen & set QT_QPA_FONTDIR=C:/Windows/Fonts & runtime\\python.exe tests\\gui_smoke.py <캡처 폴더>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QPushButton  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal.gui import C_TXT, Main, ModelDialog  # noqa: E402

out = Path(sys.argv[1])
w = Main()
w.resize(1400, 880)
w.show()
from onmal import edit, gui  # noqa: E402
for f in (r"cache\uncensored_wav\ko01.wav", r"cache\uncensored_wav\en02.wav"):
    edit.project_file(gui.PROJ, f).unlink(missing_ok=True)       # 지난 시험이 자동 저장한 편집 내용 지우기
w.add_files([r"cache\uncensored_wav\ko01.wav", r"cache\uncensored_wav\en02.wav"])
p = w.cur
assert p and w.b_asr.isEnabled() and not w.b_mt.isEnabled() and not w.b_save.isEnabled(), "파일만 있을 때 버튼 상태"
w.files[p]["segments"] = [
    {"start": 0.0, "end": 1.6, "text": "아 씨발, 진짜 짜증나네.", "tr": "Ah shit, I'm so pissed.", "lang": "ko"},
    {"start": 1.8, "end": 3.0, "text": "", "uncertain": True, "lang": "ko"},
    {"start": 3.2, "end": 4.5, "text": "이 개새끼야, 너 미쳤냐?", "tr": "You fucking bastard, are you crazy?", "tr_flag": "별표 가림"}]
w.files[p]["lang"], w.files[p]["tgt"] = "ko", "en"
w.mark_file(p)
w.fill_table()
w.update_buttons()
assert w.b_mt.isEnabled() and w.b_save.isEnabled()
# 표에서 고치면 데이터에 반영되고 ✎ 표시
w.table.item(0, C_TXT).setText("아 씨발, 진짜 짜증나네!!")
app.processEvents()
assert w.files[p]["segments"][0]["text"] == "아 씨발, 진짜 짜증나네!!" and w.files[p]["segments"][0]["edited"]
app.processEvents()
w.grab().save(str(out / "main_dark.png"))
w.toggle_theme()
app.processEvents()
w.grab().save(str(out / "main_light.png"))
w.toggle_theme()
d = ModelDialog(w)
d.show()
app.processEvents()
d.grab().save(str(out / "models.png"))
miss = [x.text() for t in (QPushButton, QComboBox, QCheckBox) for x in w.findChildren(t) if not x.toolTip() and x.isVisible()]
print("툴팁 없는 컨트롤:", miss)
print("ASR 선택지:", [w.cb_asr.itemText(i) for i in range(w.cb_asr.count())], "번역:", [w.cb_mt.itemText(i) for i in range(w.cb_mt.count())])
w.close()
print("GUI 점검 통과")
