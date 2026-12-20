"""번역 맞춤 학습 창: 승인한 수정 데이터로 번역 모델에 LoRA(작은 덧붙임 파일)를 학습하고, 적용·원본으로 되돌리기·전후 비교.
학습은 별도 학습 환경(tools/train/python)에서 자식 프로세스로 돈다. 원본 모델은 바뀌지 않는다."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMessageBox, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import hw, corrections, lora, models, paths
from .translate import SYSTEM_LLM


def fmt(sec) -> str:
    if sec is None:
        return "?"
    m, s = divmod(int(sec), 60)
    return f"{m}분 {s:02d}초" if m else f"{s}초"


class TrainDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win, self.proc, self.mode = win, None, ""
        self.setWindowTitle("번역 맞춤 학습 (LoRA)")
        self.resize(1050, 680)
        lay = QVBoxLayout(self)
        intro = QLabel("내가 고친 번역(수정 데이터 창에서 <b>승인</b>한 것)으로 번역 모델을 내 말투에 맞춥니다. "
                       "원본 모델은 그대로 두고 작은 덧붙임 파일(LoRA)만 따로 만들어, 언제든 <b>원본 모델로 되돌릴</b> 수 있습니다.<br>"
                       "<span style='color:#E0A030'>⚠ 학습 결과는 자료의 말투를 그대로 따라 합니다. 욕설을 순화한 자료로 배우면 욕설도 줄어듭니다. "
                       "자료가 적으면 뜻이 틀린 번역이 생길 수 있으니(시험에서 20줄 중 2줄) 꼭 ‘전후 비교’로 확인한 뒤 적용하세요.</span>")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        self.cb_base = QComboBox()
        for k, b in lora.BASES.items():
            if k in models.CATALOG:
                self.cb_base.addItem(f"{models.CATALOG[k]['short']} — {b['note']}", k)
        self.cb_base.setToolTip("맞춤 학습할 번역 모델. 학습에는 같은 모델의 원본(압축 전) 파일이 따로 필요합니다.")
        self.cb_base.currentIndexChanged.connect(self.refresh)
        form.addRow("번역 모델", self.cb_base)
        self.lbl_env = QLabel()
        self.lbl_env.setWordWrap(True)
        row = QHBoxLayout()
        row.addWidget(self.lbl_env, 1)
        self.b_get = QPushButton("원본 받기")
        self.b_get.setToolTip("학습용 원본 모델을 내려받습니다(인터넷 필요, 수십 분). 번역에 쓰는 모델 파일은 바뀌지 않습니다.")
        self.b_get.clicked.connect(self.download)
        row.addWidget(self.b_get)
        form.addRow("준비 상태", row)
        self.lbl_data = QLabel()
        form.addRow("학습 자료", self.lbl_data)
        self.sp_ep = QComboBox()                              # 숫자 칸(QSpinBox)은 스킨에 정의가 없어 흰 바탕에 흰 글씨 → 선택 칸
        for n in range(1, 7):
            self.sp_ep.addItem(f"{n}회" + ("(권장)" if n == 3 else ""), n)
        self.sp_ep.setCurrentIndex(2)
        self.sp_ep.setToolTip("자료를 몇 번 되풀이해 배울지. 많을수록 더 강하게 따라 하지만 오래 걸리고, 너무 많으면 다른 문장에서 어색해질 수 있습니다(권장 3).")
        form.addRow("학습 횟수", self.sp_ep)
        self.ed_name = QLineEdit(time.strftime("%Y-%m-%d_%H-%M"))
        self.ed_name.setToolTip("학습 결과 이름(폴더 이름). 영문·숫자·한글 가능")
        form.addRow("결과 이름", self.ed_name)
        lay.addLayout(form)
        row = QHBoxLayout()
        self.b_start = QPushButton("▶ 학습 시작")
        self.b_start.setToolTip("승인한 수정 데이터로 학습을 시작합니다. 학습 중에는 번역·인식 작업을 할 수 없습니다.")
        self.b_start.clicked.connect(lambda: self.start_train(False))
        self.b_resume = QPushButton("이어서 학습")
        self.b_resume.setToolTip("멈춘 학습을 멈춘 곳부터 이어서 합니다.")
        self.b_resume.clicked.connect(lambda: self.start_train(True))
        self.b_stop = QPushButton("■ 멈춤")
        self.b_stop.setToolTip("지금 단계가 끝나면 멈추고 저장합니다. 나중에 ‘이어서 학습’으로 계속할 수 있습니다.")
        self.b_stop.clicked.connect(self.stop)
        for b in (self.b_start, self.b_resume, self.b_stop):
            row.addWidget(b)
        self.bar = QProgressBar()
        row.addWidget(self.bar, 1)
        lay.addLayout(row)
        self.lbl_prog = QLabel(" ")
        self.lbl_prog.setWordWrap(True)
        lay.addWidget(self.lbl_prog)
        self.lbl_active = QLabel()
        lay.addWidget(self.lbl_active)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["학습 결과", "자료 수", "학습 횟수", "걸린 시간", "오차(처음→끝)", "만든 때"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()

        def btn(text, tip, fn):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
            return b
        self.b_use = btn("이 결과로 번역", "고른 학습 결과를 번역할 때 덧붙입니다(이 번역 모델을 고르면 자동으로).", self.use)
        self.b_orig = btn("원본 모델로 되돌리기", "학습 결과를 쓰지 않고 원본 모델 그대로 번역합니다(학습 결과 파일은 남김).", self.restore)
        self.b_cmp = btn("전후 비교…", "같은 줄을 원본 모델과 학습 결과로 번역해 나란히 보여 줍니다(학습에 안 쓴 ‘검수 전’ 줄 우선).", self.compare)
        btn("폴더 열기", "학습 결과 폴더를 탐색기로 엽니다", self.open_dir)
        row.addStretch()
        btn("닫기", "", self.reject)
        lay.addLayout(row)
        self.refresh()

    # ---------- 상태 ----------
    def key(self) -> str:
        return self.cb_base.currentData() or ""

    def approved(self) -> list[dict]:
        return [r for r in corrections.load() if r["status"] == "ok" and (r.get("tgt") or "ko") == "ko"]

    def refresh(self):
        k = self.key()
        if not k:
            return
        b = lora.BASES[k]
        env, base, gguf = lora.env_ready(), lora.base_ready(k), models.installed(k)
        hw_ok, hw_msg = hw.train_check(b["need_gb"])              # 이 PC 의 그래픽 카드로 이 모델을 학습할 수 있는지(다른 PC 로 옮겨도 자동 판단)
        self.lbl_env.setText(("✔ 학습 환경" if env else "✖ 학습 환경 없음 — 프로그램 폴더에서 <code>py -3.12 installer\\setup_train.py</code> 실행(약 4.7GB, 파이썬 3.12 필요)") + " · "
                             + ("✔ 학습용 원본" if base else f"✖ 학습용 원본 없음({b['size']}, {b['license']})") + " · "
                             + ("✔ 번역 모델" if gguf else "✖ 번역 모델 없음(‘모델’ 창에서 받기)") + " · "
                             + ("✔ 그래픽 카드 " if hw_ok else "✖ ") + hw_msg)
        self.b_get.setVisible(env and not base)
        ap = self.approved()
        n_en = sum(1 for r in ap if r.get("lang") == "en")
        n_ja = sum(1 for r in ap if r.get("lang") == "ja")
        self.lbl_data.setText(f"승인한 기록 {len(ap)}개(영어 {n_en} · 일본어 {n_ja} · 그 밖 {len(ap) - n_en - n_ja}) → 한국어"
                              + ("  ⚠ 너무 적습니다(권장 100개 이상)" if len(ap) < 30 else ""))
        busy = self.proc is not None
        ready = env and base and gguf and hw_ok
        self.b_start.setEnabled(ready and not busy and len(ap) >= 2)
        self.b_resume.setEnabled(ready and not busy and bool(lora.unfinished(k)))
        self.b_stop.setEnabled(busy and self.mode == "train")
        cur = lora.active(self.win.settings, k)
        self.lbl_active.setText(f"지금 번역에 쓰는 것: <b>{cur.parent.name if cur else '원본 모델(학습 결과 안 씀)'}</b>")
        self.items = lora.adapters(k)
        self.table.setRowCount(len(self.items))
        for i, a in enumerate(self.items):
            m = a["meta"]
            ls = m.get("losses") or []
            vals = [a["name"] + ("  ← 사용 중" if cur and a["gguf"] and cur == a["gguf"] else "") + ("" if a["gguf"] else "  (변환 안 됨)"),
                    str(m.get("records", "")), str(m.get("epochs", "")), f"{m.get('minutes', '')}분",
                    f"{ls[0]:.2f} → {ls[-1]:.2f}" if ls else "", m.get("created", "")]
            for c, v in enumerate(vals):
                self.table.setItem(i, c, QTableWidgetItem(v))
        if self.items and self.table.currentRow() < 0:
            self.table.selectRow(0)
        for b in (self.b_use, self.b_cmp):
            b.setEnabled(bool(self.items) and not busy)
        self.b_orig.setEnabled(cur is not None and not busy)

    def chosen(self) -> dict | None:
        r = self.table.currentRow()
        return self.items[r] if 0 <= r < len(self.items) else None

    # ---------- 자식 프로세스 ----------
    def run(self, mode: str, py: Path, args: list[str], env: dict | None = None):
        self.mode, self.buf = mode, b""
        self.proc = QProcess(self)
        e = self.proc.processEnvironment().systemEnvironment()
        for k in ("PYTHONHOME", "PYTHONPATH"):
            e.remove(k)
        for k, v in {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **(env or {})}.items():
            e.insert(k, v)
        self.proc.setProcessEnvironment(e)
        self.proc.setWorkingDirectory(str(paths.ROOT))
        self.proc.readyReadStandardOutput.connect(self.on_out)
        self.proc.readyReadStandardError.connect(self.on_err)
        self.proc.finished.connect(self.on_done)
        self.t0 = time.time()
        self.proc.start(str(py), args)
        self.refresh()

    def on_err(self):
        with open(paths.LOGS / "train_stderr.log", "ab") as f:
            f.write(bytes(self.proc.readAllStandardError()))

    def on_out(self):
        self.buf += bytes(self.proc.readAllStandardOutput())
        *lines, self.buf = self.buf.split(b"\n")
        for ln in lines:
            try:
                m = json.loads(ln.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            t = m.get("t")
            if t == "progress":
                self.bar.setRange(0, max(m["total"], 1))
                self.bar.setValue(m["done"])
                if m.get("stage") == "train":
                    self.lbl_prog.setText(f"학습 {m['done']}/{m['total']}단계 · 오차 {m['loss']:.3f}(작을수록 내 번역에 가까움) · 남은 시간 약 {fmt(m.get('eta'))} · "
                                          f"그래픽 메모리 {m['vram_gb']}GB(학습 최대 {m['vram_peak_gb']}GB) · RAM {m['ram_gb']}GB · CPU {m['cpu']:.0f}%")
                else:
                    self.lbl_prog.setText(f"{'원본 모델' if m['stage'] == 'before' else '학습 결과'}로 번역 중 {m['done']}/{m['total']}")
            elif t == "log":
                self.lbl_prog.setText(m["msg"])
                self.win.log("맞춤 학습: " + m["msg"])
            elif t == "stopped":
                self.lbl_prog.setText(f"멈췄습니다({m['step']}/{m['total']}단계 저장). ‘이어서 학습’으로 계속할 수 있습니다.")
            elif t == "result":
                self.result = m
            elif t == "error":
                self.err = m.get("msg", "")
                (paths.LOGS / "last_error.txt").write_text(m.get("trace", ""), encoding="utf-8")

    def on_done(self, code, _st):
        mode, res, err = self.mode, getattr(self, "result", None), getattr(self, "err", "")
        self.result, self.err = None, ""
        self.proc.deleteLater()
        self.proc, self.mode = None, ""
        self.bar.setRange(0, 100)
        self.bar.setValue(100 if res and not err else 0)
        if err or (code != 0 and not res):
            self.lbl_prog.setText("실패: " + (err or f"종료 코드 {code} (logs/train_stderr.log)"))
            QMessageBox.warning(self, "맞춤 학습", (err or f"작업이 비정상 종료했습니다(코드 {code}).") + "\n\n자세한 내용: logs/last_error.txt, logs/train_stderr.log")
        elif mode == "train" and res and not res.get("stopped"):
            self.bar.setValue(100)
            self.lbl_prog.setText(f"학습 끝({fmt(time.time() - self.t0)}). 번역용 파일로 바꾸는 중…")
            self.run("convert", lora.TRAIN_PY, [str(lora.CONVERT), "--base", str(lora.base_dir(self.key())), "--outtype", "f16",
                                                "--outfile", str(Path(res["adapter"]).parent / "adapter.gguf"), res["adapter"]],
                     {"HF_HUB_OFFLINE": "1", "USE_HUB_KERNELS": "NO"})
            return
        elif mode == "convert":
            self.lbl_prog.setText("끝났습니다. 아래 목록에서 결과를 고르고 ‘전후 비교’로 확인한 뒤 ‘이 결과로 번역’을 누르세요.")
            self.win.log("맞춤 학습 결과를 번역용 파일로 바꿨습니다.")
        elif mode == "download":
            self.lbl_prog.setText("학습용 원본을 받았습니다." if lora.base_ready(self.key()) else "원본 받기가 끝나지 않았습니다(인터넷 확인 후 다시).")
        elif mode == "compare" and res:
            self.show_compare(res)
            self.lbl_prog.setText(f"전후 비교 끝: 내 번역과 닮은 정도 {res['like_before']:.0%} → {res['like_after']:.0%}")
        self.refresh()

    # ---------- 단추 ----------
    def start_train(self, resume: bool):
        k = self.key()
        if self.win.proc:
            QMessageBox.information(self, "맞춤 학습", "인식·번역 작업이 끝난 뒤에 학습하세요(그래픽 메모리를 함께 쓸 수 없음).")
            return
        if resume:
            out = max(lora.unfinished(k), key=lambda p: p.stat().st_mtime)
        else:
            name = "".join(ch for ch in self.ed_name.text().strip() if ch not in '\\/:*?"<>|') or time.strftime("%Y-%m-%d_%H-%M")
            out = lora.root(k) / name
            if out.exists():
                QMessageBox.information(self, "맞춤 학습", f"‘{name}’ 결과가 이미 있습니다. 다른 이름을 쓰세요(덮어쓰지 않음).")
                return
        out.mkdir(parents=True, exist_ok=True)
        data = out / "data.jsonl"
        if not resume:
            corrections.save(self.approved(), data)                # 이 학습에 쓴 자료를 결과와 함께 보관
        stop = paths.CACHE / "train.stop"
        stop.unlink(missing_ok=True)
        job = {"base": str(lora.base_dir(k)), "data": str(data), "out": str(out), "tgt": "ko", "epochs": self.sp_ep.currentData(),
               "lr": 2e-4, "rank": 16, "max_len": 512, "accum": 4, "save_every": 10, "stop_file": str(stop), "opts": {"polish": True},
               "system": SYSTEM_LLM if models.CATALOG[k].get("engine") == "llm" else ""}
        jf = out / "job.json"
        if resume and jf.exists():           # 학습 조건은 처음 값 그대로, 경로만 지금 폴더 기준으로(폴더를 옮긴 뒤 이어서 해도 동작)
            old = json.loads(jf.read_text(encoding="utf-8"))
            job.update({x: old[x] for x in ("tgt", "epochs", "lr", "rank", "max_len", "accum", "save_every", "opts", "system") if x in old})
        jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        self.lbl_prog.setText("학습 준비 중(원본 모델 불러오는 중)…")
        self.bar.setRange(0, 0)
        self.run("train", lora.TRAIN_PY, ["-m", "onmal.lora_train", str(jf)])

    def stop(self):
        if self.proc and self.mode == "train":
            (paths.CACHE / "train.stop").write_text("1", encoding="utf-8")
            self.lbl_prog.setText("멈추는 중… 지금 단계가 끝나면 저장하고 멈춥니다.")

    def download(self):
        k = self.key()
        b = lora.BASES[k]
        if QMessageBox.question(self, "원본 받기", f"{b['repo']} ({b['size']}, {b['license']})를 내려받을까요?\n"
                                f"저장 위치: {lora.base_dir(k)}\n인터넷 속도에 따라 수십 분 걸립니다.") != QMessageBox.Yes:
            return
        self.lbl_prog.setText("학습용 원본을 받는 중… (창을 닫지 마세요)")
        self.bar.setRange(0, 0)
        code = (f"from huggingface_hub import snapshot_download; snapshot_download({b['repo']!r}, local_dir={str(lora.base_dir(k))!r}, max_workers=4)")
        self.run("download", lora.TRAIN_PY, ["-c", code], {"HF_HUB_OFFLINE": "0", "HF_HOME": str(paths.CACHE / "huggingface")})

    def use(self):
        a = self.chosen()
        if not a:
            return
        if not a["gguf"]:
            QMessageBox.information(self, "맞춤 학습", "이 결과는 번역용 파일로 바뀌지 않았습니다(학습이 중간에 끝남). 다시 학습하세요.")
            return
        lora.set_active(self.win.settings, self.key(), a["gguf"])
        self.win.log(f"이제 {models.CATALOG[self.key()]['short']} 로 번역할 때 맞춤 학습 결과 ‘{a['name']}’ 를 덧붙입니다.")
        self.refresh()

    def restore(self):
        lora.set_active(self.win.settings, self.key(), "")
        self.win.log(f"{models.CATALOG[self.key()]['short']}: 원본 모델로 되돌렸습니다(학습 결과 파일은 그대로 있음).")
        self.refresh()

    def compare(self):
        a = self.chosen()
        if not a or not a["gguf"]:
            return
        if self.win.proc:
            QMessageBox.information(self, "전후 비교", "인식·번역 작업이 끝난 뒤에 하세요.")
            return
        recs = corrections.load()
        recs = [r for r in recs if (r.get("final") or "").strip() and (r.get("tgt") or "ko") == "ko"]
        pool = [r for r in recs if r["status"] == "new"]
        note = "학습에 쓰지 않은 ‘검수 전’ 줄"
        if len(pool) < 5:
            pool = [r for r in recs if r["status"] == "ok"]
            note = "학습에 쓴 ‘승인’ 줄(실제보다 좋게 나올 수 있음)"
        pool = pool[-20:]
        if not pool:
            QMessageBox.information(self, "전후 비교", "비교할 수정 데이터가 없습니다.")
            return
        self.cmp_note = note
        jf = paths.CACHE / "lora_compare.json"
        jf.write_text(json.dumps({"key": self.key(), "lora": str(a["gguf"]), "records": pool}, ensure_ascii=False), encoding="utf-8")
        self.bar.setRange(0, 0)
        self.lbl_prog.setText(f"전후 비교 준비 중({note} {len(pool)}개)…")
        py = Path(sys.executable)
        exe = py.with_name("python.exe") if py.with_name("python.exe").exists() else py
        self.run("compare", exe, ["-m", "onmal.lora_eval", str(jf)], {"HF_HUB_OFFLINE": "1"})

    def show_compare(self, res: dict):
        d = QDialog(self)
        d.setWindowTitle(f"전후 비교 — {res['lora']}")
        d.resize(1200, 600)
        v = QVBoxLayout(d)
        v.addWidget(QLabel(f"{self.cmp_note} {res['n']}개 · 내가 고친 번역과 닮은 정도: 원본 모델 <b>{res['like_before']:.0%}</b> → 학습 결과 "
                           f"<b>{res['like_after']:.0%}</b>"))
        t = QTableWidget(res["n"], 4)
        t.setHorizontalHeaderLabels(["원문", "내가 고친 번역", "원본 모델", "학습 결과"])
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setWordWrap(True)
        for c in range(4):
            t.horizontalHeader().setSectionResizeMode(c, QHeaderView.Stretch)
        for i, x in enumerate(res["rows"]):
            for c, k in enumerate(("src", "final", "before", "after")):
                it = QTableWidgetItem(x[k])
                it.setToolTip(x[k])
                t.setItem(i, c, it)
        t.resizeRowsToContents()
        v.addWidget(t)
        b = QPushButton("닫기")
        b.clicked.connect(d.accept)
        v.addWidget(b)
        self.cmp_dlg = d
        QTimer.singleShot(0, d.show)

    def open_dir(self):
        d = lora.root(self.key())
        d.mkdir(parents=True, exist_ok=True)
        os.startfile(str(d))  # noqa: S606

    def reject(self):
        if self.proc:
            if self.mode == "train":
                if QMessageBox.question(self, "맞춤 학습", "학습 중입니다. 멈추고 닫을까요? (멈춘 곳까지 저장되어 나중에 이어서 할 수 있습니다)") != QMessageBox.Yes:
                    return
                self.stop()
                self.proc.waitForFinished(120000)
            else:
                self.proc.kill()
                self.proc.waitForFinished(5000)
        super().reject()
