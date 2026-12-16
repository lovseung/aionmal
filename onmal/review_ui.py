"""AI 문맥 교정 창(Ver 1.16). 제안만 보여 주고, 사용자가 체크한 것만 번역 칸에 적용한다(되돌리기 1번으로 복원).
원문·시각·줄 수는 이 창에서 바꿀 수 없다."""
from __future__ import annotations

import copy
import difflib
import html

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QSplitter, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import models, review

KIND = {"fix": "교정", "level": "말투 변경(화자 확인)", "cut": "원문에 없는 내용 삭제", "big": "길이 크게 바뀜(확인)",
        "soft": "수위 낮아짐(순화·삭제 의심)", "hot": "원문에 없는 강한 표현(확인)"}


def review_models() -> list[str]:
    """교정에 쓸 수 있는(지시를 따르는 LLM) 설치된 모델."""
    return [k for k, m in models.CATALOG.items() if m.get("engine") == "llm" and models.installed(k)]


def diff_html(old: str, new: str) -> tuple[str, str]:
    """글자 단위 차이: 기존 번역은 지운 부분 빨강 취소선, 교정안은 새로 넣은 부분 초록 굵게."""
    a, b = [], []
    esc = lambda s: html.escape(s).replace("\n", "<br>")   # noqa: E731
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == "equal":
            a.append(esc(old[i1:i2]))
            b.append(esc(new[j1:j2]))
        else:
            if i2 > i1:
                a.append(f"<span style='color:#ff6b6b;text-decoration:line-through'>{esc(old[i1:i2])}</span>")
            if j2 > j1:
                b.append(f"<span style='color:#4cd964;font-weight:bold'>{esc(new[j1:j2])}</span>")
    return "".join(a), "".join(b)


class Job(QThread):
    notesDone = Signal(str)
    found = Signal(list)
    prog = Signal(int, int)
    ended = Signal(list, str)          # 문제 목록, 오류('' = 정상)

    def __init__(self, task: str, key: str, segs: list[dict], rows: list[int], notes: str, tgt: str, style: dict | None = None):
        super().__init__()
        self.style = style or {}
        self.task, self.key, self.segs, self.rows, self.notes, self.tgt = task, key, segs, rows, notes, tgt
        self.stop = False

    def run(self):
        from .translate import LlamaServer
        m = models.CATALOG[self.key]
        probs, err = [], ""
        try:
            # 30B 등 큰 모델은 --fit on 으로 일부를 CPU 에(번역과 같은 설정)
            with LlamaServer(models.path(self.key), gpu_layers=None if m.get("fit") else 99, ctx=8192, gen={**(m.get("gen") or {}), **review.GEN},
                             system=review.SYSTEM, parallel=1) as srv:
                if self.stop:
                    pass
                elif self.task == "notes":
                    out, _r = srv.chat_ex(review.context_prompt(self.segs, self.tgt), 700)
                    self.notesDone.emit(review.tidy_notes(out))
                else:
                    probs = review.run(srv, self.segs, self.rows, self.notes, self.tgt, emit=self.found.emit,
                                       progress=self.prog.emit, cancelled=lambda: self.stop, **self.style)
        except Exception as e:                                   # 모델 실행 실패·메모리 부족 등: 창은 살아 있게
            err = f"{type(e).__name__}: {e}"
        self.ended.emit(probs, err)


class ReviewDialog(QDialog):
    def __init__(self, win, rows: list[int] | None):
        super().__init__(win)
        self.win, self.path = win, win.cur
        self.d = win.files[self.path]
        segs = self.d["segments"]
        self.rows = [i for i in (rows if rows else range(len(segs))) if (segs[i].get("tr") or "").strip()]
        self.tgt = self.d.get("tgt") or "ko"
        self.items: list[dict] = []
        self.job: Job | None = None
        self.setWindowTitle(f"AI 문맥 교정 — {'선택한 ' if rows else '전체 '}{len(self.rows)}줄")
        self.resize(1280, 820)
        v = QVBoxLayout(self)

        top = QHBoxLayout()
        top.addWidget(QLabel("교정 모델"))
        self.cb_model = QComboBox()
        for k in review_models():
            self.cb_model.addItem(models.CATALOG[k].get("short") or k, k)
        cur = win.cb_mt.currentData()
        i = self.cb_model.findData(cur if cur in review_models() else models.DEFAULT_MT)
        self.cb_model.setCurrentIndex(max(i, 0))
        self.cb_model.setToolTip("<b>교정 모델</b><br>지시를 따르는 언어 모델만 나옵니다. 기본 Gemma 4 12B(실측 40줄 약 45초, 그래픽 메모리 약 10GB).<br>"
                                 "번역 전용 Hy-MT3 는 교정 지시를 따르지 못해(실측 제안 0개) 목록에 없습니다.")
        top.addWidget(self.cb_model)
        top.addWidget(QLabel(f"번역 언어: {self.tgt}"))
        top.addWidget(QLabel("   교정 스타일"))
        self.cb_style = QComboBox()
        for k, (label, _p) in review.STYLES.items():
            self.cb_style.addItem(label, k)
        self.cb_style.setCurrentIndex(max(self.cb_style.findData(self.d.get("review_style", "keep")), 0))
        self.cb_style.setToolTip("<b>교정 스타일</b> — 고른 스타일의 지시가 실제로 모델에 들어갑니다.<br>"
                                 "원문 수위 유지: 실제 문제만 고치고 수위 그대로(기본)<br>더 강하게: 원문보다 약하게 들리는 줄을 더 직설적으로<br>"
                                 "순화 없이 자연스럽게: 욕설·노골적 표현을 그대로 둔 채 입말로<br>의역 추가: 직역에 얽매이지 않고 재구성<br>더 강하게 + 의역 추가: 두 가지를 함께(자유롭게 재구성하면서 더 직설적으로)<br>원문 수위 유지 + 의역 추가: 자유롭게 재구성하되 수위는 원문 그대로<br>"
                                 "원문 충실 번역: 어색한 부분만 최소로<br>사용자 지정: 오른쪽 칸에 쓴 방향대로<br><br>"
                                 "어떤 스타일이든 ‘번역 지시문’ 창의 사용자 지시·문체가 가장 먼저 적용됩니다.")
        top.addWidget(self.cb_style)
        self.ed_custom = QLineEdit(self.d.get("review_custom", ""))
        self.ed_custom.setPlaceholderText("사용자 지정 교정 방향 (예: 남자 대사는 거칠고 짧게, 신음은 그대로)")
        self.ed_custom.setToolTip("‘사용자 지정’을 골랐을 때 모델에 그대로 들어가는 교정 지시. 다른 기본 규칙보다 우선합니다.")
        self.ed_custom.setMinimumWidth(320)
        top.addWidget(self.ed_custom, 1)
        self.cb_style.currentIndexChanged.connect(lambda _i: self.ed_custom.setEnabled(self.cb_style.currentData() == "custom"))
        self.ed_custom.setEnabled(self.cb_style.currentData() == "custom")
        top.addStretch(1)
        v.addLayout(top)

        v.addWidget(QLabel("문맥 정리(인물·관계·말투·호칭) — AI 초안을 만든 뒤 틀린 곳을 고치세요. 교정은 이 내용을 기준으로 합니다."))
        self.notes = QPlainTextEdit(self.d.get("review_notes", ""))
        self.notes.setPlaceholderText("예) 남자: 아줌마에게 반말, ‘아줌마’라고 부름 / 여자: 존댓말, ‘유세이 군’이라고 부름\n"
                                      "비워 두면 말투는 바꾸지 않습니다(같은 인물 안에서 어긋난 것만).")
        self.notes.setMinimumHeight(40)
        self.notes.setToolTip("교정 기준이 되는 문맥 메모. 파일마다 따로 기억합니다. 아래 경계선을 끌어 높이를 바꿀 수 있습니다.")
        # 문맥 정리 칸 | (단추 줄 + 제안 표) 를 위아래로 나눠 경계선으로 높이 조절(위치는 기억)
        self.split = QSplitter(Qt.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(8)
        self.split.addWidget(self.notes)
        lower = QWidget()
        v_low = QVBoxLayout(lower)
        v_low.setContentsMargins(0, 0, 0, 0)
        self.split.addWidget(lower)
        self.split.setStretchFactor(1, 1)
        v.addWidget(self.split, 1)

        row = QHBoxLayout()
        self.b_notes = QPushButton("AI로 문맥 정리 만들기")
        self.b_notes.setToolTip("자막 앞부분(최대 300줄)을 읽고 상황·인물·관계·말투 초안을 만듭니다. 기존 메모를 덮어쓰기 전에 묻습니다.")
        self.b_notes.clicked.connect(lambda: self.start("notes"))
        self.b_run = QPushButton("교정 시작")
        self.b_run.setToolTip("문장 단위 묶음(약 12줄)과 앞뒤 줄 문맥으로 번역문만 검토합니다. 원문·시각은 바꾸지 않습니다.")
        self.b_run.clicked.connect(lambda: self.start("review"))
        self.b_stop = QPushButton("멈춤")
        self.b_stop.setToolTip("지금 묶음까지만 하고 멈춥니다. 이미 나온 제안은 남습니다.")
        self.b_stop.clicked.connect(self.stop)
        self.b_stop.setEnabled(False)
        self.lbl = QLabel("")
        for w in (self.b_notes, self.b_run, self.b_stop):
            row.addWidget(w)
        row.addWidget(self.lbl, 1)
        v_low.addLayout(row)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["적용", "번호", "원문", "기존 번역", "교정안", "분류 · 이유"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.table.horizontalHeader()
        for c, mode in enumerate((QHeaderView.ResizeToContents, QHeaderView.ResizeToContents, QHeaderView.Stretch,
                                  QHeaderView.Stretch, QHeaderView.Stretch, QHeaderView.Interactive)):
            hh.setSectionResizeMode(c, mode)
        self.table.setColumnWidth(5, 220)
        self.table.verticalHeader().setVisible(False)
        self.table.setToolTip("체크한 제안만 적용됩니다. 기존 번역의 빨간 취소선 = 지울 부분, 교정안의 초록 = 새로 넣은 부분.<br>"
                              "‘말투 변경’(화자를 글만 보고 추정해 틀릴 수 있음)·‘길이 크게 바뀜’·‘원문에 없는 내용 삭제’·‘수위 낮아짐’·‘원문에 없는 강한 표현’은 확인하도록 체크를 꺼 둡니다.")
        self.table.cellDoubleClicked.connect(lambda r, _c: self.win.select_row(self.items[r]["row"]) if r < len(self.items) else None)
        v_low.addWidget(self.table, 1)
        st = win.settings.value("review/split")
        if st:
            self.split.restoreState(st)
        else:
            self.split.setSizes([170, 600])
        g = win.settings.value("review/geometry")
        if g:
            self.restoreGeometry(g)

        bot = QHBoxLayout()
        for text, fn, tip in (("모두 체크", lambda: self.check_all(True), "모든 제안을 체크"),
                              ("모두 해제", lambda: self.check_all(False), "모든 체크 해제"),
                              ("교정만 체크", self.check_fix, "‘교정’ 분류만 체크(말투 변경·길이 크게 바뀜·내용 삭제는 해제)")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            bot.addWidget(b)
        bot.addStretch(1)
        self.b_apply = QPushButton("체크한 것 적용")
        self.b_apply.setToolTip("체크한 줄의 번역만 교정안으로 바꿉니다. 한 번에 적용한 것은 Ctrl+Z 한 번으로 되돌립니다. 적용한 줄은 목록에서 빠집니다.")
        self.b_apply.clicked.connect(self.apply)
        b_close = QPushButton("닫기")
        b_close.setToolTip("체크만 하고 적용하지 않은 제안은 버립니다(이미 적용한 것은 그대로).")
        b_close.clicked.connect(self.close)
        bot.addWidget(self.b_apply)
        bot.addWidget(b_close)
        v.addLayout(bot)
        self.update_count()

    # ---------- 실행 ----------
    def start(self, task: str):
        if self.job or self.win.proc:
            if self.win.proc:
                QMessageBox.information(self, "AI 교정", "인식·번역 작업이 진행 중입니다. 끝난 뒤에 하세요(그래픽 메모리를 함께 쓰면 멈출 수 있음).")
            return
        key = self.cb_model.currentData()
        if not key:
            QMessageBox.information(self, "AI 교정", "교정에 쓸 언어 모델이 없습니다. 모델 창에서 Gemma 4 12B 등을 받으세요.")
            return
        if task == "notes" and self.notes.toPlainText().strip() and QMessageBox.question(
                self, "AI 교정", "지금 문맥 메모를 AI 초안으로 바꿀까요?") != QMessageBox.Yes:
            return
        if task == "review":
            if not self.rows:
                QMessageBox.information(self, "AI 교정", "번역된 줄이 없습니다. 먼저 번역하세요.")
                return
            self.d["review_notes"] = self.notes.toPlainText()
            self.clear_items()
        self.job = Job(task, key, copy.deepcopy(self.d["segments"]), self.rows, self.notes.toPlainText(), self.tgt, self.style_args())
        self.job.notesDone.connect(self.notes.setPlainText)
        self.job.found.connect(self.add_items)
        self.job.prog.connect(lambda k, n: self.lbl.setText(f"교정 중 {k}/{n} 묶음 · 제안 {len(self.items)}줄"))
        self.job.ended.connect(self.ended)
        self.lbl.setText("모델 불러오는 중…" if task == "review" else "문맥 정리 중(모델 불러오는 중)…")
        self.set_busy(True)
        self.job.start()

    def style_args(self) -> dict:
        """지금 고른 스타일 + 번역 지시문 창의 사용자 지시·문체(최우선). 교정 시작 때마다 새로 읽는다."""
        from . import prompt_ui
        o = prompt_ui.load_opts()
        user = "\n".join(x for x in ((("Style: " + o["style"].strip()) if o.get("style", "").strip() else ""),
                                     o.get("instructions", "")) if x.strip())
        self.save_style()
        return {"style": self.cb_style.currentData(), "custom": self.ed_custom.text(), "user": user}

    def save_style(self):
        st, cu = self.cb_style.currentData(), self.ed_custom.text()
        if self.d.get("review_style", "keep") != st or self.d.get("review_custom", "") != cu:
            self.d["review_style"], self.d["review_custom"] = st, cu
            self.win.mark_dirty(self.path)

    def stop(self):
        if self.job:
            self.job.stop = True
            self.lbl.setText("멈추는 중(지금 묶음까지)…")

    def ended(self, probs: list, err: str):
        task = self.job.task if self.job else ""
        self.job = None
        self.set_busy(False)
        if err:
            self.lbl.setText("실패: " + err[:120])
            self.win.log("AI 교정 실패: " + err)
            return
        if task == "notes":
            self.lbl.setText("문맥 정리 초안을 만들었습니다. 틀린 곳을 고친 뒤 ‘교정 시작’.")
            return
        warn = sum(it["kind"] in ("soft", "hot") for it in self.items)
        self.lbl.setText(f"교정 끝: 제안 {len(self.items)}줄" + (f" · 수위 경고 {warn}줄(체크 꺼짐)" if warn else "")
                         + (f" · 건너뛴 묶음·문제 {len(probs)}건(로그 참고)" if probs else ""))
        self.win.log(f"AI 교정({self.cb_style.currentText()}): {len(self.rows)}줄 검토, 제안 {len(self.items)}줄, 수위 경고 {warn}줄")
        for p in probs:
            self.win.log("AI 교정: " + p)

    def set_busy(self, on: bool):
        for w in (self.b_notes, self.b_run, self.cb_model, self.cb_style, self.b_apply):
            w.setEnabled(not on)
        self.b_stop.setEnabled(on)

    def closeEvent(self, e):
        if self.job:
            self.job.stop = True
            self.lbl.setText("멈추는 중…")
            self.job.wait(120000)                    # 지금 묶음이 끝나고 모델을 내릴 때까지
        self.save_style()
        self.win.settings.setValue("review/split", self.split.saveState())
        self.win.settings.setValue("review/geometry", self.saveGeometry())
        if self.d.get("review_notes", "") != self.notes.toPlainText():
            self.d["review_notes"] = self.notes.toPlainText()
            self.win.mark_dirty(self.path)               # 메모만 고쳐도 작업 기록에 저장
        super().closeEvent(e)

    # ---------- 제안 표 ----------
    def clear_items(self):
        self.items = []
        self.table.setRowCount(0)
        self.update_count()

    def add_items(self, sugg: list):
        for s in sugg:
            r = self.table.rowCount()
            self.table.insertRow(r)
            cb = QCheckBox()
            cb.setChecked(s["kind"] == "fix")
            cb.toggled.connect(self.update_count)
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(6, 0, 0, 0)
            h.addWidget(cb)
            self.table.setCellWidget(r, 0, w)
            self.table.setItem(r, 1, QTableWidgetItem(str(s["row"] + 1)))
            self.table.setItem(r, 2, QTableWidgetItem(s["src"]))
            a, b = diff_html(s["old"], s["new"])
            for c, text in ((3, a), (4, b)):
                lb = QLabel(text)
                lb.setTextFormat(Qt.RichText)
                lb.setWordWrap(True)
                lb.setContentsMargins(4, 2, 4, 2)
                self.table.setCellWidget(r, c, lb)
            self.table.setItem(r, 5, QTableWidgetItem(f"[{KIND[s['kind']]}] {s['reason']}"))
            self.items.append({**s, "cb": cb})
        self.table.resizeRowsToContents()
        self.update_count()

    def check_all(self, on: bool):
        for it in self.items:
            it["cb"].setChecked(on)

    def check_fix(self):
        for it in self.items:
            it["cb"].setChecked(it["kind"] == "fix")

    def update_count(self, *_):
        n = sum(it["cb"].isChecked() for it in self.items)
        self.b_apply.setText(f"체크한 것 적용 ({n})")

    def apply(self):
        chosen = [it for it in self.items if it["cb"].isChecked()]
        if not chosen:
            return
        if self.win.cur != self.path:
            QMessageBox.information(self, "AI 교정", "다른 파일이 열려 있습니다. 교정한 파일을 다시 고른 뒤 적용하세요.")
            return
        skipped = []

        def fn(segs, _d):
            for it in chosen:
                s = segs[it["row"]]
                if (s.get("tr") or "") != it["old"]:     # 창을 연 뒤 사용자가 그 줄을 고쳤으면 덮어쓰지 않음
                    skipped.append(it["row"] + 1)
                    continue
                s["tr"], s["tr_flag"], s["edited"] = it["new"], "", True
        if not self.win.apply(fn, f"AI 교정 {len(chosen) - len(skipped)}줄", chosen[0]["row"]):
            if skipped:
                QMessageBox.information(self, "AI 교정", "체크한 줄이 창을 연 뒤에 바뀌어 적용하지 않았습니다: " + ", ".join(map(str, skipped)))
            return
        done = {it["row"] for it in chosen if it["row"] + 1 not in skipped}
        for r in reversed(range(len(self.items))):
            if self.items[r]["row"] in done:
                self.table.removeRow(r)
                del self.items[r]
        self.update_count()
        self.lbl.setText(f"{len(done)}줄 적용(Ctrl+Z 로 되돌리기)" + (f" · 바뀐 줄이라 건너뜀: {skipped}" if skipped else ""))
