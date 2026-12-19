"""번역 지시문(프롬프트)·용어집 편집 창. 7B·30B 모든 번역 모델에 같은 형식(Hy-MT3 공식 형식)으로 들어간다.
설정: CONFIG/mt_prompt.json {"current": {...}, "presets": {이름: {...}}}, 용어집: CONFIG/glossary.csv"""
from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QRadioButton, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from . import glossary, paths
from .translate import DEFAULT_OPTS, build_prompt, glossary_hits

CFG = paths.CONFIG / "mt_prompt.json"
GLOSS = paths.CONFIG / "glossary.csv"
MARK = paths.CONFIG / "glossary_starter_ver.txt"
STYLES = ["", "반말 — 친구·연인끼리 편한 말투", "존댓말 — 처음 만난 사이", "거칠고 저속한 말투", "속삭이듯 야하고 끈적한 말투",
          "명령조·가학적인 말투"]
FIELDS = ("intensity", "polish", "no_period", "style", "instructions", "background", "use_glossary", "skip_interj")


def _read() -> dict:
    try:
        return json.loads(CFG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"current": {}, "presets": {}}


def load_glossary() -> list[list[str]]:
    if not GLOSS.exists():
        glossary.save(GLOSS, glossary.STARTER)            # 처음 한 번 기본 성인물 용어집을 넣어 둔다
        MARK.write_text(glossary.STARTER_VER, encoding="utf-8")
    try:
        rows = glossary.load(GLOSS)
        if (MARK.read_text(encoding="utf-8").strip() if MARK.exists() else "") != glossary.STARTER_VER:
            rows, _n = glossary.merge_starter(rows)       # 새 버전 기본 용어 중 없는 것만 한 번 덧붙임(사용자 줄은 그대로)
            glossary.save(GLOSS, rows)
            MARK.write_text(glossary.STARTER_VER, encoding="utf-8")
        return rows
    except (OSError, ValueError):
        return []


def load_opts() -> dict:
    """작업에 넘길 번역 옵션(용어집 포함)."""
    cur = {k: v for k, v in _read().get("current", {}).items() if k in FIELDS}
    return {**DEFAULT_OPTS, **cur, "glossary": load_glossary()}


def summary(o: dict) -> str:
    """메인 화면 한 줄 요약."""
    parts = ["수위: " + ("더 강하게" if o["intensity"] == "boost" else "원문 그대로")]
    if o["no_period"]:
        parts.append("마침표 없음")
    if o["style"]:
        parts.append("문체: " + o["style"].split(" — ")[0])
    if o["instructions"].strip():
        parts.append(f"지시 {len([x for x in o['instructions'].splitlines() if x.strip()])}줄")
    if o.get("skip_interj"):
        parts.append("감탄사 줄 번역 비움")
    if o["use_glossary"]:
        parts.append(f"용어집 {len(o['glossary'])}개")
    return " · ".join(parts)


class PromptDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("번역 지시문 · 용어집")
        self.resize(860, 680)
        self.data = _read()
        v = QVBoxLayout(self)
        tip = QLabel("여기서 정한 지시는 모든 번역 모델(Hy-MT3 7B·30B, Gemma, gpt-oss, Qwen3)에 같은 형식으로 전달됩니다. "
                     "마우스를 올리면 항목마다 자세한 설명과 예시가 나옵니다.")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        v.addWidget(tip)

        row = QHBoxLayout()
        row.addWidget(QLabel("프리셋"))
        self.cb_preset = QComboBox()
        self.cb_preset.setToolTip("<b>프리셋</b><br>자주 쓰는 지시문 묶음을 이름을 붙여 저장해 두고 골라 씁니다.<br>"
                                  "예) ‘일본 AV 기본’, ‘영어 대사 원문 그대로’")
        self.cb_preset.setMinimumWidth(220)
        self.cb_preset.activated.connect(self.pick_preset)
        row.addWidget(self.cb_preset)
        b = QPushButton("프리셋으로 저장…")
        b.setToolTip("지금 화면의 지시(용어집 제외)를 새 이름으로 저장합니다. 같은 이름이면 덮어씁니다.")
        b.clicked.connect(self.save_preset)
        row.addWidget(b)
        b = QPushButton("프리셋 삭제")
        b.setToolTip("고른 프리셋을 목록에서 지웁니다(지금 화면의 내용은 그대로).")
        b.clicked.connect(self.del_preset)
        row.addWidget(b)
        b = QPushButton("기본값으로")
        b.setToolTip("수위 ‘더 강하게’, 다듬기 켬, 마침표 빼기 켬, 문체·지시문·배경 비움, 용어집 사용 켬")
        b.clicked.connect(lambda: self.fill(DEFAULT_OPTS))
        row.addWidget(b)
        row.addStretch()
        v.addLayout(row)

        tabs = QTabWidget()
        tabs.addTab(self._tab_rules(), "지시")
        tabs.addTab(self._tab_gloss(), "용어집")
        tabs.addTab(self._tab_preview(), "미리보기")
        tabs.currentChanged.connect(lambda i: i == 2 and self.update_preview())
        v.addWidget(tabs, 1)

        row = QHBoxLayout()
        row.addStretch()
        ok = QPushButton("확인")
        ok.setObjectName("primary")
        ok.setToolTip("저장하고 닫습니다. 다음 번역부터 적용됩니다.")
        ok.clicked.connect(self.accept_save)
        no = QPushButton("취소")
        no.clicked.connect(self.reject)
        row.addWidget(ok)
        row.addWidget(no)
        v.addLayout(row)
        self.fill({**DEFAULT_OPTS, **self.data.get("current", {})})
        self.fill_presets()

    # ---------- 탭 ----------
    def _tab_rules(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<b>항상 들어가는 기본 지시</b>: 생략·삭제 금지 · 욕설·성적 표현 검열/순화 금지 · 말투·감정 유지 · 해설 출력 금지"))
        row = QHBoxLayout()
        row.addWidget(QLabel("수위"))
        self.rb_keep = QRadioButton("원문 수위 그대로")
        self.rb_keep.setToolTip("<b>원문 수위 그대로</b><br>원문에 없는 욕이나 노골적인 말은 덧붙이지 않습니다.<br>"
                                "예) “Fuck me” → “박아줘” / “Kiss me” → “키스해 줘”")
        self.rb_boost = QRadioButton("더 강하게 (기본)")
        self.rb_boost.setToolTip("<b>더 강하게</b><br>원문보다 약하게 들리면 더 자극적이고 선정적인 표현으로 바꿉니다.<br>"
                                 "없던 사건을 지어내지는 않습니다.<br>예) “It feels good” → “존나 좋아, 미치겠어”")
        g = QButtonGroup(self)
        g.addButton(self.rb_keep)
        g.addButton(self.rb_boost)
        row.addWidget(self.rb_keep)
        row.addWidget(self.rb_boost)
        row.addStretch()
        v.addLayout(row)
        self.ck_polish = QCheckBox("자연스럽게 다듬기")
        self.ck_polish.setToolTip("<b>자연스럽게 다듬기</b><br>직역투 대신 그 장면에서 한국 사람이 실제로 할 말처럼 씁니다.<br>"
                                  "예) “I like to hear the baby.” → 직역: “난 아기 소리 듣는 거 좋아해” / 다듬기: “애기 목소리 듣는 게 좋아”")
        self.ck_period = QCheckBox("대사 끝 마침표(.) 빼기")
        self.ck_period.setToolTip("<b>대사 끝 마침표 빼기</b><br>번역 줄 끝의 ‘.’과 ‘。’를 지워 순수 대사만 남깁니다.<br>"
                                  "물음표·느낌표·말줄임표(…)는 남깁니다.<br>예) “여기 좋아해.” → “여기 좋아해” / “그래?” → “그래?”")
        self.ck_gloss = QCheckBox("용어집 사용")
        self.ck_gloss.setToolTip("<b>용어집 사용</b><br>원문에 용어집 단어가 나오면 정해 둔 번역을 쓰게 합니다(그 문장에 나온 단어만 전달).<br>"
                                 "번역에 정한 말이 없으면 표에 ‘⚠ 용어집 미적용’으로 표시합니다.")
        self.ck_interj = QCheckBox("신음·감탄사만 있는 줄은 번역하지 않음")
        self.ck_interj.setToolTip("<b>신음·감탄사만 있는 줄은 번역하지 않음</b> (기본 켬)<br>원문 줄 전체가 감탄사·신음뿐이면 번역 모델에 보내지 않고 "
                                  "<b>번역 칸을 비웁니다</b>(원문 언어가 번역 칸에 남지 않음. 번역 자막 파일에서도 빠짐).<br>예) あっ / あっあっ / んっ / はぁ / Hmm. / Oh. → 빈칸<br>"
                                  "뜻이 있는 문장이 이어지면 감탄사까지 함께 번역합니다.<br>예) あっ、そこ気持ちいい → 아, 거기 기분 좋아<br>"
                                  "번역 모델은 ‘번역하지 말 것’ 지시를 잘 지키지 못해 프로그램이 직접 거릅니다.<br>"
                                  "단독 소리 줄도 번역하게 하려면(예: 지시문 ‘신음은 한국어 의성어로’) 이 칸을 끄세요. 문장 속 감탄사는 사용자 지시문이 우선합니다.")
        for c in (self.ck_polish, self.ck_period, self.ck_gloss, self.ck_interj):
            v.addWidget(c)
        row = QHBoxLayout()
        row.addWidget(QLabel("문체"))
        self.cb_style = QComboBox()
        self.cb_style.setEditable(True)
        self.cb_style.addItems(STYLES)
        self.cb_style.setToolTip("<b>문체</b><br>대사 말투를 정합니다. 목록에서 고르거나 직접 적으세요.<br>"
                                 "예) 반말 / 존댓말 / ‘남자는 거친 반말, 여자는 애교 섞인 반말’")
        row.addWidget(self.cb_style, 1)
        v.addLayout(row)
        v.addWidget(QLabel("사용자 지시문 (한 줄에 하나, 한국어·영어 모두 가능)"))
        self.ed_inst = QPlainTextEdit()
        self.ed_inst.setPlaceholderText("예)\n신음 소리는 ‘아앙’, ‘하읏’ 처럼 한국어 의성어로 옮길 것\n"
                                        "“先生”은 ‘선생님’으로 옮길 것\n한 줄은 16글자 안쪽으로 짧게")
        self.ed_inst.setToolTip("<b>사용자 지시문</b><br>모델에게 줄 지시를 자유롭게 적습니다. 한 줄이 지시 하나가 됩니다.<br>"
                                "예) ‘감탄사는 줄이지 말고 그대로 살릴 것’")
        v.addWidget(self.ed_inst, 1)
        v.addWidget(QLabel("배경 정보 (작품·등장인물 설명)"))
        self.ed_bg = QPlainTextEdit()
        self.ed_bg.setPlaceholderText("예) 등장인물: 유키(여, 20대 회사원), 타카시(남, 유키의 상사). 둘은 불륜 관계. 장소: 출장지 호텔")
        self.ed_bg.setToolTip("<b>배경 정보</b><br>누가 누구에게 말하는지 알려 주면 말투·호칭이 정확해집니다.<br>"
                              "예) ‘엄마 친구와 아들 친구 사이, 여자가 연상’")
        self.ed_bg.setMaximumHeight(90)
        v.addWidget(self.ed_bg)
        return w

    def _tab_gloss(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        hint = QLabel("원문에 이 단어가 나오면 정한 번역을 쓰게 합니다. 영어·프랑스어는 낱말 단위로만 찾습니다(cock ≠ cocktail). "
                      "‘번역 언어’를 비우면 모든 번역 언어에 씁니다. ‘원문 언어’(en·ja·zh·fr 등)를 적으면 그 언어 원문에만 씁니다. "
                      "번역을 ‘보지/씹’처럼 / 로 여러 개 적으면 첫 번째를 쓰고, 검사할 때는 어느 것이든 맞으면 통과합니다.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        v.addWidget(hint)
        self.tbl = QTableWidget(0, len(glossary.HEADER))
        self.tbl.setHorizontalHeaderLabels(glossary.HEADER)
        self.tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setToolTip("칸을 두 번 누르면 고칩니다. 예) 원문 ‘おまんこ’ · 번역 ‘보지’ · 번역 언어 ‘ko’")
        v.addWidget(self.tbl, 1)
        row = QHBoxLayout()
        for text, tip, fn in (("줄 추가", "빈 줄을 하나 추가합니다.", self.add_row),
                              ("선택 줄 삭제", "고른 줄을 지웁니다.", self.del_rows),
                              ("기본 용어집 넣기", f"성인물 기본 용어 {len(glossary.STARTER)}개(영·일·중·불·서·독 → 한국어) 중 없는 것만 추가합니다.", self.add_starter),
                              ("CSV 가져오기…", "엑셀 등에서 만든 CSV(원문, 번역, 번역 언어, 메모)를 불러와 더합니다.", self.import_csv),
                              ("CSV 내보내기…", "지금 용어집을 CSV 로 저장합니다(엑셀에서 열림).", self.export_csv)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        self.set_rows(load_glossary())
        return w

    def _tab_preview(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel("시험 문장"))
        self.ed_sample = QLineEdit("おまんこ気持ちいい、もっと突いて")
        self.ed_sample.setToolTip("이 문장을 번역할 때 모델에게 실제로 보내는 지시문을 아래에 보여 줍니다.")
        self.ed_sample.textChanged.connect(self.update_preview)
        row.addWidget(self.ed_sample, 1)
        row.addWidget(QLabel("→ 한국어"))
        v.addLayout(row)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        v.addWidget(self.preview, 1)
        return w

    # ---------- 값 ----------
    def fill(self, o: dict):
        o = {**DEFAULT_OPTS, **o}
        (self.rb_boost if o["intensity"] == "boost" else self.rb_keep).setChecked(True)
        self.ck_polish.setChecked(bool(o["polish"]))
        self.ck_period.setChecked(bool(o["no_period"]))
        self.ck_gloss.setChecked(bool(o["use_glossary"]))
        self.ck_interj.setChecked(bool(o["skip_interj"]))
        self.cb_style.setCurrentText(o["style"])
        self.ed_inst.setPlainText(o["instructions"])
        self.ed_bg.setPlainText(o["background"])

    def opts(self) -> dict:
        return {"intensity": "boost" if self.rb_boost.isChecked() else "faithful", "polish": self.ck_polish.isChecked(),
                "no_period": self.ck_period.isChecked(), "use_glossary": self.ck_gloss.isChecked(),
                "skip_interj": self.ck_interj.isChecked(),
                "style": self.cb_style.currentText().strip(), "instructions": self.ed_inst.toPlainText(),
                "background": self.ed_bg.toPlainText()}

    def rows(self) -> list[list[str]]:
        out = []
        for r in range(self.tbl.rowCount()):
            vals = [(self.tbl.item(r, c).text().strip() if self.tbl.item(r, c) else "") for c in range(len(glossary.HEADER))]
            if vals[0] and vals[1]:
                out.append(vals)
        return out

    def set_rows(self, rows):
        self.tbl.setRowCount(0)
        for r in rows:
            self.add_row(r)

    def add_row(self, vals=None):
        r = self.tbl.rowCount()
        self.tbl.insertRow(r)
        for c, val in enumerate((vals if isinstance(vals, list) else ["", "", "ko", "", ""])):
            self.tbl.setItem(r, c, QTableWidgetItem(val))

    def del_rows(self):
        for r in sorted({i.row() for i in self.tbl.selectedIndexes()}, reverse=True):
            self.tbl.removeRow(r)

    def add_starter(self):
        rows, n = glossary.merge_starter(self.rows())
        self.set_rows(rows)
        QMessageBox.information(self, "용어집", f"기본 용어 {n}개를 추가했습니다.")

    def import_csv(self):
        f, _ = QFileDialog.getOpenFileName(self, "용어집 가져오기", "", "CSV (*.csv)")
        if f:
            try:
                for r in glossary.load(f):
                    self.add_row(r)
            except (OSError, ValueError, UnicodeDecodeError) as e:
                QMessageBox.warning(self, "용어집", f"읽지 못했습니다(UTF-8 CSV 인지 확인하세요): {e}")

    def export_csv(self):
        f, _ = QFileDialog.getSaveFileName(self, "용어집 내보내기", "용어집.csv", "CSV (*.csv)")
        if f:
            glossary.save(f, self.rows())

    def update_preview(self):
        o = {**self.opts(), "glossary": self.rows()}
        src = self.ed_sample.text()
        hits = glossary_hits(src, o["glossary"], "ko") if o["use_glossary"] else []
        self.preview.setPlainText(build_prompt(src, "ko", ["(앞 대사 최대 3줄이 여기에 들어갑니다)"], o)
                                  + f"\n\n────────\n이 문장에 쓰인 용어집: {', '.join(a for a, _ in hits) or '없음'}")

    # ---------- 프리셋 ----------
    def fill_presets(self):
        self.cb_preset.clear()
        self.cb_preset.addItem("(현재 설정)")
        self.cb_preset.addItems(sorted(self.data.get("presets", {})))

    def pick_preset(self, i: int):
        if i > 0:
            self.fill(self.data["presets"][self.cb_preset.currentText()])

    def save_preset(self):
        name, ok = QInputDialog.getText(self, "프리셋 저장", "이름", text=self.cb_preset.currentText() if self.cb_preset.currentIndex() > 0 else "")
        if ok and name.strip():
            self.data.setdefault("presets", {})[name.strip()] = self.opts()
            self._write()
            self.fill_presets()
            self.cb_preset.setCurrentText(name.strip())

    def del_preset(self):
        if self.cb_preset.currentIndex() > 0:
            self.data["presets"].pop(self.cb_preset.currentText(), None)
            self._write()
            self.fill_presets()

    def _write(self):
        CFG.parent.mkdir(parents=True, exist_ok=True)
        CFG.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")

    def accept_save(self):
        self.data["current"] = self.opts()
        self._write()
        glossary.save(GLOSS, self.rows())
        self.accept()
