"""Ver 1.15 시험(실제 번역 모델 사용): 영상 없이 자막 파일만 불러와 번역·저장.
형식별(SRT 번호 있음·여러 줄 / VTT 번호 없음·분:초·설정·NOTE / SRT CP932 / SRT UTF-16 / VTT CP949)로
불러오기 → 원문 표시 → 번역 언어 선택 → 번역 실행 → 결과 확인 → SRT·VTT·TXT 저장 → 다시 읽어 시각·순서·원문·줄바꿈 확인.
실행: runtime\\python.exe tests\\gui_sub_only_check.py   (Gemma 4 12B 등 기본 번역 모델이 있어야 함)"""
import faulthandler
import shutil
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
faulthandler.dump_traceback_later(1500, exit=True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
QApplication.setStyle("Fusion")
from onmal import edit, gui, subtitle  # noqa: E402

RES = []


def ok(name, cond, detail=""):
    RES.append(bool(cond))
    print(("통과 " if cond else "실패 ") + name + (f" — {detail}" if detail else ""), flush=True)


def wait(ms):
    t = time.time() + ms / 1000
    while time.time() < t:
        app.processEvents()
        time.sleep(0.01)


tmp = Path(tempfile.mkdtemp(prefix="onmal_sub_"))
out = tmp / "출력"
JA = [(1.0, 3.5, "今日はどこに行ってたの？"), (4.0, 6.2, "ずっと待ってたんだよ\nすごく寂しかった"), (7.0, 9.0, "ごめんね、仕事が長引いて"),
      (65.25, 68.0, "もう二度としないで")]
EN = [(0.5, 2.0, "Where have you been all night?"), (2.5, 5.0, "I waited for you.\nI was so lonely."), (75.0, 77.5, "Don't ever be late again.")]
srt = lambda cues: "".join(f"{i + 1}\n{subtitle._ts(a, ',')} --> {subtitle._ts(b, ',')}\n{t}\n\n" for i, (a, b, t) in enumerate(cues))   # noqa: E731
FILES = {
    "일본어.srt": (srt(JA).encode("utf-8-sig"), JA, "ja"),
    "영어.vtt": (("WEBVTT\nKind: captions\n\nNOTE 이 블록은 건너뜀\n\n"
                 "00:00.500 --> 00:02.000 align:start position:10%\nWhere have you been all night?\n\n"
                 "intro\n00:02.500 --> 00:05.000\nI waited for you.\nI was so lonely.\n\n"
                 "01:15.000 --> 01:17.500\nDon't ever be late again.\n").encode("utf-8"), EN, "en"),
    "일본어_CP932.srt": (srt(JA).replace("\n", "\r\n").encode("cp932"), JA, "ja"),
    "영어_UTF16.srt": (("﻿" + srt(EN)).encode("utf-16-le"), EN, "en"),
    "일본어_CP949.vtt": (("WEBVTT\n\n" + "\n".join(f"{subtitle._ts(a, '.')} --> {subtitle._ts(b, '.')}\n{t}\n" for a, b, t in JA)).encode("cp949"), JA, "ja"),
}
for name, (data, _c, _l) in FILES.items():
    (tmp / name).write_bytes(data)
    edit.project_file(gui.PROJ, str(tmp / name)).unlink(missing_ok=True)

w = gui.Main()
w.resize(1500, 950)
w.show()
wait(800)
old_out = w.out_dir
w.out_dir = str(out)
w.cb_tgt.setCurrentIndex(w.cb_tgt.findData("ko"))
ok("번역 모델이 골라져 있음(기본)", bool(w.cb_mt.currentData()), str(w.cb_mt.currentData()))

for name, (_data, cues, lang) in FILES.items():
    p = str(tmp / name)
    print(f"\n== {name}", flush=True)
    w.add_files([p])
    wait(300)
    w.flist.setCurrentRow(list(w.files).index(p))
    wait(500)
    S = w.files[p]["segments"]
    ok(f"[{name}] 영상 없이 불러옴: 줄 수·시각·원문(줄바꿈 포함) 그대로", [(s["start"], s["end"], s["text"]) for s in S] == [(a, b, t) for a, b, t in cues],
       str([(s["start"], s["end"], s["text"]) for s in S][:2]))
    ok(f"[{name}] 원문 언어 추정 {lang}", w.files[p]["lang"] == lang, w.files[p]["lang"])
    ok(f"[{name}] 표에 원문 표시", w.table.rowCount() == len(cues) and w.table.item(0, gui.C_TXT).text().replace("\n", " ").startswith(cues[0][2].split("\n")[0]),
       w.table.item(0, gui.C_TXT).text() if w.table.rowCount() else "")
    ok(f"[{name}] 플레이어·파형은 비어 있음, 인식 단추 꺼짐, 번역·저장 단추 켜짐",
       not w.player.path and not w.wave.tl.path and not w.b_asr.isEnabled() and not w.b_all.isEnabled() and w.b_mt.isEnabled() and w.b_save.isEnabled())
    t0 = time.time()
    w.start("mt")
    wait(500)
    ok(f"[{name}] 번역 작업 시작", w.proc is not None)
    while w.proc is not None and time.time() - t0 < 400:
        wait(300)
    S = w.files[p]["segments"]
    ok(f"[{name}] 번역 끝남({time.time() - t0:.0f}초), 모든 줄에 번역", w.proc is None and all((s.get("tr") or "").strip() for s in S),
       " | ".join((s.get("tr") or "∅").replace("\n", "/") for s in S))
    ok(f"[{name}] 번역 뒤에도 줄 수·순서·시각·원문 그대로", [(s["start"], s["end"], s["text"]) for s in S] == [(a, b, t) for a, b, t in cues])
    ok(f"[{name}] 번역 결과가 한국어", all(any("가" <= ch <= "힣" for ch in s["tr"]) for s in S))
    ok(f"[{name}] 표의 번역 칸에 원문과 같은 줄로 표시", all(w.table.item(i, gui.C_TR).text().replace("\n", " ") == s["tr"].replace("\n", " ") for i, s in enumerate(S)))
    for f in out.glob("*"):
        f.unlink()
    w.save_all(p, ask=False)
    stem = Path(name).stem
    saved = sorted(f.name for f in out.iterdir())
    ok(f"[{name}] 저장: 원문·번역 SRT·VTT·TXT, 2개 언어 SRT", all((out / f"{stem}.{x}").exists() for x in
       (f"{lang}.srt", f"{lang}.vtt", f"{lang}.txt", "ko.srt", "ko.vtt", "ko.txt", f"{lang}+ko.srt")), str(saved))
    ok(f"[{name}] 원본 자막 파일은 그대로", (tmp / name).read_bytes() == FILES[name][0])
    for ext in (".srt", ".vtt"):
        back_src = subtitle.read_file(out / f"{stem}.{lang}{ext}")
        back_tr = subtitle.read_file(out / f"{stem}.ko{ext}")
        ok(f"[{name}] 저장한 원문{ext} 다시 읽기: 시각·원문·줄바꿈 그대로", [(round(c["start"], 3), round(c["end"], 3), c["text"]) for c in back_src]
           == [(a, b, t) for a, b, t in cues])
        ok(f"[{name}] 저장한 번역{ext} 다시 읽기: 줄 수·시각 같고 번역 글", [(round(c["start"], 3), round(c["end"], 3)) for c in back_tr] == [(a, b) for a, b, _t in cues]
           and [c["text"] for c in back_tr] == [subtitle.tidy(s["tr"]) for s in S])
    txt = (out / f"{stem}.ko.txt").read_text(encoding="utf-8")
    ok(f"[{name}] 번역 TXT 에 모든 번역", all(subtitle.tidy(s["tr"]) in txt for s in S))

# 원문 언어를 직접 고르면 그 언어로 번역 요청(글자 추정보다 우선)
p = str(tmp / "영어.vtt")
w.flist.setCurrentRow(list(w.files).index(p))
wait(300)
w.cb_src.setCurrentIndex(w.cb_src.findData("fr"))
job = w.build_job("mt", p)
ok("자막 파일: 고른 원문 언어(fr)가 모든 줄에 들어감", job and all(x["lang"] == "fr" for x in job["segments"]) and job["src"] == "fr")
ok("자막 파일: 자료 자체는 바꾸지 않음(번역 결과가 올 때만 반영)", all(x["lang"] == "en" for x in w.files[p]["segments"]))
w.cb_src.setCurrentIndex(0)
job = w.build_job("mt", p)
ok("원문 언어 ‘자동’이면 글자 추정(en) 그대로", job and all(x["lang"] == "en" for x in job["segments"]))
w.out_dir = old_out
w.close()
wait(300)
for name in FILES:
    edit.project_file(gui.PROJ, str(tmp / name)).unlink(missing_ok=True)
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n== 자막 파일만 번역 시험: {len(RES)}개 중 통과 {sum(RES)}, 실패 {len(RES) - sum(RES)} ==")
sys.exit(0 if all(RES) else 1)
