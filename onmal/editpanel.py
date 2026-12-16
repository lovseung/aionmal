"""표 아래 고정 편집 영역: 고른 줄의 시작·끝·원문·번역을 한곳에서 고친다(Subtitle Edit 방식).
글자는 확정할 때(Ctrl+Enter·Alt+↑/↓·다른 곳 클릭)만 자료에 반영한다: 글자마다 반영하면 되돌리기가 글자 단위로 쌓이고
2000줄에서 입력마다 표 갱신이 생긴다. 글자 수·읽기 속도는 상자 안에서만 계산해 실시간으로 보여 준다."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout

from . import edit

# 편집 칸 안에서도 창 단축키로 보내는 키(나머지는 글자 편집이 먼저)
PASS_KEYS = {QKeySequence(k).toString() for k in ("Ctrl+Space", "Ctrl+L", "Alt+Up", "Alt+Down", "F5", "F8", "Shift+F8",
                                                    "F9", "F10", "F11", "F12", "Ctrl+Alt+V")}


def passes(e) -> bool:
    return QKeySequence(e.keyCombination()).toString() in PASS_KEYS


def text_info(txt: str, dur: float) -> tuple[str, bool]:
    """('1줄 12자 · 2줄 8자 · 초당 6.3자', 기준 넘음)"""
    lines = [x for x in txt.split("\n") if x.strip()]
    if not lines:
        return "", False
    cjk = bool(edit.CJK.search(txt))
    w = [edit.width(x) if cjk else len(x) for x in lines]
    lim = edit.RULES["cpl_cjk"] if cjk else edit.RULES["cpl_latin"]
    cps = sum(w) / dur if dur > 0 else 0
    over = len(lines) > edit.RULES["lines"] or max(w) > lim or (cjk and cps > edit.RULES["cps"])
    parts = [f"{i + 1}줄 {x:g}자" + (" ▲" if x > lim else "") for i, x in enumerate(w)]
    return " · ".join(parts) + f" · 초당 {cps:.1f}자" + (" ⚠ 기준 넘음" if over else ""), over


class PanelText(QPlainTextEdit):
    """Enter = 줄바꿈, Ctrl+Enter = 확정, Esc = 고치기 전으로. 다른 곳을 누르면 확정."""
    commit = Signal()
    revert = Signal()

    def event(self, e):
        if e.type() == QEvent.ShortcutOverride:
            k, mods = e.key(), e.modifiers()
            if k == Qt.Key_Escape or (k in (Qt.Key_Return, Qt.Key_Enter) and mods & Qt.ControlModifier):
                e.accept()                              # 창의 Esc(작업 취소)·Ctrl+Enter(인식+번역)가 뜨지 않게
                return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ControlModifier:
            self.commit.emit()
            return
        if e.key() == Qt.Key_Escape:
            self.revert.emit()
            return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if e.reason() != Qt.PopupFocusReason:          # 오른쪽 클릭 메뉴·입력기 후보 창은 확정하지 않음
            self.commit.emit()


class TimeEdit(QLineEdit):
    """시각 칸: Enter 확정, 휠 = ±100ms(Shift = ±10ms)."""
    nudge = Signal(int)

    def wheelEvent(self, e):
        step = 10 if e.modifiers() & Qt.ShiftModifier else 100
        self.nudge.emit(step if e.angleDelta().y() > 0 else -step)


class EditPanel(QFrame):
    committed = Signal()            # 확정 요청(주 창이 자료와 비교해 바뀐 것만 반영)
    nudged = Signal(str, int)       # ("start"|"end", ms)
    splitRequested = Signal()
    mergeRequested = Signal()

    def __init__(self, ts, settings):
        super().__init__()
        self.setObjectName("card")
        self.ts, self.settings = ts, settings
        self.row = -1
        self.loaded: dict = {}
        self.loading = False
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 6, 10, 6)
        v.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.lbl_row = QLabel("줄 없음")
        self.lbl_row.setObjectName("cardTitle")
        self.lbl_row.setMinimumWidth(56)
        top.addWidget(self.lbl_row)
        self.ed_st, self.ed_en = TimeEdit(), TimeEdit()
        for name, ed, key in (("시작", self.ed_st, "start"), ("끝", self.ed_en, "end")):
            top.addWidget(QLabel(name))
            ed.setFixedWidth(96)
            ed.setToolTip(f"<b>{name} 시각</b><br>고치고 Enter. 마우스 휠 = ±100ms(Shift+휠 = ±10ms).<br>"
                          f"{'F11' if key == 'start' else 'F12'} = 지금 재생 위치를 {name}으로")
            ed.returnPressed.connect(self.committed)
            ed.nudge.connect(lambda ms, k=key: self.nudged.emit(k, ms))
            top.addWidget(ed)
            for ms in (-100, 100):
                b = QPushButton(f"{ms:+d}")
                b.setFixedWidth(b.fontMetrics().horizontalAdvance("+100") + 22)
                b.setStyleSheet("padding: 7px 4px;")
                b.setToolTip(f"{name}을 {abs(ms)}ms {'앞으로' if ms < 0 else '뒤로'} (휠로도 됩니다)")
                b.clicked.connect(lambda _=False, k=key, m=ms: self.nudged.emit(k, m))
                top.addWidget(b)
            top.addSpacing(6)
        self.lbl_dur = QLabel("")
        self.lbl_dur.setObjectName("hint")
        top.addWidget(self.lbl_dur)
        top.addStretch()
        self.b_split = QPushButton("나누기")
        self.b_split.setToolTip("<b>커서 위치에서 둘로 나누기</b> (Ctrl+Alt+V)<br>글자 커서가 있는 곳에서 원문·번역을 나눕니다.<br>"
                                "재생 위치가 이 줄 안에 있으면 그 시각에서, 아니면 글자 비율로 시간을 나눕니다.")
        self.b_split.clicked.connect(self.splitRequested)
        self.b_merge = QPushButton("합치기")
        self.b_merge.setToolTip("이 줄과 다음 줄을 하나로 합칩니다. 화자가 다르면 ‘- ’ 대화 줄로 합칩니다.")
        self.b_merge.clicked.connect(self.mergeRequested)
        self.b_fold = QPushButton("접기")
        self.b_fold.setCheckable(True)
        self.b_fold.setToolTip("글자 상자를 접어 표를 넓게 봅니다(시각 칸은 남음). 다시 누르면 펼칩니다.")
        self.b_fold.toggled.connect(self.fold)
        for b in (self.b_split, self.b_merge, self.b_fold):
            top.addWidget(b)
        v.addLayout(top)
        g = QGridLayout()
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(2)
        self.ed_txt, self.ed_tr = PanelText(), PanelText()
        self.inf_txt, self.inf_tr = QLabel(""), QLabel("")
        for col, (name, ed, inf) in enumerate((("원문", self.ed_txt, self.inf_txt), ("번역", self.ed_tr, self.inf_tr))):
            ed.setPlaceholderText(name)
            ed.setMinimumHeight(58)                        # 위 경계선을 끌어 키울 수 있게(접으면 fold 가 높이를 묶음)
            ed.setTabChangesFocus(True)
            ed.setStyleSheet("font-family: 'Malgun Gothic'; font-size: 13px;")
            ed.setToolTip(f"<b>{name}</b> — Enter 줄바꿈 · Ctrl+Enter 확정 · Esc 고치기 전으로<br>"
                          "Alt+↓ / Alt+↑ 확정하고 다음/앞 줄 · Ctrl+Space 재생/멈춤 · Ctrl+L 이 줄 반복")
            ed.commit.connect(self.committed)
            ed.revert.connect(self.revert)
            ed.textChanged.connect(self.update_info)
            ed.cursorPositionChanged.connect(lambda e=ed: None if self.loading else setattr(self, "last_box", e))
            inf.setObjectName("hint")
            g.addWidget(ed, 0, col)
            g.addWidget(inf, 1, col)
        self.box = QFrame()
        self.box.setLayout(g)
        g.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.box)
        self.b_fold.setChecked(settings.value("editpanel/folded", "false") == "true")
        self.load(-1, None)

    def fold(self, on: bool):
        self.box.setVisible(not on)
        if self.layout():
            self.layout().activate()
        self.setMaximumHeight(self.minimumSizeHint().height() if on else 16777215)   # 접으면 경계선 안에서도 빈자리를 남기지 않음
        self.b_fold.setText("펼치기" if on else "접기")
        self.settings.setValue("editpanel/folded", "true" if on else "false")

    def has_focus(self) -> bool:
        return any(w.hasFocus() for w in (self.ed_txt, self.ed_tr, self.ed_st, self.ed_en))

    def values(self) -> dict:
        return {"start": self.ed_st.text().strip(), "end": self.ed_en.text().strip(),
                "text": self.ed_txt.toPlainText(), "tr": self.ed_tr.toPlainText()}

    def dirty(self) -> bool:
        return self.row >= 0 and self.values() != self.loaded

    def load(self, r: int, s: dict | None):
        """줄을 보여 준다. 입력 중이던 글자가 있으면 주 창이 먼저 확정한 뒤 부른다."""
        self.loading = True
        self.row = r if s is not None else -1
        on = s is not None
        for w in (self.ed_st, self.ed_en, self.ed_txt, self.ed_tr, self.b_split, self.b_merge):
            w.setEnabled(on)
        cur = {"start": self.ts(s["start"]), "end": self.ts(s["end"]), "text": s.get("text") or "", "tr": s.get("tr") or ""} if on \
            else {"start": "", "end": "", "text": "", "tr": ""}
        for w, k in ((self.ed_st, "start"), (self.ed_en, "end")):
            if w.text() != cur[k]:
                w.setText(cur[k])
        for w, k in ((self.ed_txt, "text"), (self.ed_tr, "tr")):
            if w.toPlainText() != cur[k]:
                c = w.textCursor().position()
                w.setPlainText(cur[k])
                tc = w.textCursor()
                tc.setPosition(min(c, len(cur[k])))
                w.setTextCursor(tc)
        self.loaded = cur
        self.last_box = None
        self.lbl_row.setText(f"{r + 1}번" if on else "줄 없음")
        self.dur = (s["end"] - s["start"]) if on else 0.0
        self.lbl_dur.setText(f"{self.dur:.3f}초" if on else "")
        self.loading = False
        self.update_info()

    def update_info(self):
        for ed, inf in ((self.ed_txt, self.inf_txt), (self.ed_tr, self.inf_tr)):
            t, over = text_info(ed.toPlainText(), getattr(self, "dur", 0.0))
            inf.setText(t)
            inf.setStyleSheet("color: #E0584E; font-weight: 700;" if over else "")

    def revert(self):
        for w, k in ((self.ed_txt, "text"), (self.ed_tr, "tr")):
            w.setPlainText(self.loaded.get(k, ""))
        self.ed_st.setText(self.loaded.get("start", ""))
        self.ed_en.setText(self.loaded.get("end", ""))

    def cursor(self) -> tuple[int | None, int | None]:
        """(원문 커서, 번역 커서). 마지막으로 커서를 옮긴 상자만 위치를 주고 다른 쪽은 None(가운데 띄어쓰기에서 나눔).
        ‘나누기’ 단추를 누르면 상자에서 포커스가 빠지므로 hasFocus 대신 마지막 상자를 기억해 쓴다."""
        b = self.ed_tr if self.ed_tr.hasFocus() else self.ed_txt if self.ed_txt.hasFocus() else getattr(self, "last_box", None)
        if b is self.ed_tr:
            return None, b.textCursor().position()
        if b is self.ed_txt:
            return b.textCursor().position(), None
        return None, None
