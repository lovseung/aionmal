"""사용자 수정 데이터 창: AI 번역을 내가 고친 기록을 보고 검수(승인·제외)·중복 정리·내보내기·불러오기·백업."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import corrections as C

COLS = ["상태", "언어", "원문", "AI 최초 번역", "자연화", "내가 고친 번역", "번역 모델", "파일", "고친 때"]
LANGS = {"en": "영어", "ja": "일본어"}
TGT = {"ko": "한국어", "en": "영어", "ja": "일본어"}


class CorrectionsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("내 수정 데이터 — 번역 맞춤 학습용")
        self.resize(1300, 700)
        win.flush_saves()                                    # 방금 고친 것까지 반영
        self.recs = C.load()
        lay = QVBoxLayout(self)
        tip = QLabel("AI 번역을 직접 고친 줄이 자동으로 모입니다(이 PC 안에만 저장). <b>승인</b>한 기록만 맞춤 학습에 씁니다. "
                     "잘못 고쳤거나 학습에 쓰기 싫은 줄은 <b>제외</b>하세요.")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        top = QHBoxLayout()
        self.cb_lang, self.cb_st = QComboBox(), QComboBox()
        for k, v in (("", "모든 언어"), ("en", "영어"), ("ja", "일본어"), ("etc", "그 밖")):
            self.cb_lang.addItem(v, k)
        for k, v in (("", "모든 상태"), *C.STATUS.items()):
            self.cb_st.addItem(v, k)
        self.cb_lang.setToolTip("원문 언어로 거르기(영어·일본어 학습 데이터를 따로 보기)")
        self.cb_st.setToolTip("검수 상태로 거르기")
        for cb in (self.cb_lang, self.cb_st):
            cb.currentIndexChanged.connect(self.fill)
            top.addWidget(cb)
        self.lbl = QLabel()
        top.addWidget(self.lbl, 1)
        lay.addLayout(top)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(True)
        self.table.verticalHeader().hide()
        hh = self.table.horizontalHeader()
        for c in range(len(COLS)):
            hh.setSectionResizeMode(c, QHeaderView.Stretch if c in (2, 3, 4, 5) else QHeaderView.ResizeToContents)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()

        def btn(text, tip, fn, r=row):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            r.addWidget(b)
            return b
        btn("✔ 승인", "고른 기록을 학습에 씀 (여러 줄은 Shift·Ctrl 로 고르기)", lambda: self.set_status("ok"))
        btn("✖ 제외", "고른 기록을 학습에 쓰지 않음(지우지는 않음)", lambda: self.set_status("skip"))
        btn("검수 전으로", "고른 기록을 다시 '검수 전'으로", lambda: self.set_status("new"))
        btn("중복 정리", "원문과 고친 번역이 같은 기록을 하나로 합칩니다(가장 최근 것만 남김). 먼저 자동 백업합니다.", self.dedupe)
        row.addStretch()
        btn("내보내기…", "기록 전부를 파일(JSONL)로 — 다른 PC 로 옮기거나 따로 보관할 때", lambda: self.export(False))
        btn("학습용 내보내기…", "승인한 기록만 파일로 — 맞춤 학습 자료", lambda: self.export(True))
        btn("불러오기…", "내보낸 파일·백업을 지금 기록에 합칩니다(같은 줄은 더 최근에 고친 쪽). 먼저 자동 백업합니다.", self.import_)
        btn("지금 백업", "기록 파일을 백업 폴더에 날짜·시각 이름으로 복사", self.backup)
        btn("백업 폴더 열기", "백업 파일이 있는 폴더를 탐색기로 엽니다", self.open_backup)
        btn("맞춤 학습…", "승인한 기록으로 번역 모델을 내 말투에 맞춥니다(LoRA)", self.open_train)
        btn("닫기", "", self.accept)
        lay.addLayout(row)
        self.fill()

    def shown(self) -> list[dict]:
        lang, st = self.cb_lang.currentData(), self.cb_st.currentData()
        return [r for r in reversed(self.recs)                # 최근 것이 위로
                if (not st or r["status"] == st) and (not lang or (r.get("lang") == lang if lang != "etc" else r.get("lang") not in LANGS))]

    def fill(self):
        self.rows = self.shown()
        self.table.setRowCount(len(self.rows))
        color = {"ok": Qt.darkGreen, "skip": Qt.darkGray}
        for i, r in enumerate(self.rows):
            vals = [C.STATUS.get(r["status"], r["status"]), LANGS.get(r.get("lang"), r.get("lang") or "?") + "→" + TGT.get(r.get("tgt"), r.get("tgt") or "?"),
                    r["src"], r.get("ai", ""), r.get("nat", ""), r["final"], r.get("model", ""),
                    (f"{r['file']} #{r.get('row', '')}" if r.get("file") else ""), r.get("updated", "")]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                it.setToolTip(str(v))
                if c == 0 and r["status"] in color:
                    it.setForeground(color[r["status"]])
                self.table.setItem(i, c, it)
        self.table.resizeRowsToContents()
        n = C.counts(self.recs)
        self.lbl.setText(f"전체 {len(self.recs)}개 · 검수 전 {n['new']} · 승인 {n['ok']} · 제외 {n['skip']} · 영어 {n['en']} · 일본어 {n['ja']}"
                         f"   (보이는 줄 {len(self.rows)})")

    def selected(self) -> list[dict]:
        return [self.rows[i] for i in sorted({ix.row() for ix in self.table.selectedIndexes()})]

    def set_status(self, st: str):
        sel = self.selected()
        if not sel:
            QMessageBox.information(self, "수정 데이터", "표에서 기록을 먼저 고르세요.")
            return
        for r in sel:
            r["status"] = st
        C.save(self.recs)
        self.fill()

    def dedupe(self):
        C.backup("중복정리전")
        n = C.dedupe(self.recs)
        C.save(self.recs)
        self.fill()
        QMessageBox.information(self, "중복 정리", f"같은 기록 {n}개를 합쳤습니다." if n else "합칠 중복 기록이 없습니다.")

    def export(self, only_ok: bool):
        if only_ok and not any(r["status"] == "ok" for r in self.recs):
            QMessageBox.information(self, "학습용 내보내기", "승인한 기록이 없습니다. 기록을 고르고 ‘✔ 승인’을 누르세요.")
            return
        name = "수정데이터_학습용.jsonl" if only_ok else "수정데이터_전체.jsonl"
        p, _ = QFileDialog.getSaveFileName(self, "내보내기", str(Path.home() / "Documents" / name), "JSONL (*.jsonl)")
        if p:
            n = C.export(self.recs, Path(p), only_ok)
            self.win.log(f"수정 데이터 {n}개를 내보냈습니다: {p}")
            QMessageBox.information(self, "내보내기", f"{n}개를 저장했습니다.\n{p}")

    def import_(self):
        p, _ = QFileDialog.getOpenFileName(self, "불러오기", str(Path.home() / "Documents"), "JSONL (*.jsonl)")
        if not p:
            return
        C.backup("불러오기전")
        add, skip = C.import_(self.recs, Path(p))
        C.save(self.recs)
        self.fill()
        QMessageBox.information(self, "불러오기", f"새 기록 {add}개를 넣었습니다. 이미 있던 기록 {skip}개는 더 최근 것으로 맞췄습니다.")

    def backup(self):
        dst = C.backup()
        QMessageBox.information(self, "백업", f"백업했습니다.\n{dst}" if dst else "아직 기록이 없습니다.")

    def open_train(self):
        from .train_ui import TrainDialog
        TrainDialog(self.win).exec()

    def open_backup(self):
        d = C.backup_dir()
        d.mkdir(parents=True, exist_ok=True)
        os.startfile(str(d))  # noqa: S606 — 사용자가 누른 단추로 탐색기 열기
