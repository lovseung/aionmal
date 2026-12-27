"""HoDol Onmal AI 메인 화면(PySide6). 모델은 onmal.worker 자식 프로세스에서 돌린다(QProcess).
흐름: 파일 추가 → 인식 → 원문 확인·수정 → 번역 → 번역 확인·수정 → 저장. 글자는 사용자가 고친 것 외에는 바꾸지 않는다."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import weakref
from pathlib import Path

from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, QProcess, QRect, QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QGuiApplication, QIcon, QKeySequence, QPen, QPixmap, QUndoGroup, QUndoStack
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStyledItemDelegate,
                               QStyle, QTableWidget, QTableWidgetItem, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from . import corrections, edit, hw, lora, media, models, paths, prompt_ui, subtitle, update
from .editpanel import EditPanel, passes
from . import model_info
from .help import HelpDialog
from .player import Player
from .skin import Canvas, SkinDialog
from .skin import load_cfg as skin_cfg
from .wave import WavePanel
from .version import APP_NAME, AUTHOR, OLD_VERSION, RELEASE_DATE, VERSION

MEDIA_EXT = {".mp4", ".mkv", ".mov", ".avi", ".wmv", ".webm", ".ts", ".m2ts", ".flv", ".mp3", ".wav", ".m4a", ".aac",
             ".flac", ".ogg", ".opus", ".wma", ".mka"}
SUB_EXT = {".srt", ".vtt"}                                # 영상 없이 자막만 불러와 번역할 수 있는 형식(저장은 SRT·VTT·TXT)


_DIR = re.compile(r'(?<![A-Za-z])(?:[A-Za-z]:|\\\\[^\\/:*?"<>|\r\n]+)\\(?:[^\\/:*?"<>|\r\n]+\\)+')


def no_path(s: str) -> str:
    """화면에 보이는 기록에서 폴더 경로를 빼고 파일(폴더) 이름만 남긴다(경로에 사용자 이름이 들어 있을 수 있음)."""
    return _DIR.sub("", s)


def is_sub(path: str | None) -> bool:
    return bool(path) and Path(path).suffix.lower() in SUB_EXT
LANGS = [("ko", "한국어"), ("ja", "일본어"), ("zh", "중국어"), ("en", "영어"), ("es", "스페인어"), ("fr", "프랑스어"),
         ("de", "독일어"), ("ru", "러시아어"), ("pt", "포르투갈어"), ("it", "이탈리아어"), ("vi", "베트남어"), ("th", "태국어"),
         ("id", "인도네시아어"), ("ar", "아랍어"), ("hi", "힌디어"), ("tr", "터키어")]
LANG_NAME = dict(LANGS)
STAGE_NAME = {"paused": "일시정지됨", "extract": "음성 추출", "asr": "음성 인식", "align": "시각 정렬", "diar": "화자 분리", "mt_load": "번역 모델 불러오는 중", "mt": "번역", "nat_load": "자연화 모델 불러오는 중", "nat": "2차 자연화", "sync": "싱크 정렬", "split": "긴 번역 나누기"}
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

DARK = {"bg": "#14161C", "panel": "#1B1E27", "line": "#2A2E3A", "btn": "#2A2E3A", "btnh": "#343947", "btnl": "#353A49",
        "text": "#E6E8EE", "sub": "#8D93A5", "head": "#A9AFC0", "input": "#101218", "sel": "#3A2F2A", "accent": "#FF7A45",
        "accenth": "#FF8F63", "white": "#FFFFFF", "warn": "#4A3D1F", "edit": "#1F3A2E", "scroll": "#3A3F50", "hdr": "#1F222B"}
LIGHT = {"bg": "#F4F5F8", "panel": "#FFFFFF", "line": "#D9DCE3", "btn": "#ECEEF2", "btnh": "#E1E4EA", "btnl": "#CDD1DA",
         "text": "#1E2028", "sub": "#5F6575", "head": "#4A5060", "input": "#FFFFFF", "sel": "#D6E6FF", "accent": "#E8622B",
         "accenth": "#F07440", "white": "#111318", "warn": "#FFF1C7", "edit": "#DDF3E6", "scroll": "#C4C8D2", "hdr": "#ECEEF2"}

STYLE = """
* {{ font-family: 'Malgun Gothic', 'Segoe UI'; font-size: 13px; color: {text}; }}
QMainWindow {{ background: {winbg}; }}
QDialog {{ background: {bg}; }}
#header {{ background: {panel}; border-bottom: 1px solid {line}; }}
#title {{ font-size: 20px; font-weight: 700; color: {white}; }}
#titleAccent {{ font-size: 20px; font-weight: 700; color: {accent}; }}
#badge {{ background: {accent}; color: #14161C; border-radius: 9px; padding: 1px 9px; font-weight: 700; }}
#chip {{ background: {input}; border: 1px solid {line}; border-radius: 10px; padding: 2px 10px; color: {head}; }}
#chipOn {{ background: {sel}; border: 1px solid {accent}; border-radius: 10px; padding: 2px 10px; color: {white}; }}
QFrame#card {{ background: {panel}; border: 1px solid {line}; border-radius: 12px; }}
QLabel#cardTitle {{ font-size: 14px; font-weight: 700; color: {white}; }}
QLabel#hint, QLabel#sub {{ color: {sub}; }}
QPushButton {{ background: {btn}; border: 1px solid {btnl}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: {btnh}; }}
QPushButton:disabled {{ color: #6B7080; }}
QPushButton#primary {{ background: {accent}; border: none; color: #14161C; font-weight: 700; }}
QPushButton#primary:hover {{ background: {accenth}; }}
QPushButton#primary:disabled {{ background: #6B4A3C; color: #2A2E3A; }}
QPushButton#danger {{ background: transparent; border: 1px solid #7A3A3A; color: #E06A60; }}
QPushButton#danger:disabled {{ border-color: {btnl}; color: #6B7080; }}
QTableWidget, QListWidget {{ background: {input}; border: 1px solid {line}; border-radius: 8px; gridline-color: {line};
               selection-background-color: {sel}; selection-color: {white}; outline: none; }}
QTableWidget::item {{ padding: 4px 6px; }}
QHeaderView {{ background: {hdr}; border: none; }}
QTableCornerButton::section {{ background: {hdr}; border: none; }}
QHeaderView::section {{ background: {hdr}; border: none; border-bottom: 1px solid {line}; padding: 6px; color: {head}; }}
QPlainTextEdit {{ background: {input}; border: 1px solid {line}; border-radius: 8px; font-family: Consolas, 'Malgun Gothic'; }}
QProgressBar {{ background: {input}; border: 1px solid {line}; border-radius: 7px; height: 16px; text-align: center; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 6px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {btnl}; background: {input}; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; }}
QComboBox {{ background: {input}; border: 1px solid {btnl}; border-radius: 6px; padding: 4px 8px; min-height: 22px; }}
QComboBox:hover {{ border-color: {accent}; }}
QComboBox QAbstractItemView {{ background: {panel}; selection-background-color: {sel}; border: 1px solid {btnl}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {scroll}; border-radius: 4px; min-height: 24px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {scroll}; border-radius: 4px; min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; width: 0; height: 0; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:hover {{ background: {accent}; }}
QToolTip {{ background: {btn}; color: {text}; border: 1px solid {btnl}; padding: 4px; }}
QMenu {{ background: {panel}; border: 1px solid {btnl}; }}
QMenu::item:selected {{ background: {sel}; }}
QStatusBar {{ background: {panel}; border-top: 1px solid {line}; }}
QTabWidget::pane {{ border: 1px solid {line}; border-radius: 6px; background: {panel}; }}
QTabBar::tab {{ background: {btn}; padding: 6px 14px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }}
QTabBar::tab:selected {{ background: {accent}; color: #14161C; font-weight: 700; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 7px; border: 1px solid {btnl}; background: {input}; }}
QRadioButton::indicator:checked {{ background: {accent}; border-color: {accent}; }}
QTextBrowser {{ background: {input}; border: 1px solid {line}; border-radius: 8px; }}
QPushButton#pause {{ border: 1px solid #8A7A2A; color: #F5C400; }}
QToolButton {{ background: {btn}; border: 1px solid {btnl}; border-radius: 6px; padding: 4px 8px; }}
QToolButton:hover {{ background: {btnh}; }}
QToolButton:disabled {{ color: #6B7080; }}
QToolButton::menu-indicator {{ image: none; }}
QLineEdit {{ background: {input}; border: 1px solid {btnl}; border-radius: 6px; padding: 4px 6px; }}
QPushButton#pause:disabled {{ border-color: {btnl}; color: #6B7080; }}
"""


def card(title: str, hint: str = ""):
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 12, 14, 14)
    lay.setSpacing(8)
    head = QHBoxLayout()
    t = QLabel(title)
    t.setObjectName("cardTitle")
    head.addWidget(t)
    if hint:
        h = QLabel(hint)
        h.setObjectName("hint")
        head.addWidget(h)
    head.addStretch()
    lay.addLayout(head)
    return f, lay


def ts(t: float) -> str:
    m, s = divmod(max(t, 0), 60)
    h, m = divmod(int(m), 60)
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def parse_ts(s: str) -> float:
    """'1:02:03.5' · '02:03,500' · '75.2' → 초. 형식이 틀리면 ValueError."""
    parts = [float(x) for x in s.strip().replace(",", ".").split(":")]
    if not parts or len(parts) > 3 or any(p < 0 for p in parts):
        raise ValueError(s)
    v = 0.0
    for p in parts:
        v = v * 60 + p
    return v


C_NUM, C_ST, C_EN, C_SPK, C_TXT, C_TR, C_FLAG = range(7)       # 가운데 표 칸 번호
PROJ = paths.CACHE / "projects"                                  # 자동 저장(원본 옆에 쓰지 않음)


class LineEditor(QPlainTextEdit):
    """표 글자 칸 편집기: Enter = 줄바꿈, Ctrl+Enter·Tab·다른 곳 클릭 = 확정, Esc = 취소.
    편집 중에는 창 단축키(Ctrl+Enter 인식+번역, Space, Ctrl+Z 자막 되돌리기 등)를 가로채 글자 편집으로 쓴다.
    예외(editpanel.PASS_KEYS): Ctrl+Space 재생, Ctrl+L 반복, Alt+↑/↓ 확정 후 이동, F5·F8~F12, Ctrl+Alt+V 는 창으로 보낸다."""
    commit = Signal(QWidget)

    def event(self, e):
        if e.type() == QEvent.ShortcutOverride:
            if passes(e):
                return super().event(e)
            e.accept()                                  # 나머지 단축키는 편집기가 먼저 받음(충돌 방지)
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ControlModifier:
            self.commit.emit(self)
            return
        super().keyPressEvent(e)


class MultiLineDelegate(QStyledItemDelegate):
    accent, sel = QColor("#FF7A45"), QColor("#3A2F2A")      # apply_theme 이 테마 색으로 바꿈
    play = QColor("#F5C400")                                # 재생 중인 줄: 파형 재생선과 같은 노란색(고른 줄의 주황과 구분)
    play_row = -1

    def paint(self, painter, option, index):
        selected = bool(option.state & QStyle.State_Selected)
        if not selected or index.data(Qt.BackgroundRole) is None:
            super().paint(painter, option, index)
        else:                                           # 선택돼도 ✎·⚠·문제 칸 색이 보이게: 칸 색을 그리고 선택 색을 반투명으로 덮음
            opt = type(option)(option)
            opt.state &= ~QStyle.State_Selected
            super().paint(painter, opt, index)
            c = QColor(self.sel)
            c.setAlpha(90)
            painter.fillRect(option.rect, c)
        if selected and index.column() == 0:
            painter.fillRect(QRect(option.rect.left(), option.rect.top(), 4, option.rect.height()), self.accent)
        if index.row() == self.play_row:                 # 재생 중인 줄: 옅은 노란 바탕 + 줄 전체 노란 테두리(2px)
            painter.save()
            if index.data(Qt.BackgroundRole) is None:     # ✎·⚠·문제 칸 색은 덮지 않음(테두리만)
                c = QColor(self.play)
                c.setAlpha(64)
                painter.fillRect(option.rect, c)
            r, last = option.rect, index.model().columnCount() - 1
            painter.setPen(QPen(self.play, 2))
            painter.drawLine(r.left(), r.top() + 1, r.right(), r.top() + 1)
            painter.drawLine(r.left(), r.bottom(), r.right(), r.bottom())
            if index.column() == 0:
                painter.drawLine(r.left() + 1, r.top(), r.left() + 1, r.bottom())
                painter.fillRect(QRect(r.left() + 4, r.top(), 4, r.height()), self.play)
            if index.column() == last:
                painter.drawLine(r.right(), r.top(), r.right(), r.bottom())
            painter.restore()
        if option.state & QStyle.State_HasFocus:
            painter.save()
            painter.setPen(QPen(self.accent, 1.5))
            painter.drawRect(option.rect.adjusted(1, 1, -1, -1))
            painter.restore()

    def createEditor(self, parent, option, index):
        if index.column() not in (C_TXT, C_TR):
            return super().createEditor(parent, option, index)
        ed = LineEditor(parent)
        ed.setTabChangesFocus(True)
        ed.setStyleSheet("font-family: 'Malgun Gothic'; font-size: 13px;")
        ed.commit.connect(lambda w: (self.commitData.emit(w), self.closeEditor.emit(w)))
        return ed

    def setEditorData(self, ed, index):
        if isinstance(ed, LineEditor):
            ed.setPlainText(index.data() or "")
            ed.moveCursor(ed.textCursor().MoveOperation.End)
        else:
            super().setEditorData(ed, index)

    def setModelData(self, ed, model, index):
        if isinstance(ed, LineEditor):
            model.setData(index, ed.toPlainText())
        else:
            super().setModelData(ed, model, index)

    def updateEditorGeometry(self, ed, option, index):
        r = option.rect
        if isinstance(ed, LineEditor):
            r.setHeight(max(r.height(), 64))            # 두세 줄이 보이게
        ed.setGeometry(r)


def fmt_dur(sec: float) -> str:
    sec = int(max(sec, 0))
    return f"{sec // 60}분 {sec % 60:02d}초" if sec >= 60 else f"{sec}초"


class FileList(QListWidget):
    dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        self.dropped.emit([u.toLocalFile() for u in e.mimeData().urls()])


THREADS = weakref.WeakSet()       # 모델 받기·검사·업데이트 스레드. 도는 중이면 프로그램을 다시 켜지 않는다


def bg_busy(ms: int = 0) -> bool:
    return any(not t.wait(ms) for t in list(THREADS) if t.isRunning())


class Downloader(QThread):
    """모델 내려받기(HF). 사용자 환경에 HF_HUB_OFFLINE=1 이 있어도 이 작업에서만 끈다."""
    done = Signal(str, str)        # key, 오류('' = 성공)

    def __init__(self, key: str):
        super().__init__()
        self.key = key
        THREADS.add(self)

    def run(self):
        try:
            models.download(self.key)
            self.done.emit(self.key, "")
        except Exception as e:  # noqa: BLE001
            self.done.emit(self.key, str(e))


class Task(QThread):
    """오래 걸리는 일(업데이트 확인·적용·무결성 검사)을 화면이 멈추지 않게 따로 돌린다."""
    logged = Signal(str)
    prog = Signal(int, int)
    done = Signal(object, str)      # 결과, 오류('' = 성공)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        THREADS.add(self)

    def run(self):
        try:
            self.done.emit(self.fn(self.logged.emit, lambda d, n: self.prog.emit(d, n)), "")
        except Exception as e:  # noqa: BLE001
            from .worker import korean_error
            self.done.emit(None, korean_error(e))


def gpu_free_mb() -> int | None:
    """남은 그래픽 메모리(MB). NVIDIA 그래픽 카드가 없으면 None."""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True,
                           timeout=3, creationflags=NOWIN, env={**os.environ, "ProgramFiles": os.environ.get("ProgramFiles", r"C:\Program Files")})
        return int(r.stdout.split("\n")[0])
    except Exception:  # noqa: BLE001
        return None


def run_selftest(key: str, log, cancelled=lambda: False) -> bool:
    """업데이트한 모델을 별도 작업 프로세스에서 실제로 불러와 시험 음성을 처리해 본다(화면 프로세스에 모델을 올리지 않음).
    멈추거나 너무 오래 걸리면 끝내고 False(부른 쪽이 이전 모델로 되돌린다)."""
    jf = paths.CACHE / f"selftest_{key}.json"
    jf.write_text(json.dumps({"mode": "selftest", "key": key}), encoding="utf-8")
    py = Path(sys.executable)
    exe = py.with_name("python.exe") if py.with_name("python.exe").exists() else py
    env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"}
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    size = sum(f.stat().st_size for f in update.model_files(paths.model_dir(models.CATALOG[key]["dir"])))
    end = time.time() + 900 + size / 10e6              # 느린 하드디스크에서 큰 모델을 읽는 시간까지(LlamaServer.start 와 같은 기준)
    p = subprocess.Popen([str(exe), "-m", "onmal.worker", str(jf)], cwd=str(paths.ROOT), stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, creationflags=NOWIN)
    while True:
        try:
            out = p.communicate(timeout=0.5)[0]
            break
        except subprocess.TimeoutExpired:
            if cancelled() or time.time() > end:
                log("실행 검사를 멈췄습니다." if cancelled() else
                    "실행 검사가 너무 오래 걸려 멈췄습니다. 그래픽 메모리를 쓰는 다른 프로그램을 닫고 다시 해 보세요.")
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=NOWIN)   # 번역 서버까지
                p.communicate()
                return False
    ok = False
    for line in out.decode("utf-8", "ignore").splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("t") in ("log", "error"):
            log(m.get("msg", ""))
        ok = ok or (m.get("t") == "result" and (m.get("selftest") or {}).get("ok"))
    return bool(ok)


class UpdateNotice(QDialog):
    """켤 때 새 버전이 있으면 뜨는 안내 창. 무엇을 골라도 지금 버전을 그대로 쓸 수 있다."""

    def __init__(self, win: "Main", app: dict):
        super().__init__(win)
        self.win, self.app, self.task, self.stop, self.detail = win, app, None, False, False
        self.setWindowTitle(f"업데이트 안내 — {APP_NAME}")
        self.resize(620, 520)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(10)
        t = QLabel("새 버전이 있습니다")
        t.setObjectName("title")
        v.addWidget(t)
        v.addWidget(QLabel(f"지금 버전 {VERSION}  →  최신 버전 <b>{update.show(app['version'])}</b>  ({app.get('date', '')})"))
        row = QHBoxLayout()
        head = QLabel("주요 변경 사항")
        head.setObjectName("cardTitle")
        row.addWidget(head)
        row.addStretch()
        self.b_detail = QPushButton("자세한 내역 보기")
        self.b_detail.setToolTip("업데이트하기 전에 세부 변경 사항까지 봅니다.")
        self.b_detail.clicked.connect(self.toggle)
        row.addWidget(self.b_detail)
        v.addLayout(row)
        self.notes = QTextBrowser()
        self.notes.setAccessibleName("변경 사항")
        v.addWidget(self.notes, 1)
        self.warn = QLabel("업데이트하면 프로그램이 다시 켜지면서 열어 둔 파일 목록이 비워집니다. 고친 자막은 저장되어 있어 파일을 다시 추가하면 이어집니다.")
        self.warn.setWordWrap(True)
        self.auto = bool(app.get("code_zip"))    # False: 새 설치 파일을 직접 받아야 하는 업데이트
        self.warn.setVisible(self.auto and bool(win.files))
        v.addWidget(self.warn)
        self.state = QLabel("설정·AI 모델·자막은 그대로 둡니다. 끝나면 프로그램이 다시 켜집니다." if self.auto else
                            "이번에는 새 설치 파일을 직접 받아야 합니다. [지금 업데이트]를 누르면 받는 페이지가 열립니다.")
        self.state.setObjectName("hint")
        self.state.setWordWrap(True)
        v.addWidget(self.state)
        self.bar = QProgressBar()
        self.bar.hide()
        v.addWidget(self.bar)
        row = QHBoxLayout()
        self.b_skip = QPushButton("이 버전 건너뛰기")
        self.b_skip.setToolTip("다음 새 버전이 나올 때까지 알리지 않습니다.")
        self.b_skip.clicked.connect(self.skip)
        self.b_week = QPushButton("1주일간 표시하지 않음")
        self.b_week.setToolTip("7일 동안 새 버전을 확인하지도 알리지도 않습니다.")
        self.b_week.clicked.connect(self.week)
        self.b_later = QPushButton("나중에")
        self.b_later.setToolTip("지금 버전을 그대로 쓰고, 다음에 켤 때 다시 알립니다.")
        self.b_later.clicked.connect(self.reject)
        self.b_now = QPushButton("지금 업데이트")
        self.b_now.setObjectName("primary")
        self.b_now.setToolTip("새 버전을 받아 확인한 뒤 프로그램을 다시 켭니다." if self.auto else "새 설치 파일을 받는 페이지를 엽니다.")
        self.b_now.clicked.connect(self.now)
        for b in (self.b_detail, self.b_skip, self.b_week, self.b_later, self.b_now):
            b.setAutoDefault(False)
        row.addWidget(self.b_skip)
        row.addWidget(self.b_week)
        row.addStretch()
        row.addWidget(self.b_later)
        row.addWidget(self.b_now)
        v.addLayout(row)
        tip = self.tip = QLabel("[나중에]를 누르면 다음에 켤 때 다시 알립니다. 건너뛰면 다음 새 버전이 나올 때, "
                     "1주일간 표시하지 않으면 7일 뒤에 다시 알립니다. 머리글의 ‘업데이트 확인’ 단추로는 언제든 업데이트할 수 있습니다.")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        v.addWidget(tip)
        c = DARK if win.theme == "dark" else LIGHT
        self.setStyleSheet(f"QPushButton:focus, QPushButton#primary:focus {{ border: 2px solid {c['white']}; }}")      # 키보드로 옮길 때 잘 보이게
        self.fill()
        self.notes.setFocus()                    # 글자를 치던 중에 떠도 Enter·Space 가 단추를 누르지 않게

    def fill(self):
        from html import escape
        out, hist = [], update.news(self.app)
        for h in hist:
            if len(hist) > 1:
                out.append(f"<p style='margin:8px 0 2px 0'><b>Ver {update.show(h['version'])}</b> ({escape(h.get('date', ''))})</p>")
            for c in h["changes"]:
                sub = c.startswith("  - ")
                if self.detail or not sub:
                    out.append(f"<p style='margin:2px 0 2px {30 if sub else 14}px; text-indent:-12px'>{'–' if sub else '·'}&nbsp;&nbsp;{escape(c[4:] if sub else c)}</p>")
        self.notes.setHtml("".join(out))

    def toggle(self):
        self.detail = not self.detail
        self.b_detail.setText("간단히 보기" if self.detail else "자세한 내역 보기")
        self.fill()

    def skip(self):
        self.win.settings.setValue("update/skip", self.app["version"])
        self.win.log(f"[업데이트] Ver {self.app['version']} 은 건너뜁니다. 다음 새 버전이 나오면 알려 드립니다.")
        self.reject()

    def week(self):
        self.win.settings.setValue("update/snooze_until", int(time.time()) + 7 * 86400)
        self.win.log("[업데이트] 7일 동안 새 버전을 알리지 않습니다.")
        self.reject()

    def now(self):
        if not self.auto:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(self.app.get("page", "https://github.com/lovseung/aionmal/releases/latest")))
            self.state.setText("이번 업데이트는 새 설치 파일이 필요합니다. 열린 페이지에서 받아 주세요.")
            return
        for b in (self.b_now, self.b_skip, self.b_week):
            b.setEnabled(False)
        self.stop = False
        self.tip.hide()
        self.state.setStyleSheet("")
        self.b_later.setText("취소")
        self.b_later.setToolTip("받기를 멈추고 지금 버전을 그대로 씁니다.")
        self.state.setText("내려받는 중입니다. 다 받으면 프로그램이 닫혔다가 새 버전으로 다시 켜집니다.")
        self.bar.setRange(0, 0)
        self.bar.show()
        self.task = Task(lambda log, prog: update.prepare_code_update(self.app, prog, log, lambda: self.stop))
        self.task.logged.connect(lambda m: self.win.log("[업데이트] " + m))
        self.task.prog.connect(lambda d, n: (self.bar.setRange(0, n), self.bar.setValue(d)))
        self.task.done.connect(self.ready)
        self.task.start()

    def ready(self, stage, err):
        self.task = None
        if stage and not self.stop:
            self.accept()
            self.win.restart_into(stage, self.app["version"])
            return
        self.bar.hide()
        self.b_later.setText("나중에")
        self.b_later.setToolTip("지금 버전을 그대로 쓰고, 다음에 켤 때 다시 알립니다.")
        self.b_later.setEnabled(True)
        for b in (self.b_now, self.b_skip, self.b_week):
            b.setEnabled(True)
        self.tip.show()
        self.state.setText("내려받기를 취소했습니다." if self.stop else "업데이트하지 못했습니다. " + err)
        if not self.stop:
            self.state.setStyleSheet(f"color: {(DARK if self.win.theme == 'dark' else LIGHT)['text']}; font-weight: 700;")
        self.win.log("[업데이트] " + self.state.text())

    def reject(self):
        if self.task:                            # 받는 중이면 창을 닫는 대신 받기를 멈춘다
            self.stop = True
            self.b_later.setEnabled(False)
            self.state.setText("취소하는 중입니다…")
            return
        super().reject()


class UpdateDialog(QDialog):
    """프로그램 업데이트와 AI 모델 업데이트를 나눠 보여 주고, 사용자가 대상·버전·용량·변경 사항을 본 뒤 고른 것만 설치한다."""

    def __init__(self, win: "Main"):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(f"업데이트 — {APP_NAME}")
        self.resize(1000, 560)
        v = QVBoxLayout(self)
        tip = QLabel("‘업데이트 확인’은 인터넷에 연결해 새 버전을 찾기만 합니다. 설치는 고른 항목만, 확인을 받은 뒤 합니다.\n"
                     "기존 모델과 프로그램은 지우지 않고 보관하며, 설치 뒤 검사에 실패하면 자동으로 이전 버전으로 되돌립니다.")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        v.addWidget(tip)
        self.url = os.environ.get("ONMAL_UPDATE_URL") or win.settings.value("update/url", update.DEFAULT_UPDATE_URL)   # 화면에는 보이지 않음
        self.t = QTableWidget(0, 7)
        self.t.setHorizontalHeaderLabels(["선택", "구분", "대상", "현재 버전", "새 버전", "용량", "변경 사항"])
        self.t.verticalHeader().setVisible(False)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        v.addWidget(self.t, 1)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        v.addWidget(self.bar)
        self.state = QLabel("")                    # 지금 하는 일과 지난 시간: 오래 걸리는 단계가 멈춘 것처럼 보이지 않게
        self.state.setObjectName("hint")
        self.state.setWordWrap(True)
        v.addWidget(self.state)
        self.now, self.since, self.stop = "", 0.0, False
        self.clock = QTimer(self)
        self.clock.setInterval(1000)
        self.clock.timeout.connect(self.tick)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumHeight(140)
        v.addWidget(self.logbox)
        row = QHBoxLayout()
        self.b_check = QPushButton("업데이트 확인")
        self.b_check.setObjectName("primary")
        self.b_check.setToolTip("프로그램 새 버전과 각 AI 모델의 새 버전이 있는지 인터넷으로 확인합니다(설치는 하지 않음).")
        self.b_check.clicked.connect(self.check)
        self.b_apply = QPushButton("선택 항목 업데이트")
        self.b_apply.setToolTip("표에서 고른 항목만 받아 설치합니다. 설치 전에 대상과 용량을 한 번 더 확인합니다.")
        self.b_apply.setEnabled(False)
        self.b_apply.clicked.connect(self.apply)
        self.b_stop = QPushButton("멈추기")
        self.b_stop.setToolTip("진행 중인 업데이트를 멈춥니다. 끝나지 않은 모델은 이전 버전을 그대로 씁니다.")
        self.b_stop.setEnabled(False)
        self.b_stop.clicked.connect(self.ask_stop)
        b_close = QPushButton("닫기")
        b_close.setToolTip("업데이트 창을 닫습니다. 진행 중인 업데이트가 있으면 끝날 때까지 닫히지 않습니다.")
        b_close.clicked.connect(self.close)
        row.addWidget(self.b_check)
        row.addWidget(self.b_apply)
        row.addWidget(self.b_stop)
        row.addStretch()
        row.addWidget(b_close)
        v.addLayout(row)
        self.items: list[dict] = []
        self.task: Task | None = None

    def log(self, msg: str):
        self.logbox.appendPlainText(time.strftime("%H:%M:%S ") + no_path(msg))
        self.win.log("[업데이트] " + msg)
        self.now, self.since = no_path(msg).split("\n")[0], time.time()
        self.tick()

    def tick(self):
        s = int(time.time() - self.since)
        self.state.setText(f"{self.now}  ({s // 60}분 {s % 60:02d}초째)" if self.clock.isActive() else "")

    def ask_stop(self):
        self.stop = True
        self.b_stop.setEnabled(False)
        self.log("멈추는 중… 받고 있던 파일은 다 받은 뒤에 멈춥니다.")

    def busy(self, on: bool):
        self.now, self.since = "준비하는 중…", time.time()
        self.clock.start() if on else self.clock.stop()
        self.tick()
        self.b_stop.setEnabled(False)
        self.b_check.setEnabled(not on)
        self.b_apply.setEnabled(not on and bool(self.items))
        if on:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 100)

    def start(self, fn, after):
        self.busy(True)
        self.task = Task(fn)
        self.task.logged.connect(self.log)
        self.task.prog.connect(lambda d, n: (self.bar.setRange(0, n), self.bar.setValue(d)))
        self.task.done.connect(after)
        self.task.start()

    def closeEvent(self, e):
        if self.task and self.task.isRunning():
            QMessageBox.information(self, "업데이트", "업데이트가 진행 중입니다. 끝난 뒤에 닫아 주세요.")
            e.ignore()
            return
        super().closeEvent(e)

    def reject(self):                      # Esc 도 닫기 단추와 같게
        if self.task and self.task.isRunning():
            QMessageBox.information(self, "업데이트", "업데이트가 진행 중입니다. 끝난 뒤에 닫아 주세요.")
            return
        super().reject()

    # ----- 확인 -----
    def check(self):
        url = self.url

        def work(log, prog):
            found, keys = [], [k for k in models.CATALOG if models.installed(k)]
            try:
                app = update.check_app(update.fetch_update_info(url))
                log(f"프로그램: {'새 버전 ' + update.show(app['version']) if app else '최신 버전입니다'} (현재 {VERSION})")
                if app:
                    found.append({"kind": "app", "app": app})
            except Exception as e:  # noqa: BLE001
                code = getattr(e, "code", None)
                why = {404: "서버 응답 404: 파일을 찾을 수 없음", 403: "서버 응답 403: 접근 거부", 401: "서버 응답 401: 로그인 필요"}.get(
                    code, f"서버 응답 {code}" if code else "연결 실패")
                log(f"프로그램 업데이트 정보를 받지 못했습니다({why}). 인터넷 연결을 확인하고 잠시 뒤 다시 눌러 주세요.")
            for i, k in enumerate(keys):
                try:
                    u = update.check_model(k)
                    log(f"{models.CATALOG[k]['name']}: {'새 버전 ' + u['new'] if u else '최신 버전입니다'}")
                    if u:
                        found.append({"kind": "model", "upd": u})
                except Exception as e:  # noqa: BLE001
                    log(f"{models.CATALOG[k]['name']}: 확인하지 못했습니다({e})")
                prog(i + 1, len(keys))
            return found
        self.start(work, self.on_checked)

    def on_checked(self, found, err):
        self.items = found or []
        self.t.setRowCount(0)
        for it in self.items:
            r = self.t.rowCount()
            self.t.insertRow(r)
            cb = QCheckBox()
            cb.setChecked(True)
            cb.setToolTip("켜 둔 항목만 설치합니다.")
            box = QWidget()
            hl = QHBoxLayout(box)
            hl.setContentsMargins(10, 0, 0, 0)
            hl.addWidget(cb)
            self.t.setCellWidget(r, 0, box)
            it["cb"] = cb
            if it["kind"] == "app":
                a = it["app"]
                vals = ["프로그램", APP_NAME, VERSION, update.show(a["version"]),
                        f"{a.get('code_zip', {}).get('size', 0) / 2**20:.1f}MB" if a.get("code_zip") else "새 설치 파일 필요",
                        " / ".join(a.get("notes", []))]
            else:
                u = it["upd"]
                vals = ["AI 모델", u["name"], u["current"], u["new"], f"{u['size'] / 2**20:.1f}MB",
                        " / ".join(u["notes"]) or "(변경 기록 없음)"]
            for c, val in enumerate(vals, 1):
                cell = QTableWidgetItem(val)
                cell.setToolTip(val)
                self.t.setItem(r, c, cell)
        self.busy(False)
        self.bar.setValue(100)
        self.log(err or (f"확인 끝: 업데이트 {len(self.items)}개" if self.items else "확인 끝: 모두 최신 버전입니다."))

    # ----- 설치 -----
    def apply(self):
        chosen = [it for it in self.items if it["cb"].isChecked()]
        if not chosen:
            return
        if self.win.proc:
            QMessageBox.information(self, "업데이트", "인식·번역 작업이 진행 중입니다. 작업이 끝난 뒤에 업데이트하세요.")
            return
        lines = []
        for it in chosen:
            if it["kind"] == "app":
                lines.append(f"· 프로그램 {VERSION} → {update.show(it['app']['version'])}")
            else:
                u = it["upd"]
                lines.append(f"· {u['name']} {u['current']} → {u['new']} ({u['size'] / 2**20:.1f}MB)")
        # 실행 검사는 모델을 그래픽 메모리에 올린다. 모자라면 몇십 배 느려지므로(2026-12-27 실제 사례: 293초) 미리 알린다
        need = max([sum(f.stat().st_size for f in update.model_files(paths.model_dir(models.CATALOG[u["key"]]["dir"]))) / 2**20 + 1500
                    for u in (it["upd"] for it in chosen if it["kind"] == "model")
                    if not update.docs_only(u) and not models.CATALOG[u["key"]].get("fit")], default=0)
        free = gpu_free_mb() if need else None
        warn = (f"\n\n⚠ 그래픽 메모리가 {free / 1024:.1f}GB 남아 있습니다(권장 {need / 1024:.1f}GB). 새 모델 실행 검사가 몇 분 넘게 걸릴 수 있으니 "
                "영상 편집 프로그램처럼 그래픽 메모리를 많이 쓰는 프로그램을 먼저 닫는 것이 좋습니다." if free is not None and free < need else "")
        if QMessageBox.question(self, "업데이트 설치", "다음 항목을 설치할까요?\n\n" + "\n".join(lines) + warn
                                + "\n\n기존 버전은 지우지 않고 보관합니다. 설치 뒤 검사에 실패하면 이전 버전으로 되돌립니다."
                                + ("\n\n프로그램이 다시 켜지면서 열어 둔 파일 목록이 비워집니다. 고친 자막은 저장되어 있어 파일을 다시 추가하면 이어집니다."
                                   if self.win.files and any(it["kind"] == "app" for it in chosen) else "")) != QMessageBox.Yes:
            return

        def work(log, prog):
            res = []
            for it in chosen:
                if self.stop:
                    res.append((it["upd"]["name"] if it["kind"] == "model" else "프로그램", False))
                    continue
                if it["kind"] == "model":
                    u = it["upd"]
                    try:
                        backup = update.apply_model_update(u["key"], u, progress=prog, log=log, cancelled=lambda: self.stop)
                    except update.Cancelled:
                        log(f"{u['name']}: 멈췄습니다. 기존 모델을 그대로 둡니다.")
                        res.append((u["name"], False))
                        continue
                    except Exception as e:  # noqa: BLE001
                        from .worker import korean_error
                        log(f"{u['name']} 설치 실패, 기존 모델을 그대로 둡니다: {korean_error(e)}")
                        res.append((u["name"], False))
                        continue
                    if u.get("same_model"):
                        log(f"{u['name']}: 설명 문서만 바뀌고 모델은 그대로라 실행 검사는 하지 않았습니다.")
                        res.append((u["name"], True))
                        continue
                    log(f"{u['name']}: 실제로 불러와 시험 음성을 처리해 봅니다. 그래픽 메모리가 부족하면 몇 분 넘게 걸릴 수 있습니다…")
                    if run_selftest(u["key"], log, lambda: self.stop):
                        res.append((u["name"], True))
                    else:
                        update.rollback_model(u["key"], backup, log=log)
                        res.append((u["name"], False))
                else:
                    self.stage = (update.prepare_code_update(it["app"], progress=prog, log=log), it["app"]["version"])
                    res.append(("프로그램 새 버전 받기", True))
            return res
        self.stage, self.stop = None, False
        self.start(work, self.on_applied)
        self.b_stop.setEnabled(True)

    def on_applied(self, res, err):
        self.busy(False)
        if err:
            self.log("업데이트 실패: " + err)
            QMessageBox.warning(self, "업데이트 실패", err)
            return
        msg = "\n".join(f"· {n}: {'완료' if ok else '실패(이전 버전 유지)'}" for n, ok in res)
        self.items = []
        self.t.setRowCount(0)
        self.b_apply.setEnabled(False)
        self.win.refresh_choices()
        QMessageBox.information(self, "업데이트 결과", msg + ("\n\n[확인]을 누르면 프로그램이 닫혔다가 새 버전으로 다시 켜집니다." if self.stage else ""))
        if self.stage:
            self.accept()
            self.win.restart_into(*self.stage)


class ModelDialog(QDialog):
    """모델 관리: '사용'(선택 목록에 보임)과 '설치됨'·'실행 중'(GPU 에 올라감)을 따로 보여 준다."""

    def __init__(self, win: "Main"):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(f"모델 관리 — {APP_NAME}")
        self.resize(940, 420)
        v = QVBoxLayout(self)
        tip = QLabel("‘사용’을 끄면 메인 화면 선택 목록에서 빠집니다. ‘실행 중’은 지금 작업 프로세스가 그 모델을 메모리에 올려 둔 상태입니다.\n"
                     "모델은 처음 받은 뒤에는 인터넷 없이 동작합니다.")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        v.addWidget(tip)
        self.t = QTableWidget(0, 7)
        self.t.setHorizontalHeaderLabels(["사용", "모델", "역할", "크기", "라이선스", "상태", ""])
        self.t.verticalHeader().setVisible(False)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        v.addWidget(self.t)
        row = QHBoxLayout()
        self.b_all = QPushButton("기본 모델 모두 받기")
        self.b_all.setObjectName("primary")
        self.b_all.setToolTip("인식(Qwen3-ASR)·시각 정렬·번역(Hy-MT3-7B) 모델 중 없는 것을 차례로 받습니다(약 11GB).")
        self.b_all.clicked.connect(self.download_defaults)
        row.addWidget(self.b_all)
        self.b_verify = QPushButton("무결성 검사")
        self.b_verify.setToolTip("설치된 모델 파일이 손상되지 않았는지 원본 해시(SHA-256)와 하나하나 비교합니다(1~3분).")
        self.b_verify.clicked.connect(self.verify_all)
        row.addWidget(self.b_verify)
        row.addStretch()
        b = QPushButton("닫기")
        b.setToolTip("모델 관리 창을 닫습니다. 바꾼 ‘사용’ 설정은 바로 저장됩니다.")
        b.clicked.connect(self.accept)
        row.addWidget(b)
        v.addLayout(row)
        self.pending: list[str] = []
        self.dl: list[Downloader] = []
        self.fill()

    def fill(self):
        self.t.setRowCount(0)
        for key, m in models.CATALOG.items():
            r = self.t.rowCount()
            self.t.insertRow(r)
            cb = QCheckBox()
            cb.setChecked(self.win.enabled(key))
            cb.setToolTip("켜면 메인 화면의 선택 목록에 나타납니다.")
            cb.toggled.connect(lambda on, k=key: self.win.set_enabled(k, on))
            w = QWidget()
            hl = QHBoxLayout(w)
            hl.setContentsMargins(10, 0, 0, 0)
            hl.addWidget(cb)
            self.t.setCellWidget(r, 0, w)
            for c, val in enumerate([m["name"], m["role"], m["size"], m["license"]], 1):
                it = QTableWidgetItem(val)
                it.setToolTip(model_info.card(key, m))
                self.t.setItem(r, c, it)
            inst = models.installed(key)
            running = self.win.running_models()
            st = "실행 중(메모리에 올라감)" if key in running else ("설치됨" if inst else "없음")
            self.t.setItem(r, 5, QTableWidgetItem(st))
            if not inst:
                btn = QPushButton("내려받기")
                btn.setToolTip(f"{m['repo']} 에서 받습니다({m['size']}).")
                btn.clicked.connect(lambda _=False, k=key, bt=btn: self.download(k, bt))
                self.t.setCellWidget(r, 6, btn)
        self.t.resizeColumnsToContents()
        self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)

    def verify_all(self):
        keys = [k for k in models.CATALOG if models.installed(k)]
        self.b_verify.setEnabled(False)
        self.b_verify.setText("검사 중…")

        def work(log, prog):
            return {k: update.verify(k, full=True) for k in keys}
        self.vt = Task(work)
        self.vt.done.connect(self.on_verified)
        self.vt.start()

    def on_verified(self, res, err):
        self.b_verify.setEnabled(True)
        self.b_verify.setText("무결성 검사")
        if err:
            QMessageBox.warning(self, "무결성 검사", err)
            return
        lines = [f"· {models.CATALOG[k]['name']}: {'정상' if not bad else '문제 ' + str(len(bad)) + '개 — ' + '; '.join(bad[:3])}"
                 for k, bad in res.items()]
        self.win.log("무결성 검사: " + " / ".join(lines))
        (QMessageBox.information if not any(res.values()) else QMessageBox.warning)(
            self, "무결성 검사 결과", "\n".join(lines) + ("" if not any(res.values()) else
                                                    "\n\n문제가 있는 모델은 ‘업데이트’ 창에서 다시 받거나 프로그램을 다시 설치하세요."))

    def download_defaults(self):
        self.pending = [k for k in models.DEFAULTS if not models.installed(k)]
        if not self.pending:
            QMessageBox.information(self, "모델", "기본 모델이 모두 설치되어 있습니다.")
            return
        self.b_all.setEnabled(False)
        self.b_all.setText("받는 중… (창을 닫지 마세요)")
        self.next_default()

    def next_default(self):
        if not self.pending:
            self.b_all.setText("기본 모델 모두 받기")
            self.b_all.setEnabled(True)
            return
        k = self.pending.pop(0)
        self.win.log(f"모델 받는 중: {models.CATALOG[k]['name']} ({models.CATALOG[k]['size']})")
        d = Downloader(k)
        d.done.connect(self.on_done)
        d.done.connect(lambda *_: self.next_default())
        self.dl.append(d)
        d.start()

    def download(self, key: str, btn: QPushButton):
        btn.setEnabled(False)
        btn.setText("받는 중…")
        d = Downloader(key)
        d.done.connect(self.on_done)
        self.dl.append(d)
        d.start()

    def on_done(self, key: str, err: str):
        if err:
            QMessageBox.warning(self, "내려받기 실패", f"{models.CATALOG[key]['name']}\n\n{err}")
        self.win.log(f"모델 {'받기 실패' if err else '받음'}: {models.CATALOG[key]['name']} {err}")
        self.fill()
        self.win.refresh_choices()


class Main(QMainWindow):
    upd_found = Signal(object)

    def __init__(self):
        super().__init__()
        self.settings = QSettings(str(paths.CONFIG / "settings.ini"), QSettings.IniFormat)
        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        icon = paths.ROOT / "onmal" / "assets" / "app.ico"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.files: dict[str, dict] = {}            # 경로 → {"segments": [...], "lang": "ko", "tgt": ""}
        self.cur: str | None = None
        self.proc: QProcess | None = None
        self.job: dict | None = None
        self.queue: list[str] = []
        self.stage, self.stage_t0, self.job_t0 = "", 0.0, 0.0
        self.filling = False
        self.undo = QUndoGroup(self)                 # 파일마다 되돌리기 기록 하나(QUndoStack), 지금 파일 것이 활성
        self.stacks: dict[str, QUndoStack] = {}
        self.dirty: set[str] = set()
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.flush_saves)
        self.hits: list[int] = []
        self.job_before: dict | None = None
        self.range = (-1.0, -1.0)
        self.out_dir = self.settings.value("job/out_dir", "") or ""    # 비어 있으면 원본 파일과 같은 폴더(기본)
        self.upd_found.connect(self.notice)
        self._build()
        self.theme = "dark"
        self.paused = False
        self.apply_theme(self.settings.value("ui/theme", "dark"))
        self.update_prompt_summary()
        g = self.settings.value("window/geometry")
        if g:
            self.restoreGeometry(g)
        else:
            self.resize(1380, 860)
        self.default_cols = self.table.horizontalHeader().saveState()
        for k, sp in self.splits.items():
            s = self.settings.value(f"window/{k}")
            if s:
                sp.restoreState(s)
        s = self.settings.value("window/table_cols")
        if s:
            self.table.horizontalHeader().restoreState(s)
        self.update_out_tip()
        QTimer.singleShot(0, self.ensure_on_screen)
        QGuiApplication.instance().screenRemoved.connect(lambda *_: QTimer.singleShot(300, self.ensure_on_screen))
        self.gpu_timer = QTimer(self)
        self.gpu_timer.timeout.connect(self.update_gpu)
        self.gpu_timer.start(3000)
        self.update_gpu()
        self.refresh_choices()
        self.update_buttons()
        self.log(f"{APP_NAME} {VERSION} 시작")
        self.log(hw.summary())                                   # 다른 PC 로 옮겨도 그 PC 에 맞게 처리한다는 것을 처음에 알림
        self._fit_told = set()
        QTimer.singleShot(0, self.tell_fit)
        QTimer.singleShot(600, self.first_run_check)

    # ---------- 자동 업데이트 ----------
    def mark_started(self):
        """화면이 뜨자마자 업데이트 실행기에 '켜졌음'을 알린다."""
        mark = os.environ.pop("ONMAL_UPDATE_MARK", "")
        if mark:
            Path(mark).write_text(OLD_VERSION, encoding="utf-8")

    def after_start(self):
        """main() 이 화면을 띄운 뒤 부른다: 업데이트 결과를 보여 주고, 새 버전을 확인한다."""
        res = os.environ.pop("ONMAL_UPDATE_RESULT", "")
        threading.Thread(target=update.refresh_launcher, daemon=True).start()
        if res == "ok":
            self.log(f"[업데이트] Ver {VERSION} 로 업데이트했습니다.")
            self.statusBar().showMessage(f"Ver {VERSION} 로 업데이트했습니다.", 15000)
        elif res:
            self.log("[업데이트] " + res)
            QMessageBox.warning(self, "업데이트", res + "\n\n지금 버전은 그대로 쓸 수 있습니다.")
            return
        url = os.environ.get("ONMAL_UPDATE_URL") or self.settings.value("update/url", update.DEFAULT_UPDATE_URL)
        try:
            snooze = float(self.settings.value("update/snooze_until", 0))
        except (TypeError, ValueError):
            snooze = 0
        if url == "off" or 0 < snooze - time.time() <= 7 * 86400:
            return
        skip = self.settings.value("update/skip", "")

        def check():                             # 데몬 스레드: 응답이 느려도 프로그램을 닫을 때 기다리지 않는다
            try:
                app = update.check_app(update.auto_info(url))
                if app and app["version"] != skip:
                    self.upd_found.emit(app)
            except Exception:  # noqa: BLE001    인터넷 오류 등은 조용히 넘어간다(머리글의 업데이트 단추로 확인하면 이유가 보임)
                pass
        threading.Thread(target=check, daemon=True).start()

    def notice(self, app: dict):
        """작업 중이거나 다른 창·메뉴·칸 편집·재생 중이면 끝난 뒤에 안내한다."""
        q = QApplication
        if (self.proc or self.queue or bg_busy() or q.activeModalWidget() or q.activePopupWidget() or self.isMinimized()
                or self.table.state() != QAbstractItemView.NoState or q.mouseButtons() != Qt.NoButton
                or self.player.mp.isPlaying()):
            QTimer.singleShot(2000, lambda: self.notice(app))
            return
        UpdateNotice(self, app).exec()

    def restart_into(self, stage: Path, version: str):
        why = ""
        self.flush_saves()
        if self.proc or bg_busy(1000):
            why = "하던 일이 있어 업데이트하지 않았습니다. 인식·번역이나 모델 받기가 끝난 뒤 다시 시도해 주세요."
        elif self.dirty:
            why = "고친 자막을 저장하지 못해 업데이트하지 않았습니다. 디스크 공간을 확인한 뒤 다시 시도해 주세요."
        else:
            QApplication.setQuitOnLastWindowClosed(False)
            try:
                if self.close():
                    update.launch_apply(stage, version)
                    QApplication.quit()
                    return
                why = "프로그램을 닫지 못해 업데이트하지 않았습니다. 다시 시도해 주세요."
            except OSError as e:
                why = f"업데이트 실행기를 켜지 못했습니다({e})."
            QApplication.setQuitOnLastWindowClosed(True)
            self.show()
        self.log("[업데이트] " + why)
        QMessageBox.warning(self, "업데이트", why + "\n\n지금 버전은 그대로 쓸 수 있습니다.")

    def first_run_check(self):
        from .diarize import supported               # 화자 분리 실행 파일이 없는 설치본에는 모델을 받으라고 하지 않는다
        missing = [models.CATALOG[k]["name"] for k in models.DEFAULTS
                   if k in models.CATALOG and not models.installed(k) and (k != "diar" or supported())]
        if missing and QMessageBox.question(
                self, "처음 실행", "AI 모델이 아직 없습니다(처음 한 번만 받으면 이후에는 인터넷 없이 동작).\n\n"
                + "\n".join("· " + m for m in missing) + "\n\n지금 모델 관리 창을 열까요?") == QMessageBox.Yes:
            self.open_models()

    # ---------- 화면 ----------
    def _build(self):
        root = self.canvas = Canvas()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(18, 10, 18, 10)
        t1 = QLabel("HoDol")
        t1.setObjectName("title")
        t2 = QLabel("Onmal AI")
        t2.setObjectName("titleAccent")
        badge = QLabel(f"v{VERSION}")
        badge.setObjectName("badge")
        badge.setToolTip(f"버전 {VERSION} · {RELEASE_DATE}")
        hl.addWidget(t1)
        hl.addWidget(t2)
        hl.addWidget(badge)
        sub = QLabel("음성인식 · 자동번역 · 자막")
        sub.setObjectName("sub")
        sub.setMinimumWidth(0)                             # 좁은 화면에서는 이 설명 문구가 먼저 줄어든다(창 최소 너비를 붙잡지 않게)
        sub.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        hl.addSpacing(8)
        hl.addWidget(sub)
        hl.addStretch()
        self.chip_asr, self.chip_mt, self.chip_gpu = QLabel(), QLabel(), QLabel()
        for c, tip in ((self.chip_asr, "선택한 인식 모델. 주황색이면 지금 메모리에 올라가 작업 중입니다."),
                       (self.chip_mt, "선택한 번역 모델. 주황색이면 지금 메모리에 올라가 작업 중입니다."),
                       (self.chip_gpu, "GPU 메모리 사용량(3초마다 갱신)")):
            c.setObjectName("chip")
            c.setToolTip(tip)
            hl.addWidget(c)
        for text, tip, fn in (("사용법", "<b>사용법</b> (F1)<br>처음 쓰는 순서, 진행 중 조작, 모델 고르는 법, 단축키를 보여 줍니다.", self.open_help),
                              ("모델", "<b>모델 관리</b> (Ctrl+M)<br>모델 내려받기·사용 설정·무결성 검사.<br>예) 고급 번역용 Hy-MT3-30B 받기", self.open_models),
                              ("업데이트 확인", "<b>업데이트 확인</b><br>프로그램·AI 모델의 새 버전이 있는지 바로 확인하고, 고른 것만 설치합니다.", self.open_update),
                              ("스킨", "<b>스킨</b><br>배경 사진, 맞춤 방식, 패널 투명도·어둡게·흐림을 정합니다.", self.open_skin),
                              ("배치", "<b>화면 배치 초기화</b><br>끌어서 바꾼 영역 크기(왼쪽·가운데·오른쪽 칸, 표·편집 영역, 재생·파형, "
                                       "진행 기록)와 표 칸 너비를 처음 배치로 되돌립니다.", self.reset_layout),
                              ("테마", "<b>테마</b><br>다크/라이트 전환", self.toggle_theme),
                              ("정보", "<b>정보</b><br>버전·라이선스 정보", self.about)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            hl.addWidget(b)
        outer.addWidget(header)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.setSpacing(10)
        # 창이 화면보다 작아지면(낮은 해상도·모니터 변경) 영역을 자르거나 겹치지 않고 스크롤 막대로 보이게. 충분히 크면 전과 같음
        self.body_scroll = QScrollArea()
        self.body_scroll.setObjectName("bodyScroll")
        self.body_scroll.setWidgetResizable(True)
        self.body_scroll.setFrameShape(QFrame.NoFrame)
        self.body_scroll.setStyleSheet("QScrollArea#bodyScroll, QScrollArea#bodyScroll > QWidget > QWidget { background: transparent; }")
        self.body_scroll.viewport().setAutoFillBackground(False)
        body.setAutoFillBackground(False)
        self.body_scroll.setWidget(body)
        outer.addWidget(self.body_scroll, 1)
        self.split = QSplitter(Qt.Horizontal)
        work = QWidget()                                   # 위: 세 칸 + 실행 단추 / 아래: 진행·기록 — 사이 경계선으로 높이 조절
        self.work_l = QVBoxLayout(work)
        self.work_l.setContentsMargins(0, 0, 0, 0)
        self.work_l.setSpacing(10)
        self.work_l.addWidget(self.split, 1)
        self.v_split = QSplitter(Qt.Vertical)
        self.v_split.addWidget(work)
        bl.addWidget(self.v_split, 1)

        # 왼쪽: 파일 + 설정
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(10)
        fc, fl = card("① 파일", "끌어다 놓기 가능")
        self.flist = FileList()
        self.flist.setToolTip("영상·음성 파일을 여기에 끌어다 놓으세요. 선택한 파일의 결과가 가운데 표에 나옵니다.")
        self.flist.dropped.connect(self.add_files)
        self.flist.currentItemChanged.connect(lambda cur, _p: self.select_file(cur.data(Qt.UserRole) if cur else None))
        fl.addWidget(self.flist, 1)
        row = QHBoxLayout()
        for text, tip, fn in (("추가", "파일 추가(Ctrl+O)", self.pick_files), ("빼기", "선택한 파일을 목록에서 뺌(파일은 지우지 않음)", self.remove_file)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        fl.addLayout(row)
        self.left_split = QSplitter(Qt.Vertical)
        self.left_split.addWidget(fc)
        ll.addWidget(self.left_split, 1)

        sc, sl = card("② 설정")

        def combo(label: str, tip: str) -> QComboBox:
            lab = QLabel(label)
            lab.setObjectName("hint")
            cb = QComboBox()
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)   # 긴 모델 이름이 왼쪽 칸을 넓히지 않게(목록은 전체 이름)
            cb.setMinimumContentsLength(22)
            cb.setToolTip(tip)
            lab.setToolTip(tip)
            sl.addWidget(lab)
            sl.addWidget(cb)
            return cb

        self.cb_src = combo("원본 언어", "‘자동 감지’면 구간마다 언어를 알아냅니다. 언어를 알면 직접 고르는 편이 더 정확합니다.")
        self.cb_src.addItem("자동 감지", "")
        for c, n in LANGS:
            self.cb_src.addItem(n, c)
        self.cb_asr = combo("인식 모델(ASR)", "<b>인식 모델</b><br>목록의 모델에 마우스를 올리면 자세한 설명이 나옵니다.<br>"
                                             "Qwen3-ASR: 52개 언어 · Cohere 2.0: 14개 언어 고정밀 · Whisper: 가볍고 빠름 · "
                                             "WhisperX 방식: 자막 시각 정확 · Kotoba·ReazonSpeech: 일본어 전용")
        self.ck_align = QCheckBox("정밀 시각 정렬(Qwen3-ForcedAligner)")
        self.ck_align.setToolTip("단어·글자 단위로 시작·끝 시각을 맞춥니다. 끄면 빠르지만 자막 시각이 거칠어집니다.\n지원: 한·일·중·영 등 11개 언어")
        self.ck_align.setChecked(self.settings.value("job/align", "true") == "true")
        sl.addWidget(self.ck_align)
        row = QHBoxLayout()
        self.lbl_asr = QLabel("")
        self.lbl_asr.setObjectName("hint")
        self.lbl_asr.setWordWrap(True)
        self.b_rec = QPushButton("추천 조합")
        self.b_rec.setToolTip("<b>추천 조합</b><br>고른 원본 언어(영어·일본어)에 맞춰 이 PC에서 비교 시험한 결과로 "
                              "인식 모델·정밀 정렬·번역 모델을 한 번에 고릅니다.<br>바꾼 뒤에도 직접 다시 고를 수 있습니다.")
        self.b_rec.clicked.connect(self.apply_recommend)
        row.addWidget(self.lbl_asr, 1)
        row.addWidget(self.b_rec)
        sl.addLayout(row)
        self.cb_tgt = combo("번역할 언어", "‘번역 안 함’이면 원문 자막만 만듭니다.")
        self.cb_tgt.addItem("번역 안 함", "")
        for c, n in LANGS:
            self.cb_tgt.addItem(n, c)
        self.cb_mt = combo("번역 모델", "<b>번역 모델</b><br>목록의 모델에 마우스를 올리면 자세한 설명이 나옵니다.<br>"
                                         "기본은 Gemma 4 12B 검열 해제(추천). 더 빠르게는 Hy-MT3-7B, 더 좋은 품질은 Gemma 4 26B 등 큰 모델(느림).")
        self.cb_way = combo("번역 방식", "<b>번역 방식</b><br>"
                            "<b>원문 충실</b>: 원문 표현을 그대로 살립니다. 가장 빠름.<br>"
                            "<b>자연스러운 대화체</b> (기본): 직역투 대신 한국 사람이 실제로 할 말처럼. "
                            "아래 ‘2차 자연화’를 켜면 범용 AI가 번역을 한 번 더 다듬습니다.<br>"
                            "<b>대화체 + 문맥 교정</b>: 먼저 인물·관계·말투를 정리하고, 앞뒤 대사를 보며 말투·호칭까지 맞춰 다듬습니다(가장 느림).<br>"
                            "어느 방식이든 자막 시간은 바뀌지 않고 번역 글자만 바뀝니다. 1차 번역은 따로 보관됩니다.")
        for k, n in (("faithful", "원문 충실"), ("natural", "자연스러운 대화체 (기본)"), ("natural_ctx", "대화체 + 문맥 교정")):
            self.cb_way.addItem(n, k)
        self.cb_way.setCurrentIndex(max(self.cb_way.findData(self.settings.value(
            "job/way", "natural" if prompt_ui.load_opts().get("polish", True) else "faithful")), 0))
        self.ck_refine = QCheckBox("2차 자연화 — 범용 AI로 번역을 한 번 더 다듬기")
        self.ck_refine.setToolTip("<b>2차 자연화</b><br>1차 번역이 끝나면 범용 AI(지금 번역 모델이 Gemma 4·Qwen4면 그 모델, "
                                  "Hy-MT3면 Gemma 4 12B)가 어색한 줄을 자연스러운 대화체로 고칩니다. 욕설·성적 표현은 같은 세기로 남깁니다.<br>"
                                  "순화되거나 원문 내용이 빠진 고침은 적용하지 않습니다. 번역 시간이 더 걸립니다(모델을 한 번 더 불러옴).")
        self.ck_refine.setChecked(self.settings.value("job/refine", "true") == "true")
        sl.addWidget(self.ck_refine)
        self.cb_way.currentIndexChanged.connect(self.update_way)
        self.update_way()
        self.ck_think = QCheckBox("생각 모드(Thinking) — 느림, 꼭 필요할 때만")
        self.ck_think.setToolTip(model_info.THINK_HELP + "<br>지원 모델(Gemma 4 12B·26B, Qwen4 35B)을 골랐을 때만 켤 수 있습니다. "
                                 "번역 전용 Hy-MT3는 생각 모드가 없습니다.<br>실측(이 PC): Gemma 4 12B 문장당 약 28초(끔 약 1초), Qwen4 35B 문장당 100~180초. "
                                 "추론하다 답이 비면 그 줄만 생각 없이 다시 번역합니다.")
        self.ck_think.setChecked(self.settings.value("job/think", "false") == "true")
        sl.addWidget(self.ck_think)
        row = QHBoxLayout()
        b = QPushButton("번역 지시문 · 용어집…")
        b.setToolTip("<b>번역 지시문 · 용어집</b><br>수위(원문 그대로/더 강하게), 자연스럽게 다듬기, 대사 끝 마침표 빼기, 문체, "
                     "자유 지시문, 배경 정보, 용어집을 정합니다. 모든 번역 모델에 같은 형식으로 전달됩니다.<br>"
                     "예) 지시문 ‘신음 소리는 아앙·하읏 처럼 한국어 의성어로’")
        b.clicked.connect(self.open_prompt)
        row.addWidget(b)
        sl.addLayout(row)
        self.lbl_prompt = QLabel("")
        self.lbl_prompt.setObjectName("hint")
        self.lbl_prompt.setWordWrap(True)
        self.lbl_prompt.setToolTip("지금 적용되는 번역 지시 요약")
        sl.addWidget(self.lbl_prompt)
        self.cb_dev = combo("처리 장치", "자동: NVIDIA GPU 를 쓰고, 메모리가 모자라면 CPU 로 바꿉니다.\nCPU: 느리지만 GPU 없이 동작합니다.")
        self.cb_dev.addItem("자동 (GPU 우선)", "auto")
        self.cb_dev.addItem("CPU 만", "cpu")
        self.ck_mark = QCheckBox("저장할 때 불확실 구간에 [?] 표시")
        self.ck_mark.setToolTip("잘 안 들려 확실하지 않은 구간 앞에 [?] 를 붙여 저장합니다. 끄면 표시 없이 저장합니다.")
        self.ck_mark.setChecked(self.settings.value("job/mark", "false") == "true")
        sl.addWidget(self.ck_mark)
        self.ck_dialog = QCheckBox("화자 구분: 화자가 바뀌는 짧은 대사는 ‘- ’ 대화 자막으로")
        self.ck_dialog.setToolTip("<b>화자 구분(대화 자막)</b><br>인식할 때 화자 분리 모델로 누가 말하는지 나누고(표의 ‘화자’ 칸),<br>"
                                  "저장할 때 <b>화자가 서로 다른</b> 짧은 대사 두 줄만 한 자막에 합쳐 각 줄 앞에 ‘- ’를 붙입니다.<br>"
                                  "한 사람이 이어 말하거나 화자가 확실하지 않은 줄은 합치지 않습니다. 원문·번역 파일의 구조가 같습니다.<br>"
                                  "화자는 표의 ‘화자’ 칸이나 오른쪽 클릭 메뉴에서 직접 고칠 수 있습니다(되돌리기 가능).")
        self.ck_dialog.setChecked(self.settings.value("job/dialog", "false") == "true")
        sl.addWidget(self.ck_dialog)
        for cb, key in ((self.cb_src, "job/src"), (self.cb_tgt, "job/tgt"), (self.cb_dev, "job/device")):
            i = cb.findData(self.settings.value(key, cb.itemData(0)))
            cb.setCurrentIndex(max(i, 0))
        self.cb_asr.currentIndexChanged.connect(self.update_chips)
        self.cb_asr.currentIndexChanged.connect(self.update_asr_hint)
        self.cb_src.currentIndexChanged.connect(self.update_asr_hint)
        self.cb_mt.currentIndexChanged.connect(self.update_chips)
        self.cb_mt.currentIndexChanged.connect(self.update_think)
        self.cb_mt.currentIndexChanged.connect(self.tell_fit)
        sl.addStretch()
        self.left_split.addWidget(sc)
        self.split.addWidget(left)

        # 가운데: 구간 표
        mid = QWidget()
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        mc, mcl = card("③ 원문 · 번역", "아래 편집 영역 또는 두 번 눌러 고침 · 오른쪽 클릭: 줄 추가·삭제·나누기·합치기 · ⚠ 확인 필요 · ✎ 직접 고침")
        self.lbl_info = QLabel("")
        self.lbl_info.setObjectName("hint")
        top = QHBoxLayout()
        top.addWidget(self.lbl_info, 1)
        bar = self._edit_bar()
        for b in (self.b_undo, self.b_redo, self.b_tools):
            top.addWidget(b)
        mcl.addLayout(top)
        mcl.addLayout(bar)
        self.results = QListWidget()
        self.results.setMaximumHeight(130)
        self.results.setVisible(False)
        self.results.setToolTip("검색·검사 결과. 누르면 그 줄로 가서 재생 위치도 옮깁니다. 원문 | 번역 을 함께 보여 줍니다.")
        self.results.currentRowChanged.connect(self.on_result)
        mcl.addWidget(self.results)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["#", "시작", "끝", "화자", "원문", "번역", "표시"])
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)   # 글자 키·Space 로 편집이 시작되지 않게
        self.table.setItemDelegate(MultiLineDelegate(self.table))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.row_menu)
        self.table.installEventFilter(self)
        self.table.horizontalHeaderItem(C_SPK).setToolTip("<b>화자</b><br>A·B·C… 같은 글자. 비우면 ‘모름’(하이픈을 붙이지 않음).<br>"
                                                         "화자 구분을 켜고 인식하면 자동으로 채워지고, 두 번 눌러 고칠 수 있습니다.")
        self.table.horizontalHeaderItem(C_FLAG).setToolTip("확인할 점: 불확실·번역 의심·직접 고침(✎)·자막 기준 검사 결과(겹침, 너무 짧음/김, 줄 길이, 읽기 속도)")
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(C_TXT, QHeaderView.Stretch)
        hh.setSectionResizeMode(C_TR, QHeaderView.Stretch)
        for c, w in ((C_NUM, 40), (C_ST, 92), (C_EN, 92), (C_SPK, 44), (C_FLAG, 120)):
            self.table.setColumnWidth(c, w)
        self.table.itemChanged.connect(self.on_edit)
        self.table.cellClicked.connect(self.on_row_click)
        self.mid_split = QSplitter(Qt.Vertical)
        self.mid_split.addWidget(self.table)
        mcl.addWidget(self.mid_split, 1)
        self.edp = EditPanel(ts, self.settings)
        self.edp.committed.connect(lambda: self.commit_panel())
        self.edp.nudged.connect(self.nudge_time)
        self.edp.splitRequested.connect(self.split_cursor)
        self.edp.mergeRequested.connect(lambda: (self.commit_panel(), self.merge_rows()))
        self.table.itemSelectionChanged.connect(self.load_panel)
        self.mid_split.addWidget(self.edp)
        ml.addWidget(mc)
        self.split.addWidget(mid)
        pc_, pcl = card("④ 재생", "줄을 누르면 그 대사부터 재생 · Space 재생/멈춤 · 아래 파형에서 시간 조절")
        self.player = Player(self.settings)
        self.player.rowChanged.connect(self.on_play_row)
        self.player.setStartHere.connect(lambda r, t: self.set_time(r, 1, t))
        self.player.setEndHere.connect(lambda r, t: self.set_time(r, 2, t))
        self.wave = WavePanel(self.settings)
        tl = self.wave.tl
        tl.seekRequested.connect(self.wave_seek)
        self.scrub_on, self.seek_want, self.seek_sent = False, 0.0, None
        # 끄는 동안: 앞 위치의 화면이 그려진 뒤에 가장 최근 위치 하나만 보냄(새 요청이 그리던 화면을 계속 취소해 멈춰 보이지 않게).
        # 화면이 안 오면(같은 프레임 등) 250ms 뒤 다시 보냄
        self.seek_timer = QTimer(self)
        self.seek_timer.setSingleShot(True)
        self.seek_timer.setInterval(250)
        self.seek_timer.timeout.connect(self.seek_next)
        self.player.view.video.videoSink().videoFrameChanged.connect(lambda _f: self.scrub_on and self.seek_next())
        tl.rowClicked.connect(self.select_row)
        tl.rowDoubleClicked.connect(lambda r: self.player.seek_to(self.segs()[r]["start"]))
        tl.timingChanged.connect(self.on_timeline_timing)
        tl.rangeChanged.connect(self.on_range)
        tl.audioOp.connect(self.on_audio_op)
        tl.toggleRequested.connect(self.player.toggle)
        tl.scrubbing.connect(self.on_scrub)
        tl.timingPreview.connect(self.on_timing_preview)
        tl.deleteRequested.connect(self.delete_from_wave)
        self.ph_base, self.ph_shown = (0, time.monotonic()), 0.0
        self.ph_timer = QTimer(self)
        self.ph_timer.setInterval(16)
        self.ph_timer.timeout.connect(self.tick_playhead)
        self.player.mp.positionChanged.connect(self.on_pos_base)
        self.pv_split = QSplitter(Qt.Vertical)
        self.pv_split.addWidget(self.player)
        self.pv_split.addWidget(self.wave)
        self.pv_split.setStretchFactor(0, 3)
        self.pv_split.setStretchFactor(1, 1)
        pcl.addWidget(self.pv_split, 1)
        self.split.addWidget(pc_)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 1)

        # 실행 버튼
        act = QHBoxLayout()
        self.b_asr = QPushButton("인식")
        self.b_asr.setToolTip("선택한 파일의 음성을 원문 텍스트로 바꿉니다(Ctrl+R). 다시 누르면 다시 인식합니다.")
        self.b_mt = QPushButton("번역")
        self.b_mt.setToolTip("가운데 표의 원문(고친 내용 포함)을 번역합니다(Ctrl+T). 원문은 바뀌지 않습니다.\n"
                             "일부 줄만 다시 번역하려면 표에서 줄을 고른 뒤 오른쪽 클릭 → ‘선택한 줄만 번역’(Ctrl+Shift+T).")
        self.b_all = QPushButton("인식 + 번역")
        self.b_all.setObjectName("primary")
        self.b_all.setToolTip("선택한 파일을 인식하고 바로 번역합니다(Ctrl+Enter).")
        self.b_queue = QPushButton("목록 전체 처리")
        self.b_queue.setToolTip("목록의 모든 파일을 인식(+번역)하고 출력 폴더에 자동 저장합니다.")
        self.b_pause = QPushButton("일시정지")
        self.b_pause.setObjectName("pause")
        self.b_pause.setToolTip("<b>일시정지 / 계속</b> (Ctrl+P)<br>지금 처리 중인 문장·묶음이 끝나면 잠시 멈춥니다. 다시 누르면 이어서 합니다.<br>"
                                "그래픽 메모리는 그대로 잡고 있습니다.")
        self.b_stop = QPushButton("정지")
        self.b_stop.setToolTip("<b>정지</b><br>작업을 끝냅니다. 번역 중이면 <b>그때까지 번역한 줄은 남깁니다</b>.<br>"
                               "인식 중이면 이전 결과를 그대로 둡니다. 남은 줄은 ‘번역’을 다시 누르면 처음부터 다시 번역합니다.")
        self.b_cancel = QPushButton("취소")
        self.b_cancel.setObjectName("danger")
        self.b_cancel.setToolTip("<b>취소</b> (Esc)<br>즉시 멈추고 이번 작업 결과를 버립니다. 모델이 메모리에서 내려갑니다.")
        self.b_retry = QPushButton("다시 시도")
        self.b_retry.setToolTip("마지막 작업을 같은 설정으로 다시 실행합니다.")
        self.b_save = QPushButton("저장")
        self.b_save.setToolTip("원문·번역 자막을 SRT/VTT/TXT 로 저장합니다(Ctrl+S).")
        self.b_out = QPushButton("출력 폴더…")
        self.b_out.setToolTip("‘모두 저장’과 ‘목록 전체 처리’ 결과가 저장될 폴더")
        self.b_asr.clicked.connect(lambda: self.start("asr"))
        self.b_mt.clicked.connect(lambda: self.start("mt"))
        self.b_all.clicked.connect(lambda: self.start("all"))
        self.b_queue.clicked.connect(self.start_queue)
        self.b_cancel.clicked.connect(self.cancel)
        self.b_pause.clicked.connect(self.toggle_pause)
        self.b_stop.clicked.connect(self.stop_job)
        self.b_retry.clicked.connect(self.retry)
        self.b_out.clicked.connect(self.pick_out)
        menu = QMenu(self)
        for text, which, ext in (("원문 SRT", "text", ".srt"), ("번역 SRT", "tr", ".srt"), ("원문+번역 SRT(2줄)", "both", ".srt"),
                                 ("원문 VTT", "text", ".vtt"), ("번역 VTT", "tr", ".vtt"), ("원문 TXT", "text", ".txt"), ("번역 TXT", "tr", ".txt")):
            a = QAction(text, self)
            a.triggered.connect(lambda _=False, w=which, e=ext: self.save_one(w, e))
            menu.addAction(a)
        menu.addSeparator()
        a = QAction("모두 저장 (출력 폴더)", self)
        a.triggered.connect(lambda: self.save_all(self.cur, ask=True))
        menu.addAction(a)
        menu.addAction("출력 폴더 고르기…", self.pick_out)
        menu.addAction("출력 폴더를 원본 파일 폴더로 (기본)", self.reset_out)
        self.b_save.setMenu(menu)
        for b in (self.b_asr, self.b_mt, self.b_all, self.b_queue):
            act.addWidget(b)
        act.addStretch()
        for b in (self.b_pause, self.b_stop, self.b_cancel, self.b_retry, self.b_out, self.b_save):
            act.addWidget(b)
        self.work_l.addLayout(act)

        # 진행·로그
        pc, pl = card("⑤ 진행")
        r = QHBoxLayout()
        self.lbl_stage = QLabel("대기 중")
        self.lbl_eta = QLabel("")
        self.lbl_eta.setObjectName("hint")
        r.addWidget(self.lbl_stage)
        r.addStretch()
        r.addWidget(self.lbl_eta)
        pl.addLayout(r)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        pl.addWidget(self.bar)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(3000)
        self.logbox.setMinimumHeight(60)                   # 아래 경계선을 끌어 기록 칸 높이 조절
        self.logbox.setToolTip("작업 기록과 오류. logs 폴더에도 저장됩니다.")
        pl.addWidget(self.logbox)
        self.v_split.addWidget(pc)
        self.splits = {"split3": self.split, "split_pv": self.pv_split, "split_left": self.left_split,
                       "split_mid": self.mid_split, "split_v": self.v_split}
        for sp in self.splits.values():
            sp.setChildrenCollapsible(False)               # 끝까지 끌어도 영역이 사라지지 않게(각 영역 최소 크기 유지)
            sp.setHandleWidth(6)
            sp.handle(1).setToolTip("끌어서 크기 조절 · 배치는 저장되어 다음 실행에도 유지됩니다(머리의 ‘배치’로 기본값).")
        self.v_split.setStretchFactor(0, 1)
        self.v_split.setStretchFactor(1, 0)
        self.mid_split.setStretchFactor(0, 1)
        self.mid_split.setStretchFactor(1, 0)
        self.default_layout()

        for seq, fn in (("Ctrl+O", self.pick_files), ("Ctrl+R", lambda: self.start("asr")), ("Ctrl+T", lambda: self.start("mt")), ("Ctrl+Shift+T", self.translate_sel), ("Ctrl+Shift+Y", lambda: self.start_sync(self.sel_rows() or None)),
                        ("Ctrl+Return", lambda: self.start("all")), ("Escape", self.cancel), ("Ctrl+M", self.open_models),
                        ("Ctrl+S", lambda: self.save_all(self.cur, ask=True)), ("F1", self.open_help),
                        ("Ctrl+P", self.toggle_pause), ("Ctrl+[", lambda: self.mark_sel(True)),
                        ("Ctrl+]", lambda: self.mark_sel(False)), ("F11", lambda: self.mark_sel(True)),
                        ("F12", lambda: self.mark_sel(False)), ("F10", self.mark_end_next), ("F9", self.mark_start_shift),
                        ("F5", self.play_sel), ("Ctrl+Space", self.player.toggle), ("Ctrl+Alt+V", self.split_cursor),
                        ("F8", lambda: self.next_issue(1)), ("Shift+F8", lambda: self.next_issue(-1)),
                        (",", lambda: self.step_frame(-1)), (".", lambda: self.step_frame(1)), ("Ctrl+F", self.focus_search),
                        ("Ctrl+H", self.replace_dialog), ("F3", lambda: self.next_hit(1)), ("Shift+F3", lambda: self.next_hit(-1)),
                        ("Ctrl+G", self.focus_time), ("Alt+Up", lambda: self.step_row(-1)), ("Alt+Down", lambda: self.step_row(1)),
                        ("Ctrl+L", self.loop_row)):
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(fn)
            self.addAction(a)
        # 되돌리기: 글자 편집칸 안에서는 그 칸의 Ctrl+Z 가 먼저(LineEditor·QLineEdit 가 단축키를 먼저 받음)
        self.act_undo = self.undo.createUndoAction(self, "되돌리기")
        self.act_undo.setShortcuts([QKeySequence("Ctrl+Z")])
        self.act_redo = self.undo.createRedoAction(self, "다시 실행")
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        self.addAction(self.act_undo)
        self.addAction(self.act_redo)
        self.b_undo.setToolTip("<b>되돌리기</b> (Ctrl+Z)<br>자막 추가·삭제·수정·줄바꿈·나누기·합치기·시간·화자·소리 편집을 하나씩 되돌립니다.<br>"
                               "글자를 고치는 칸 안에서는 그 칸의 글자 되돌리기가 먼저 됩니다.")
        self.b_redo.setToolTip("<b>다시 실행</b> (Ctrl+Y)<br>되돌린 편집을 다시 적용합니다. 새 편집을 하면 다시 실행 기록은 지워집니다.")

    def apply_theme(self, name: str | None = None):
        """테마 + 스킨. 스킨이 있으면 창 배경은 그림(Canvas)이 그리고, 카드·패널은 '패널 투명도'만큼 비친다."""
        if name:
            self.theme = name if name in ("dark", "light") else "dark"
        self.colors = dict(DARK if self.theme == "dark" else LIGHT)
        MultiLineDelegate.accent, MultiLineDelegate.sel = QColor(self.colors["accent"]), QColor(self.colors["sel"])
        c = dict(self.colors, winbg=self.colors["bg"])
        sk = skin_cfg(self.settings)
        pix = QPixmap(sk["path"]) if sk["path"] else None
        if sk["path"] and (pix is None or pix.isNull()):
            self.log(f"스킨 사진을 열 수 없어 기본 스킨으로 돌아갑니다: {sk['path']}")
            self.settings.setValue("skin/path", "")
            pix = None
        if pix is not None:
            a = sk["opacity"] / 100

            def rgba(h: str, k: float = 1.0) -> str:
                h = h.lstrip("#")
                return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{min(a * k, 1):.2f})"
            c.update(winbg="transparent", panel=rgba(c["panel"]), input=rgba(c["input"]), hdr=rgba(c["hdr"]),
                     btn=rgba(c["btn"], 1.2), btnh=rgba(c["btnh"], 1.4))
        self.canvas.set_skin(pix, sk["fit"], sk["dim"], sk["blur"], sk["path"])
        QApplication.instance().setStyleSheet(STYLE.format(**c))
        self.settings.setValue("ui/theme", self.theme)
        self.fill_table()

    def open_skin(self):
        d = SkinDialog(self)
        d.changed.connect(lambda: self.apply_theme())
        d.exec()

    def open_help(self):
        HelpDialog(self).exec()

    def open_prompt(self):
        if prompt_ui.PromptDialog(self).exec():
            self.update_prompt_summary()
            self.log("번역 지시문을 저장했습니다: " + prompt_ui.summary(prompt_ui.load_opts()))

    def update_prompt_summary(self):
        self.lbl_prompt.setText(prompt_ui.summary(prompt_ui.load_opts()))

    def toggle_theme(self):
        self.apply_theme("light" if self.theme == "dark" else "dark")

    def default_layout(self):
        """처음 배치(비율). 창 크기에 맞춰 늘어난다."""
        for sp, sizes in ((self.split, [270, 720, 470]), (self.pv_split, [420, 150]), (self.left_split, [300, 450]),
                          (self.mid_split, [520, 170]), (self.v_split, [640, 140])):
            sp.setSizes(sizes)

    def reset_layout(self):
        self.default_layout()
        self.table.horizontalHeader().restoreState(self.default_cols)
        for k in [*self.splits, "table_cols"]:
            self.settings.remove(f"window/{k}")
        self.log("화면 배치를 처음 상태로 되돌렸습니다.")

    def ensure_on_screen(self):
        """모니터가 빠졌거나 해상도가 바뀌어 창이 화면 밖이면 주 모니터 안으로 옮긴다(LipSync AI 방식)."""
        fr = self.frameGeometry()
        title = QRect(fr.left(), fr.top(), fr.width(), 40)
        if any(sc.availableGeometry().intersected(title).width() >= 120 for sc in QGuiApplication.screens()):
            return
        av = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(max(min(self.width(), av.width() - 40), 900), max(min(self.height(), av.height() - 60), 600))
        self.move(av.left() + (av.width() - self.width()) // 2, av.top() + (av.height() - self.height()) // 2)

    # ---------- 모델 선택 ----------
    def enabled(self, key: str) -> bool:
        return self.settings.value(f"models/{key}", "true") == "true"

    def set_enabled(self, key: str, on: bool):
        self.settings.setValue(f"models/{key}", "true" if on else "false")
        self.refresh_choices()

    def refresh_choices(self):
        for cb, role, skey in ((self.cb_asr, "asr", "job/asr"), (self.cb_mt, "mt", "job/mt")):
            want = cb.currentData() or self.settings.value(skey, "") or (models.DEFAULT_MT if role == "mt" else "")
            cb.blockSignals(True)
            cb.clear()
            for key, m in models.CATALOG.items():
                if m["kind"] == role and self.enabled(key):
                    cb.addItem(m["name"] + ("" if models.installed(key) else "  (설치 필요)"), key)
                    cb.setItemData(cb.count() - 1, model_info.card(key, m, f"<br><i>파일 {m['size']} · {m['license']}</i>"),
                                   Qt.ToolTipRole)
            i = cb.findData(want)
            cb.setCurrentIndex(max(i, 0))
            cb.blockSignals(False)
        self.update_asr_hint()
        self.update_chips()
        self.update_think()

    def update_asr_hint(self):
        """인식 모델 칸 아래 안내: 일본어 전용 모델 경고, 원본 언어별 추천. 정밀 정렬 칸도 여기서 켜고 끈다."""
        key, src = self.cb_asr.currentData() or "", self.cb_src.currentData() or ""
        self.ck_align.setEnabled(key in model_info.ALIGN_OK and models.installed("qwen-aligner"))
        rec = model_info.RECOMMEND.get(src)
        if key in model_info.JA_ONLY and src not in ("", "ja"):     # 자동 감지는 일본어로 처리하므로 막지 않음
            text = "⚠ 일본어 전용 모델입니다. 원본 언어를 ‘일본어’ 또는 ‘자동 감지’로 고르세요."
        elif rec:
            name = models.CATALOG[rec["asr"]]["short"]
            text = f"추천: {name}" if key != rec["asr"] else f"추천 모델({name})을 쓰는 중"
        else:
            text = "원본 언어를 영어·일본어로 고르면 추천 조합을 알려 드립니다."
        self.lbl_asr.setText(text)
        self.lbl_asr.setToolTip(rec["why"] if rec else "추천은 이 PC에서 영어·일본어로 비교 시험한 결과만 근거로 합니다.")
        self.b_rec.setEnabled(bool(rec))

    def apply_recommend(self):
        rec = model_info.RECOMMEND.get(self.cb_src.currentData() or "")
        if not rec:
            return
        for cb, key in ((self.cb_asr, rec["asr"]), (self.cb_mt, rec["mt"])):
            i = cb.findData(key)
            if i >= 0:
                cb.setCurrentIndex(i)
        self.ck_align.setChecked(rec["align"])
        self.log(f"추천 조합 적용: {self.cb_asr.currentText()} / {self.cb_mt.currentText()} — {rec['why']}")

    def update_way(self):
        w = self.cb_way.currentData()
        self.ck_refine.setEnabled(w == "natural")         # 원문 충실 = 다듬지 않음, 문맥 교정 = 항상 2차
        self.ck_refine.setText("2차 자연화 — 범용 AI로 번역을 한 번 더 다듬기" + (" (문맥 교정에 포함)" if w == "natural_ctx" else ""))

    def refine_key(self) -> str:
        """2차 자연화 모델: 고른 번역 모델이 범용 AI면 그 모델, 아니면 기본(Gemma 4 12B), 없으면 설치된 범용 AI 아무거나."""
        mt = self.cb_mt.currentData() or ""
        cand = [mt] if models.CATALOG.get(mt, {}).get("engine") == "llm" else []
        cand += [models.DEFAULT_MT] + [k for k, m in models.CATALOG.items() if m.get("engine") == "llm"]
        return next((k for k in cand if k in models.CATALOG and models.installed(k)), "")

    def tell_fit(self, *_):
        """고른 번역 모델이 이 PC 의 그래픽 메모리에 안 들어가면 한 번 알림(자동으로 CPU 와 나눠 실음)."""
        key = self.cb_mt.currentData()
        if not hasattr(self, "_fit_told") or key not in models.CATALOG or key in self._fit_told:
            return
        self._fit_told.add(key)
        note = hw.fit_note(hw.size_gb(models.CATALOG[key].get("size", "")))
        if note:
            self.log(f"번역 모델 {models.CATALOG[key]['short']}: {note}")

    def update_think(self):
        self.ck_think.setEnabled(model_info.supports_think(self.cb_mt.currentData() or ""))

    def running_models(self) -> set:
        if not (self.proc and self.job):
            return set()
        if self.stage in ("asr", "extract"):
            return {self.job.get("asr_key", "")}
        if self.stage == "align":
            return {"qwen-aligner"}
        if self.stage in ("mt", "mt_load"):
            return {self.job.get("mt_key", "")}
        return set()

    def update_chips(self):
        run = self.running_models()
        for chip, cb, label in ((self.chip_asr, self.cb_asr, "인식"), (self.chip_mt, self.cb_mt, "번역")):
            key = cb.currentData()
            name = models.CATALOG[key]["short"] if key in models.CATALOG else "없음"
            on = key in run or (label == "인식" and "qwen-aligner" in run)
            chip.setText(f"{label}: {name}" + (" · 실행 중" if on else ""))
            chip.setObjectName("chipOn" if on else "chip")
            chip.style().unpolish(chip)
            chip.style().polish(chip)

    def update_gpu(self):
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=3, creationflags=NOWIN,
                               env={**os.environ, "ProgramFiles": os.environ.get("ProgramFiles", r"C:\Program Files")})   # hw._gpus 와 같은 이유
            used, total = (int(x) for x in r.stdout.split("\n")[0].split(","))
            self.chip_gpu.setText(f"GPU {used / 1024:.1f}/{total / 1024:.0f}GB")
        except Exception:  # noqa: BLE001
            self.chip_gpu.setText("GPU 없음(CPU)")

    def open_models(self):
        ModelDialog(self).exec()

    def open_update(self):
        d = UpdateDialog(self)
        QTimer.singleShot(0, d.check)            # 단추 이름대로 창이 열리면 바로 확인한다
        d.exec()

    def about(self):
        lic = "\n".join(f"· {m['name']} — {m['license']}" for m in models.CATALOG.values())
        QMessageBox.about(self, "정보", f"{APP_NAME} {VERSION} ({RELEASE_DATE})\n제작: {AUTHOR}\n\n"
                          "완전 로컬(오프라인) 음성인식·번역 프로그램입니다. 음성과 자막은 외부로 보내지 않습니다.\n\n"
                          f"모델 라이선스\n{lic}\n\n"
                          "도구: PySide6(LGPL), PyTorch(BSD), FFmpeg(GPL 빌드, 별도 실행 파일), llama.cpp(MIT), "
                          "faster-whisper(MIT), Silero VAD(MIT), qwen-asr(Apache 2.0)")

    # ---------- 파일 ----------
    def pick_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "파일 추가", self.settings.value("job/last_dir", ""),
                                             "영상·음성 (" + " ".join("*" + e for e in sorted(MEDIA_EXT)) + ");;"
                                             "자막 파일만 번역 (" + " ".join("*" + e for e in sorted(SUB_EXT)) + ");;모든 파일 (*.*)")
        if fs:
            self.settings.setValue("job/last_dir", str(Path(fs[0]).parent))
            self.add_files(fs)

    def add_files(self, fs: list[str]):
        added = 0
        for f in fs:
            p = Path(f)
            if p.is_dir():
                self.add_files([str(x) for x in sorted(p.iterdir()) if x.suffix.lower() in MEDIA_EXT | SUB_EXT])
                continue
            if p.suffix.lower() not in MEDIA_EXT | SUB_EXT or str(p) in self.files:
                continue
            entry = {"segments": [], "lang": "", "tgt": "", "audio_ops": []}
            saved = edit.load_project(PROJ, str(p))
            if saved and saved.get("segments") is not None:
                entry.update(saved)
                self.log(f"이전에 고친 내용을 불러왔습니다: {p.name} (구간 {len(saved.get('segments') or [])}개)")
            elif is_sub(str(p)):                          # 자막 파일만: 영상 없이 원문으로 읽어 번역·저장
                try:
                    cues = subtitle.read_file(p)
                except OSError as e:
                    self.log(f"자막을 읽지 못했습니다: {p.name} ({e})")
                    continue
                if not cues:
                    self.log(f"자막 줄을 찾지 못했습니다: {p.name} (SRT/VTT 형식인지 확인)")
                    continue
                from .asr import guess_lang
                lang = guess_lang(" ".join(c["text"] for c in cues[:200]))
                entry.update(lang=lang, segments=[{**c, "tr": "", "lang": lang, "uncertain": False} for c in cues])
                self.log(f"자막 파일을 불러왔습니다: {p.name} ({len(cues)}줄, 원문 언어 추정 {lang}) — 영상 없이 ‘번역’ 후 저장할 수 있습니다.")
            self.files[str(p)] = entry
            it = QListWidgetItem(p.name)
            it.setData(Qt.UserRole, str(p))
            it.setToolTip(str(p))
            self.flist.addItem(it)
            added += 1
        if added and self.flist.currentRow() < 0:
            self.flist.setCurrentRow(0)
        self.update_buttons()

    def remove_file(self):
        it = self.flist.currentItem()
        if not it or self.proc:
            return
        path = it.data(Qt.UserRole)
        self.flush_saves()
        self.files.pop(path, None)
        st = self.stacks.pop(path, None)
        if st:
            self.undo.removeStack(st)
        self.flist.takeItem(self.flist.row(it))
        self.update_buttons()

    def select_file(self, path: str | None):
        if self.table.state() == QAbstractItemView.EditingState:
            self.table.setFocus()
        self.cur = path
        media_path = None if path and is_sub(path) else path   # 자막 파일만 연 경우 플레이어·파형은 비움
        self.player.load(media_path)
        self.player.loop = None
        self.wave.tl.load(media_path)
        self.undo.setActiveStack(self.stack_for(path) if path else None)
        self.results.clear()
        self.results.setVisible(False)
        self.fill_table()
        self.update_buttons()

    def mark_file(self, path: str):
        for i in range(self.flist.count()):
            it = self.flist.item(i)
            if it.data(Qt.UserRole) == path:
                d = self.files[path]
                done = "✓ " if d["segments"] else ""
                it.setText(done + Path(path).name + (f"  [{d['lang']}→{d['tgt']}]" if d.get("tgt") else f"  [{d['lang']}]" if d["lang"] else ""))

    # ---------- 표 ----------
    def segs(self) -> list[dict]:
        return self.files.get(self.cur, {}).get("segments", []) if self.cur else []

    def fill_table(self, keep_row: int | None = None):
        if not hasattr(self, "table"):
            return
        self.filling = True
        sb = self.table.verticalScrollBar().value()
        segs = self.segs()
        # 줄 수·테마·파일이 같으면 내용이 바뀐 줄만 다시 그린다(2000줄 편집 1회 약 0.26초 → 수 ms)
        key = (self.cur, self.theme, len(segs))
        shown = self._shown if getattr(self, "_shown_key", None) == key else None
        self._shown_key, self._shown = key, (shown if shown is not None else [None] * len(segs))
        changed = []
        sel0 = self.sel_rows()
        self.table.setRowCount(len(segs))
        warn, edc, bad = QColor(self.colors["warn"]), QColor(self.colors["edit"]), QColor("#5A2A2A" if self.theme == "dark" else "#F8D0CC")
        issues: dict[int, list[str]] = {}
        for i, m in edit.check(segs):
            issues.setdefault(i, []).append(m)
        for r, s in enumerate(segs):
            flags = []
            if s.get("uncertain"):
                flags.append("⚠ 불확실")
            if s.get("tr_flag"):
                flags.append("⚠ " + s["tr_flag"])
            if s.get("edited"):
                flags.append("✎")
            flags += issues.get(r, [])
            vals = [str(r + 1), ts(s["start"]), ts(s["end"]), s.get("spk") or "", s.get("text", ""), s.get("tr", ""), " · ".join(flags)]
            sig = (vals, bool(s.get("uncertain")), bool(s.get("tr_flag")), bool(s.get("edited")), tuple(issues.get(r, ())), round(s["end"] - s["start"], 2))
            if self._shown[r] == sig and self.table.item(r, 0) is not None:
                continue
            self._shown[r] = sig
            changed.append(r)
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c in (C_NUM, C_FLAG):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == C_FLAG and issues.get(r):
                    it.setToolTip("\n".join(issues[r]))
                if c in (C_TXT, C_TR):
                    n = len((v or "").split("\n"))
                    it.setToolTip(f"{n}줄 · {edit.width(v.replace(chr(10), '')):g}자 · {s['end'] - s['start']:.2f}초" if v else "")
                if (s.get("uncertain") and c == C_TXT) or (s.get("tr_flag") and c == C_TR):
                    it.setBackground(warn)
                elif issues.get(r) and c in (C_ST, C_EN, C_FLAG):
                    it.setBackground(bad)
                elif s.get("edited") and c in (C_TXT, C_TR):
                    it.setBackground(edc)
                self.table.setItem(r, c, it)
        if shown is None:
            self.table.resizeRowsToContents()
        else:
            for r in changed:
                self.table.resizeRowToContents(r)
        self.table.verticalScrollBar().setValue(sb)
        if hasattr(self, "player"):
            self.player.set_segments(segs)
            self.wave.tl.set_segments(segs, self.files.get(self.cur, {}).get("audio_ops", []) if self.cur else [])
        d = self.files.get(self.cur) if self.cur else None
        if d and segs:
            n_u = sum(1 for s in segs if s.get("uncertain"))
            n_f = sum(1 for s in segs if s.get("tr_flag"))
            n_i = len(issues)
            self.lbl_info.setText(f"구간 {len(segs)}개 · 언어 {LANG_NAME.get(d['lang'], d['lang'] or '?')}"
                                  + (f" → {LANG_NAME.get(d['tgt'], d['tgt'])}" if d.get("tgt") else "")
                                  + (f" · 불확실 {n_u}" if n_u else "") + (f" · 번역 확인 필요 {n_f}" if n_f else "")
                                  + (f" · 자막 기준 확인 {n_i}줄" if n_i else ""))
        else:
            self.lbl_info.setText("파일을 고르고 ‘인식’을 누르세요. 또는 ‘도구 → 자막 불러오기’." if self.cur else "왼쪽에 파일을 끌어다 놓으세요.")
        self.filling = False
        if keep_row is not None and 0 <= keep_row < len(segs):
            self.select_row(keep_row, seek=False)
        elif sel0 and shown is not None and self.sel_rows() != sel0:
            # 바뀐 줄만 새 칸으로 바꾸면 그 줄의 선택이 풀린다: 갱신 전 선택을 그대로 되살림(스크롤·재생 위치는 그대로)
            sm, m = self.table.selectionModel(), self.table.model()
            sel = QItemSelection()
            for r in sel0:
                if r < len(segs):
                    sel.select(m.index(r, 0), m.index(r, m.columnCount() - 1))
            sm.select(sel, QItemSelectionModel.ClearAndSelect)
        self.load_panel()

    def forget_row(self, r: int):
        if 0 <= r < len(getattr(self, "_shown", [])):
            self._shown[r] = None

    # 모든 편집은 여기로: 바꾸기 전·후를 찍어 되돌리기 기록에 넣는다
    def stack_for(self, path: str) -> QUndoStack:
        if path not in self.stacks:
            st = QUndoStack(self)
            st.setUndoLimit(300)
            self.undo.addStack(st)
            self.stacks[path] = st
        return self.stacks[path]

    def apply(self, fn, text: str, row: int = -1) -> bool:
        """fn(segs, d) 가 자막·오디오 편집을 바꾼다. 바뀐 게 없으면 기록하지 않는다."""
        if not self.cur or self.proc:
            return False
        d = self.files[self.cur]
        d.setdefault("audio_ops", [])
        before = edit.snap(d)
        try:
            fn(d["segments"], d)
        except (ValueError, IndexError) as e:
            for k in edit.KEYS:                              # 실패하면 원래대로
                d[k] = before[k]
            self.log(f"편집 실패: {e}")
            return False
        if getattr(self, "keep_rows", False) and len(d["segments"]) != len(before["segments"]):
            for k in edit.KEYS:                              # AI 교정 창이 열려 있으면 줄 수를 바꾸지 않는다(제안의 줄 번호 보호)
                d[k] = before[k]
            self.log("AI 교정 창이 열려 있는 동안에는 줄 추가·삭제·나누기·합치기를 할 수 없습니다. 교정 창을 닫은 뒤 하세요.")
            QMessageBox.information(QApplication.activeWindow() or self, "줄 수 바꾸기",
                                    "AI 교정 창이 열려 있는 동안에는 줄을 추가·삭제·나누기·합치기 할 수 없습니다.\n"
                                    "(교정 제안의 줄 번호가 어긋나기 때문입니다.) 교정 창을 닫은 뒤 하세요.\n\n"
                                    "글자·시작·끝 시간 고치기는 그대로 할 수 있습니다.")
            return False
        after = edit.snap(d)
        if after == before:
            return False
        self.stack_for(self.cur).push(edit.Snap(self, self.cur, before, after, text, row))
        return True

    def after_edit(self, path: str, row: int = -1):
        """편집·되돌리기·다시 실행 뒤 화면과 저장을 맞춘다(Snap 이 부름)."""
        self.mark_dirty(path)
        self.mark_file(path)
        if path == self.cur:
            QTimer.singleShot(0, lambda: self.fill_table(keep_row=row if row >= 0 else None))

    def lbl_corr_note(self, add: int, upd: int):
        self.log(f"번역을 고친 줄을 수정 데이터에 기록했습니다(새로 {add}, 바뀜 {upd}) — 도구 → 내 수정 데이터")

    def open_train(self):
        from .train_ui import TrainDialog
        TrainDialog(self).exec()

    def open_corrections(self):
        from .corrections_ui import CorrectionsDialog
        CorrectionsDialog(self).exec()

    def mark_dirty(self, path: str):
        self.dirty.add(path)
        self.save_timer.start(800)

    def flush_saves(self):
        for p in list(self.dirty):
            saved = True
            if p in self.files:
                try:
                    edit.save_project(PROJ, p, self.files[p])
                except OSError as e:
                    self.log(f"자동 저장 실패: {e}")
                    saved = False                             # 목록에 남겨 다음 저장 때 다시 시도
                d = self.files[p]
                try:                                          # AI 번역을 고친 줄 → 사용자 수정 데이터(학습용)
                    add, upd, _gone = corrections.record(Path(p).name, d["segments"], d.get("lang") or "", d.get("tgt") or "")
                    if add or upd:
                        self.lbl_corr_note(add, upd)
                except OSError as e:
                    self.log(f"수정 데이터 저장 실패: {e}")
            if saved:
                self.dirty.discard(p)

    def on_edit(self, it: QTableWidgetItem):
        if self.filling or not self.cur:
            return
        r, c, v = it.row(), it.column(), it.text()
        notes: list[str] = []
        self.forget_row(r)                              # 표 칸이 자료와 달라졌음: 실패·무변경이면 다시 그려 되돌림

        def fn(segs, _d):
            s = segs[r]
            if c in (C_ST, C_EN):
                t = round(parse_ts(v), 3)
                edit.fit_timing(segs, r, t if c == C_ST else s["start"], t if c == C_EN else s["end"], notes)
            elif c == C_SPK:
                s["spk"] = v.strip().upper()[:3]
            elif c == C_TXT:
                s["text"] = subtitle.tidy(v)
            elif c == C_TR:
                s["tr"] = subtitle.tidy(v)
                s["tr_flag"] = ""
            else:
                return
            s["edited"] = True
        name = {C_ST: "시작 시각", C_EN: "끝 시각", C_SPK: "화자", C_TXT: "원문", C_TR: "번역"}.get(c, "")
        try:
            if not self.apply(fn, f"{r + 1}번 {name} 고침", r):
                QTimer.singleShot(0, lambda: self.fill_table(keep_row=r))     # 바뀐 게 없거나 실패: 표를 원래 값으로
            else:
                self.fit_log(notes)
        except ValueError:
            self.log(f"시각 형식이 맞지 않습니다: {v} (예: 00:01:02.500)")
            QTimer.singleShot(0, lambda: self.fill_table(keep_row=r))

    def on_row_click(self, r: int, c: int):
        segs = self.segs()
        if 0 <= r < len(segs):
            self.wave.tl.set_row(r)
            self.player.seek_to(segs[r]["start"], play=c in (C_NUM, C_ST, C_EN, C_FLAG))   # 글자 칸은 두 번 눌러 고치므로 바로 재생하지 않음

    def select_only(self, r: int):
        """그 한 줄만 고른다. QTableView.selectRow 는 그 순간 눌린 Ctrl·Shift 에 따라 더하거나 빼므로 쓰지 않는다."""
        m = self.table.model()
        self.table.selectionModel().setCurrentIndex(m.index(r, 0), QItemSelectionModel.NoUpdate)
        self.table.selectionModel().select(QItemSelection(m.index(r, 0), m.index(r, m.columnCount() - 1)),
                                           QItemSelectionModel.ClearAndSelect)

    def select_row(self, r: int, seek: bool = True):
        if 0 <= r < self.table.rowCount():
            self.select_only(r)
            self.table.scrollToItem(self.table.item(r, 0), QAbstractItemView.PositionAtCenter)
            self.wave.tl.set_row(r)
            if seek:
                self.player.seek_to(self.segs()[r]["start"], play=False)

    def on_play_row(self, r: int):
        d = self.table.itemDelegate()
        if isinstance(d, MultiLineDelegate) and d.play_row != r:
            d.play_row = r                                  # 재생 위치 줄 표시는 편집 중에도 따라간다(선택은 그대로)
            self.table.viewport().update()
        if r >= 0 and r < self.table.rowCount() and self.table.state() != QAbstractItemView.EditingState and not self.edp.has_focus():
            self.select_only(r)
            self.table.scrollToItem(self.table.item(r, 0), QAbstractItemView.PositionAtCenter)
            self.wave.tl.sel_row = r

    def set_time(self, r: int, col: int, t: float):
        """플레이어 메뉴 ‘지금 위치를 시작/끝으로’: 싱크가 어긋난 줄을 손으로 맞춤."""
        notes: list[str] = []

        def fn(segs, _d):
            s = segs[r]
            st, en = (round(t, 3), s["end"]) if col == 1 else (s["start"], round(t, 3))
            if col == 1 and en <= st:
                en = round(st + 0.5, 3)
            edit.fit_timing(segs, r, st, en, notes)
        if 0 <= r < len(self.segs()) and self.apply(fn, f"{r + 1}번 {'시작' if col == 1 else '끝'} 시각", r):
            self.fit_log(notes)
            self.log(f"{r + 1}번 줄 {'시작' if col == 1 else '끝'}을 {ts(t)} 로 고쳤습니다.")

    def on_timing_preview(self, r: int, a: float, b: float):
        """타임라인에서 끄는 동안 표의 시작·끝 칸을 실시간으로 보여 준다(자료는 놓을 때 한 번 바뀜 → 되돌리기 1단계)."""
        if not (0 <= r < self.table.rowCount()):
            return
        self.forget_row(r)                              # 놓았는데 바뀐 게 없으면 다음 fill_table 이 원래 값으로 되돌리게
        self.filling = True
        try:
            for c, v in ((C_ST, a), (C_EN, b)):
                it = self.table.item(r, c)
                if it:
                    it.setText(ts(v))
        finally:
            self.filling = False

    def wave_seek(self, t: float):
        self.seek_want = t
        if not self.scrub_on:
            self.player.seek_to(t, play=False)             # 클릭 한 번 등은 바로
        elif not self.seek_timer.isActive():               # 보낸 요청의 화면을 기다리는 중이 아니면 바로
            self.seek_next()

    def seek_next(self):
        if self.seek_want == self.seek_sent:
            self.seek_timer.stop()
            return
        self.seek_sent = self.seek_want
        self.player.seek_to(self.seek_want, play=False)
        self.seek_timer.start()

    def on_scrub(self, on: bool):
        """파형을 끄는 동안은 재생을 잠시 멈춰 영상·위치선이 마우스와 같이 움직이게 하고, 놓으면 재생 중이었을 때만 이어 재생."""
        mp = self.player.mp
        self.scrub_on = on
        self.seek_sent = None
        if not on:
            self.seek_timer.stop()
            self.player.seek_to(self.seek_want, play=False)  # 놓은 자리로 정확히 한 번 더
        if on:
            self.scrub_resume = mp.playbackState() == type(mp).PlaybackState.PlayingState
            if self.scrub_resume:
                mp.pause()
        elif getattr(self, "scrub_resume", False):
            self.scrub_resume = False
            mp.play()

    def on_timeline_timing(self, r: int, a: float, b: float):
        notes: list[str] = []
        if self.apply(lambda segs, _d: edit.fit_timing(segs, r, a, b, notes), f"{r + 1}번 시간 옮김", r):
            self.fit_log(notes)

    def type_new_row(self, i: int):
        """새로 넣은 줄의 글자 칸을 바로 입력 상태로 연다(번역이 있는 파일이면 번역 칸, 아니면 원문 칸)."""
        def go():
            if not (0 <= i < self.table.rowCount()):
                return
            col = C_TR if any((s.get("tr") or "").strip() for s in self.segs()) else C_TXT
            self.select_row(i, seek=False)
            it = self.table.item(i, col)
            if it:
                self.table.setCurrentItem(it)
                self.table.scrollToItem(it, QAbstractItemView.PositionAtCenter)
                self.table.editItem(it)
            self.log(f"{i + 1}번 새 자막({ts(self.segs()[i]['start'])} ~ {ts(self.segs()[i]['end'])}): 바로 입력하세요. "
                     "Ctrl+Enter 또는 다른 곳을 누르면 확정, Ctrl+Z 로 줄 추가 되돌리기")
        QTimer.singleShot(0, go)

    def fit_log(self, notes: list[str]):
        """겹치지 않게 자동으로 맞춘 내용을 알린다(edit.fit_timing)."""
        if notes:
            self.log("겹치지 않게 맞춤: " + " · ".join(notes))

    def sel_rows(self) -> list[int]:
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def eventFilter(self, obj, e):
        """표: 편집 중이 아닐 때 Space = 재생/멈춤, Delete = 줄 삭제, Insert = 아래에 줄 추가."""
        if obj is self.table and e.type() == QEvent.KeyPress and self.table.state() != QAbstractItemView.EditingState:
            k = e.key()
            if k == Qt.Key_Space and not e.modifiers():
                self.player.toggle()
                return True
            if k == Qt.Key_Delete and self.sel_rows():
                self.delete_rows()
                return True
            if k == Qt.Key_Insert:
                self.insert_row(1)
                return True
        return super().eventFilter(obj, e)

    # ---------- 줄 추가·삭제·나누기·합치기·화자 ----------
    def row_menu(self, pos):
        if not self.cur or self.proc:
            return
        rows = self.sel_rows()
        r = rows[0] if rows else -1
        m = QMenu(self)
        m.addAction("위에 새 줄 추가", lambda: self.insert_row(0)).setEnabled(r >= 0)
        m.addAction("아래에 새 줄 추가   (Insert)", lambda: self.insert_row(1))
        m.addAction(f"선택한 {len(rows)}줄 삭제   (Delete)", self.delete_rows).setEnabled(bool(rows))
        m.addSeparator()
        m.addAction("재생 위치에서 둘로 나누기", lambda: self.split_row(True)).setEnabled(r >= 0)
        m.addAction("편집 영역 커서 위치에서 둘로 나누기   (Ctrl+Alt+V)", self.split_cursor).setEnabled(r >= 0)
        m.addAction("가운데에서 둘로 나누기", lambda: self.split_row(False)).setEnabled(r >= 0)
        m.addAction("선택한 줄 합치기" if len(rows) > 1 else "다음 줄과 합치기", self.merge_rows).setEnabled(r >= 0 and r + 1 < len(self.segs()) or len(rows) > 1)
        m.addSeparator()
        sm = m.addMenu("화자 지정")
        for k in ("A", "B", "C", "D", ""):
            sm.addAction(k or "모름(지움)", lambda x=k: self.set_speaker(x)).setEnabled(bool(rows))
        m.addSeparator()
        m.addAction("이 줄 반복 재생   (Ctrl+L)", self.loop_row).setEnabled(r >= 0)
        m.addAction("반복 재생 끄기", self.loop_off).setEnabled(self.player.loop is not None)
        m.addAction("선택한 줄 시간 이동…", lambda: self.shift_dialog(True)).setEnabled(bool(rows))
        a = m.addAction(f"선택한 {len(rows)}줄 싱크 보정…", lambda: self.start_sync(rows))
        a.setEnabled(bool(rows))
        a.setToolTip("고른 줄의 원문을 원본 음성에 다시 맞춰 시작·끝 제안을 보여 줍니다. 확인 후 적용(글자는 그대로).")
        m.addAction("원본 음성 시각으로 되돌리기", lambda: self.restore_orig(True)).setEnabled(bool(rows))
        m.addSeparator()
        a = m.addAction(f"선택한 {len(rows)}줄만 번역   (Ctrl+Shift+T)", self.translate_sel)
        a.setEnabled(bool(rows))
        a.setToolTip("고른 줄만 다시 번역합니다. 나머지 줄의 번역과 직접 고친 내용은 그대로 둡니다.\n"
                     "한 문장이 여러 줄로 나뉘어 있으면 그 문장의 다른 줄도 함께 번역됩니다.")
        m.setToolTipsVisible(True)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def start_sync(self, rows: list[int] | None):
        """싱크 보정: 줄마다 원문을 원본 음성에 강제 정렬해 시각 제안을 받는다(작업 프로세스). 결과 창에서 고른 것만 적용."""
        if self.proc or not self.cur:
            return
        p, segs = self.cur, self.segs()
        if is_sub(p):
            QMessageBox.information(self, "싱크 보정", "싱크 보정은 영상·음성 파일이 있어야 합니다(자막 파일만 연 상태).\n"
                                    "같은 영상 파일을 열고 ‘도구 → 자막 불러오기’로 자막을 넣은 뒤 하세요.")
            return
        rows = sorted(rows) if rows else list(range(len(segs)))
        if not any((segs[r].get("text") or "").strip() for r in rows):
            QMessageBox.information(self, "싱크 보정", "원문이 있는 줄이 없습니다. 싱크 보정은 원문(받아 적은 글)을 음성에 맞춥니다.")
            return
        lang = self.cb_src.currentData() or self.files[p].get("lang") or ""
        self.sync_lang = lang
        self.sync_res = None
        job = {"mode": "sync", "input": p, "segments": segs, "rows": rows, "src": lang, "device": self.cb_dev.currentData(),
               "aligner_key": self.settings.value("sync/aligner", ""), "split": bool(self.files[p].get("tgt")),
               "split_model": self.refine_key(), "work": str(paths.CACHE / "work"),
               "stop_file": str(paths.CACHE / "job.stop"), "pause_file": str(paths.CACHE / "job.pause")}
        self.queue = []
        self.run_job(job)

    def open_sync(self, res: dict, rows: list[int]):
        from .sync_ui import SyncDialog
        self.sync_lang = self.sync_lang if getattr(self, "sync_lang", "") else (self.files[self.cur].get("lang") or "")
        SyncDialog(self, res, rows).exec()

    def restore_orig(self, selected: bool):
        """원본 음성 시각(인식 직후 또는 첫 싱크 보정 전)으로 되돌림. 글자는 그대로, Ctrl+Z 가능."""
        segs = self.segs()
        rows = [r for r in (self.sel_rows() if selected else range(len(segs))) if segs[r].get("orig")]
        rows = [r for r in rows if [segs[r]["start"], segs[r]["end"]] != segs[r]["orig"]]
        if not rows:
            self.log("원본 시각과 다른 줄이 없습니다(또는 원본 시각 기록이 없는 줄 — 자막을 불러온 뒤 싱크 보정 전).")
            return
        notes: list = []

        def fn(sg, _d):
            for r in sorted(rows, reverse=True):
                edit.fit_timing(sg, r, *sg[r]["orig"], notes)
        if self.apply(fn, f"원본 시각으로 되돌림 ({len(rows)}줄)", rows[0]):
            self.fit_log(notes)
            self.log(f"{len(rows)}줄을 원본 음성 시각으로 되돌렸습니다.")

    def translate_sel(self):
        """고른 줄만 번역(선택 구간 번역). 모델·번역 방식은 메인 화면 설정을 그대로 쓴다."""
        rows = self.sel_rows()
        if not rows:
            QMessageBox.information(self, "선택 구간 번역", "표에서 번역할 줄을 먼저 고르세요(Shift·Ctrl 로 여러 줄).")
            return
        self.start("mt", only=rows)

    def insert_row(self, below: int):
        rows = self.sel_rows()
        at = (rows[-1] + below) if rows else len(self.segs())
        res = {}
        if self.apply(lambda segs, _d: res.setdefault("i", edit.insert_at(segs, at)), f"{at + 1}번에 줄 추가", at):
            QTimer.singleShot(0, lambda: (self.select_row(res["i"]), self.table.editItem(self.table.item(res["i"], C_TR if self.files[self.cur].get("tgt") else C_TXT))))

    def delete_rows(self):
        rows = self.sel_rows()
        if not rows:
            return

        def fn(segs, _d):
            for r in reversed(rows):
                del segs[r]
        self.apply(fn, f"{len(rows)}줄 삭제", min(rows[0], len(self.segs()) - len(rows) - 1))

    def delete_from_wave(self, r: int):
        """파형에서 고른 자막 삭제: 표에서 고른 줄들 안에 있으면 그대로, 아니면 그 줄만 골라 표의 삭제와 같은 경로로."""
        if not self.cur or self.proc or not 0 <= r < len(self.segs()):
            return
        if r not in self.sel_rows():
            self.select_only(r)
        self.delete_rows()

    def split_row(self, at_play: bool):
        rows = self.sel_rows()
        if not rows:
            return
        r = rows[0]
        t = self.player.mp.position() / 1000 if at_play else None
        self.apply(lambda segs, _d: edit.split_seg(segs, r, t=t), f"{r + 1}번 나누기", r)

    def merge_rows(self):
        rows = self.sel_rows()
        if not rows:
            return
        a, b = (rows[0], rows[-1]) if len(rows) > 1 else (rows[0], rows[0] + 1)
        if b < len(self.segs()):
            self.apply(lambda segs, _d: edit.merge_segs(segs, a, b), f"{a + 1}~{b + 1}번 합치기", a)

    def set_speaker(self, k: str):
        rows = self.sel_rows()

        def fn(segs, _d):
            for r in rows:
                segs[r]["spk"] = k
        self.apply(fn, f"화자 {k or '모름'} 지정", rows[0] if rows else -1)

    # ---------- 이동·반복 ----------
    def step_row(self, d: int):
        """Alt+↑/↓: 표·편집 영역에서 고치던 글자를 먼저 확정하고 앞/다음 줄로."""
        if self.flush_edits():
            QTimer.singleShot(0, lambda: self.step_row(d))       # 확정 뒤의 표 갱신(singleShot)이 끝난 다음 이동
            return
        segs = self.segs()
        if segs:
            rows = self.sel_rows()
            cur = rows[0] if rows else edit.at_time(segs, self.player.mp.position() / 1000)
            self.select_row(min(max(cur + d, 0), len(segs) - 1))

    # ---------- 편집 영역·타이밍 키(Subtitle Edit 방식) ----------
    def flush_edits(self) -> bool:
        """표 안 편집기와 편집 영역에서 고치던 글자를 확정한다. 확정한 게 있으면 True."""
        did = False
        if self.table.state() == QAbstractItemView.EditingState:
            w = QApplication.focusWidget()
            if w is not None and self.table.isAncestorOf(w):
                d = self.table.itemDelegate()
                d.commitData.emit(w)
                d.closeEditor.emit(w)
                did = True
        if self.edp.dirty():
            did = self.commit_panel() or did
        return did

    def load_panel(self):
        """고른 줄이 바뀌면 편집 영역에 보여 준다. 입력 중이던 글자는 다른 줄로 가기 전에 확정한다."""
        if not hasattr(self, "edp"):
            return
        rows = self.sel_rows()
        r = rows[0] if rows else -1
        if self.edp.dirty():
            if self.edp.row == r:
                return                                  # 같은 줄: 입력 중인 글자를 덮어쓰지 않음
            self.commit_panel()
        segs = self.segs()
        self.edp.load(r, segs[r] if 0 <= r < len(segs) else None)

    def commit_panel(self) -> bool:
        """편집 영역의 값을 자료와 비교해 바뀐 것만 한 번에 반영(되돌리기 1단계).
        선택은 건드리지 않는다(row=-1): 다른 줄을 눌러 확정될 때 선택이 원래 줄로 되돌아가지 않게."""
        r, segs = self.edp.row, self.segs()
        if not (0 <= r < len(segs)) or not self.cur:
            return False
        v, s = self.edp.values(), segs[r]
        try:
            st, en = round(parse_ts(v["start"]), 3), round(parse_ts(v["end"]), 3)
        except ValueError:
            self.log(f"시각 형식이 맞지 않습니다: {v['start']} / {v['end']} (예: 00:01:02.500)")
            self.edp.load(r, s)
            return False
        txt, tr = subtitle.tidy(v["text"]), subtitle.tidy(v["tr"])
        if (st, en, txt, tr) == (round(s["start"], 3), round(s["end"], 3), s.get("text") or "", s.get("tr") or ""):
            self.edp.load(r, s)
            return False

        notes: list[str] = []

        def fn(sg, _d):
            x = sg[r]
            if tr != (x.get("tr") or ""):
                x["tr_flag"] = ""
            x.update(text=txt, tr=tr, edited=True)
            if (st, en) != (round(x["start"], 3), round(x["end"], 3)):
                edit.fit_timing(sg, r, st, en, notes)
        ok = self.apply(fn, f"{r + 1}번 편집 영역에서 고침")
        if ok:
            self.fit_log(notes)
        segs = self.segs()
        if 0 <= r < len(segs):
            self.edp.load(r, segs[r])
        return ok

    def nudge_time(self, key: str, ms: int):
        self.commit_panel()
        r, segs = self.edp.row, self.segs()
        if not (0 <= r < len(segs)):
            return

        notes: list[str] = []

        def fn(sg, _d):
            x = sg[r]
            v = round(max(0.0, x[key] + ms / 1000), 3)
            edit.fit_timing(sg, r, v if key == "start" else x["start"], v if key == "end" else x["end"], notes)
        if self.apply(fn, f"{r + 1}번 {'시작' if key == 'start' else '끝'} {ms:+d}ms"):
            self.fit_log(notes)
        segs = self.segs()
        self.edp.load(r, segs[r])

    def split_cursor(self):
        """커서 위치에서 나누기(Ctrl+Alt+V): 표 안 편집기면 그 칸의 커서, 아니면 편집 영역의 마지막 커서."""
        w = QApplication.focusWidget()
        if isinstance(w, LineEditor) and self.table.state() == QAbstractItemView.EditingState:
            r, col, pos = self.table.currentRow(), self.table.currentColumn(), w.textCursor().position()
            tp, rp = (pos, None) if col == C_TXT else (None, pos)
            self.flush_edits()
        else:
            tp, rp = self.edp.cursor()
            self.commit_panel()
            r = self.edp.row
        segs = self.segs()
        if not (0 <= r < len(segs)):
            return
        t = self.player.mp.position() / 1000
        t = t if segs[r]["start"] < t < segs[r]["end"] else None
        if self.apply(lambda sg, _d: edit.split_seg(sg, r, tp, rp, t), f"{r + 1}번 커서에서 나누기", r):
            self.log(f"{r + 1}번 줄을 " + ("재생 위치" if t is not None else "글자 비율") + " 시각에서 나눴습니다.")

    def target_row(self) -> int:
        rows = self.sel_rows()
        if rows:
            return rows[0]
        return self.player.find(self.player.mp.position() / 1000, nearest=True)

    def mark_sel(self, start: bool):
        """F11/F12 · Ctrl+[ / ]: 지금 재생 위치를 고른 줄의 시작/끝으로(고른 줄이 없으면 재생 중인 줄)."""
        self.flush_edits()
        r = self.target_row()
        if 0 <= r < len(self.segs()):
            self.set_time(r, 1 if start else 2, self.player.mp.position() / 1000)

    def mark_end_next(self):
        """F10: 지금 위치를 고른 줄의 끝으로 하고 다음 줄로(재생은 그대로)."""
        self.flush_edits()
        r = self.target_row()
        if 0 <= r < len(self.segs()):
            self.set_time(r, 2, self.player.mp.position() / 1000)
            if r + 1 < len(self.segs()):
                QTimer.singleShot(0, lambda: self.select_row(r + 1, seek=False))

    def mark_start_shift(self):
        """F9: 지금 위치를 고른 줄의 시작으로 하고, 그 뒤 줄 전부를 같은 만큼 옮긴다(한 지점부터 밀린 싱크 고치기)."""
        self.flush_edits()
        r, segs = self.target_row(), self.segs()
        if not (0 <= r < len(segs)):
            return
        dt = round(self.player.mp.position() / 1000 - segs[r]["start"], 3)
        notes: list[str] = []
        if dt and self.apply(lambda sg, _d: edit.shift_fit(sg, list(range(r, len(sg))), dt, notes), f"{r + 1}번부터 {dt * 1000:+.0f}ms 이동", r):
            self.fit_log(notes)
            self.log(f"{r + 1}번부터 끝까지 {dt * 1000:+.0f}ms 옮겼습니다.")

    def play_sel(self):
        r = self.target_row()
        if 0 <= r < len(self.segs()):
            self.player.seek_to(self.segs()[r]["start"], play=True)

    def next_issue(self, d: int):
        """F8 / Shift+F8: 자막 기준 검사에 걸린 다음/앞 줄로."""
        segs = self.segs()
        bad = sorted({i for i, _ in edit.check(segs)})
        if not bad:
            self.log("자막 기준에 걸린 줄이 없습니다.")
            return
        rows = self.sel_rows()
        cur = rows[0] if rows else -1
        nxt = [i for i in bad if i > cur] if d > 0 else [i for i in bad if i < cur][::-1]
        self.select_row((nxt or (bad if d > 0 else bad[::-1]))[0])

    def step_frame(self, d: int):
        """, / . : 한 프레임 앞/뒤(재생 중이면 멈춤). 프레임 수는 영상 정보에서, 없으면 30fps."""
        mp = self.player.mp
        if not self.player.path:
            return
        if mp.playbackState() == type(mp).PlaybackState.PlayingState:
            mp.pause()
        fps = self.player.fps()
        mp.setPosition(max(0, round(mp.position() + d * 1000 / fps)))

    def tick_playhead(self):
        """재생 중 위치선 보간: 위치 알림(10fps 영상이면 100ms 간격) 사이를 16ms 마다 채워 부드럽게."""
        mp = self.player.mp
        if mp.playbackState() != type(mp).PlaybackState.PlayingState:
            self.ph_timer.stop()
            return
        base_ms, base_t = self.ph_base
        t = base_ms / 1000 + min(time.monotonic() - base_t, 0.25) * mp.playbackRate()
        shown = self.ph_shown
        if shown - 0.15 < t < shown:
            t = shown                                   # 위치 알림이 약간 늦게 와도 위치선이 뒤로 떨리지 않게
        self.ph_shown = t
        self.wave.tl.set_pos(t, mp.duration() / 1000)

    def on_pos_base(self, ms: int):
        self.ph_base = (ms, time.monotonic())
        if self.scrub_on:
            return                                      # 끄는 동안 위치선은 마우스만 따른다(늦게 온 위치 알림이 되돌리지 않게)
        mp = self.player.mp
        playing = mp.playbackState() == type(mp).PlaybackState.PlayingState
        if not (playing and self.ph_shown - 0.15 < ms / 1000 < self.ph_shown):
            self.ph_shown = ms / 1000                   # 멈춤·탐색은 바로 그 위치로
            self.wave.tl.set_pos(ms / 1000, mp.duration() / 1000)
        if mp.playbackState() == type(mp).PlaybackState.PlayingState and not self.ph_timer.isActive():
            self.ph_timer.start()

    def loop_row(self):
        rows = self.sel_rows()
        if self.range[0] >= 0:
            a, b = self.range
        elif rows:
            a, b = self.segs()[rows[0]]["start"], self.segs()[rows[-1]]["end"]
        else:
            return
        self.player.loop = (a, b)
        self.player.seek_to(a)
        self.log(f"반복 재생: {ts(a)} ~ {ts(b)} (Ctrl+L 다시 누르거나 메뉴에서 끄기)")

    def loop_off(self):
        self.player.loop = None
        self.log("반복 재생을 껐습니다.")

    def on_range(self, a: float, b: float):
        self.range = (a, b)

    # ---------- 시각 이동·검색·바꾸기 ----------
    def _edit_bar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(4)
        self.ed_time = QLineEdit()
        self.ed_time.setPlaceholderText("00:00:00.000 또는 #번호")
        self.ed_time.setFixedWidth(168)
        self.ed_time.setToolTip("<b>시각으로 이동</b> (Ctrl+G)<br>시:분:초.밀리초 를 넣고 Enter. 그 시각의 자막 줄이 선택되고 영상도 그리로 갑니다.<br>"
                                "예) 1:02:03.500 · 12:30 · 75.2 · #120(120번 줄)")
        self.ed_time.returnPressed.connect(self.goto_time)
        row.addWidget(self.ed_time)
        self.ed_find = QLineEdit()
        self.ed_find.setPlaceholderText("검색어(단어·문장)")
        self.ed_find.setToolTip("<b>찾기</b> (Ctrl+F)<br>Enter 또는 F3 = 다음, Shift+F3 = 이전. 찾은 줄은 아래 목록에 원문 | 번역으로 모두 나옵니다.")
        self.ed_find.returnPressed.connect(self.run_find)
        self.ed_find.textChanged.connect(lambda _t: setattr(self, "hits", []))
        row.addWidget(self.ed_find, 1)
        self.cb_where = QComboBox()
        for t, k in (("원문+번역", "both"), ("원문", "text"), ("번역", "tr")):
            self.cb_where.addItem(t, k)
        self.cb_where.setToolTip("어디에서 찾을지")
        self.cb_where.currentIndexChanged.connect(lambda _i: setattr(self, "hits", []))
        row.addWidget(self.cb_where)
        self.ck_case = QCheckBox("Aa")
        self.ck_case.setToolTip("대소문자 구분")
        self.ck_whole = QCheckBox("낱말")
        self.ck_whole.setToolTip("낱말 전체가 같을 때만(부분 일치 끔). 예) ‘the’ 가 ‘there’ 에 걸리지 않음")
        for ck in (self.ck_case, self.ck_whole):
            ck.toggled.connect(lambda _c: setattr(self, "hits", []))
            row.addWidget(ck)

        def tb(text, tip, fn):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            if fn:
                b.clicked.connect(fn)
            row.addWidget(b)
            return b
        tb("◀", "이전 결과 (Shift+F3)", lambda: self.next_hit(-1))
        tb("▶", "다음 결과 (F3)", lambda: self.next_hit(1))
        tb("바꾸기…", "<b>찾아 바꾸기</b> (Ctrl+H)<br>지금 검색어를 다른 말로 바꿉니다(원문·번역 고른 곳만). 되돌리기로 한 번에 되돌릴 수 있습니다.", self.replace_dialog)
        self.b_undo, self.b_redo = QToolButton(), QToolButton()        # 위 정보 줄 오른쪽에 붙임
        self.b_undo.setText("↶ 되돌리기")
        self.b_redo.setText("↷ 다시 실행")
        self.b_undo.clicked.connect(self.undo.undo)
        self.b_redo.clicked.connect(self.undo.redo)
        self.b_undo.setEnabled(False)
        self.b_redo.setEnabled(False)
        self.undo.canUndoChanged.connect(lambda ok: self.b_undo.setEnabled(ok and not self.proc))
        self.undo.canRedoChanged.connect(lambda ok: self.b_redo.setEnabled(ok and not self.proc))
        self.b_tools = QToolButton()
        self.b_tools.setText("도구 ▾")
        self.b_tools.setToolTip( "<b>자막 도구</b><br>자막 기준 검사, 시간 일괄 이동, 간격 정리, 자막 불러오기, AI 문맥 교정, 소리 편집 내보내기")
        m = QMenu(self)
        m.addAction("자막 기준 검사(겹침·길이·줄 길이·읽기 속도)", self.run_check)
        m.addAction("전체 시간 이동…", lambda: self.shift_dialog(False))
        m.addAction("선택한 줄 시간 이동…", lambda: self.shift_dialog(True))
        m.addAction("겹침·좁은 간격 정리(최소 간격 2프레임)", self.fix_gaps)
        m.addSeparator()
        m.addAction("싱크 보정 — 전체 (원본 음성에 맞춤)…", lambda: self.start_sync(None))
        m.addAction("싱크 보정 — 선택한 줄…   Ctrl+Shift+Y (안 고르면 전체)", lambda: self.start_sync(self.sel_rows() or None))
        m.addAction("원본 음성 시각으로 되돌리기 — 전체", lambda: self.restore_orig(False))
        m.addAction("원본 음성 시각으로 되돌리기 — 선택한 줄", lambda: self.restore_orig(True))
        m.addSeparator()
        m.addAction("자막 불러오기 → 원문(SRT/VTT)…", lambda: self.import_subs("text"))
        m.addAction("자막 불러오기 → 번역(시간 맞춰 채움)…", lambda: self.import_subs("tr"))
        m.addSeparator()
        m.addAction("AI 문맥 교정 — 전체…", lambda: self.open_review(False))
        m.addAction("AI 문맥 교정 — 선택한 줄…", lambda: self.open_review(True))
        m.addAction("내 수정 데이터(번역 맞춤 학습용)…", self.open_corrections)
        m.addAction("번역 맞춤 학습(LoRA)…", self.open_train)
        m.addSeparator()
        m.addAction("소리 편집 반영한 오디오 내보내기(WAV)…", self.export_audio)
        m.addAction("소리 편집 반영한 새 영상 만들기…", lambda: self.export_video(False))
        m.addAction("다른 오디오 파일로 소리 바꾼 새 영상 만들기…", lambda: self.export_video(True))
        m.addAction("소리 편집 모두 지우기", lambda: self.apply(lambda _s, d: d.__setitem__("audio_ops", []), "소리 편집 모두 지움"))
        self.b_tools.setMenu(m)
        self.b_tools.setPopupMode(QToolButton.InstantPopup)
        return row

    def focus_search(self):
        self.ed_find.setFocus()
        self.ed_find.selectAll()

    def focus_time(self):
        self.ed_time.setText(ts(self.player.mp.position() / 1000))
        self.ed_time.setFocus()
        self.ed_time.selectAll()

    def goto_time(self):
        txt = self.ed_time.text().strip()
        segs = self.segs()
        try:
            if txt.startswith("#"):
                r = int(txt[1:]) - 1
                if not 0 <= r < len(segs):
                    raise ValueError
                self.select_row(r)
                return
            t = parse_ts(txt)
        except ValueError:
            self.log(f"시각 형식이 맞지 않습니다: {txt} (예: 1:02:03.500 · 12:30 · #120)")
            return
        self.player.seek_to(t, play=False)
        self.wave.tl.set_pos(t, self.player.mp.duration() / 1000)
        if segs:
            r = edit.at_time(segs, t)
            self.select_only(r)
            self.table.scrollToItem(self.table.item(r, 0), QAbstractItemView.PositionAtCenter)
            self.wave.tl.set_row(r)

    def run_find(self):
        if not self.hits:
            q = self.ed_find.text()
            try:
                self.hits = edit.find(self.segs(), q, self.cb_where.currentData(), self.ck_case.isChecked(), self.ck_whole.isChecked())
            except Exception:  # noqa: BLE001
                self.hits = []
            self.show_results([(r, "") for r in self.hits], f"‘{q}’ {len(self.hits)}개 찾음" if q else "")
            self.hit_i = -1
            if not self.hits:
                return                                       # 0개면 끝(next_hit ↔ run_find 가 서로 부르며 멈추던 문제)
        self.next_hit(1)

    def next_hit(self, d: int):
        if not self.hits:
            if self.ed_find.text():
                self.run_find()
            return
        self.hit_i = (getattr(self, "hit_i", -1) + d) % len(self.hits)
        self.results.blockSignals(True)
        self.results.setCurrentRow(self.hit_i + 1)
        self.results.blockSignals(False)
        self.select_row(self.hits[self.hit_i])

    def show_results(self, items: list[tuple[int, str]], title: str):
        self.results.blockSignals(True)
        self.results.clear()
        segs = self.segs()
        if title:
            head = QListWidgetItem(title)
            head.setFlags(Qt.NoItemFlags)
            self.results.addItem(head)
        for r, msg in items:
            s = segs[r]
            it = QListWidgetItem(f"#{r + 1}  {ts(s['start'])}  {('[' + msg + ']  ') if msg else ''}"
                                 f"{(s.get('text') or '').replace(chr(10), ' / ')}  |  {(s.get('tr') or '').replace(chr(10), ' / ')}")
            it.setData(Qt.UserRole, r)
            self.results.addItem(it)
        self.results.blockSignals(False)
        self.results.setVisible(bool(items) or bool(title))

    def on_result(self, i: int):
        it = self.results.item(i)
        if it is not None and it.data(Qt.UserRole) is not None:
            r = it.data(Qt.UserRole)
            if r in self.hits:
                self.hit_i = self.hits.index(r)
            self.select_row(r)

    def replace_dialog(self):
        q = self.ed_find.text()
        if not q or not self.cur:
            self.focus_search()
            return
        where = self.cb_where.currentText()
        rep, ok = QInputDialog.getText(self, "찾아 바꾸기", f"‘{q}’ 을(를) 무엇으로 바꿀까요? (대상: {where})")
        if not ok:
            return
        res = {}
        self.apply(lambda segs, _d: res.setdefault("n", edit.replace(segs, q, rep, self.cb_where.currentData(),
                                                                       self.ck_case.isChecked(), self.ck_whole.isChecked())),
                   f"‘{q}’→‘{rep}’ 바꾸기")
        self.hits = []
        self.log(f"{res.get('n', 0)}곳을 바꿨습니다. 되돌리기(Ctrl+Z)로 한 번에 되돌릴 수 있습니다.")

    # ---------- 검사·일괄 조정·불러오기 ----------
    def run_check(self):
        res = edit.check(self.segs())
        self.hits = sorted({r for r, _ in res})
        self.hit_i = -1
        self.show_results(res, f"자막 기준 검사: {len(self.hits)}줄에서 {len(res)}건 (한국어 줄당 16자·2줄·초당 14자·0.83~7초·간격 2프레임)")
        self.log(f"자막 기준 검사: {len(res)}건")

    def shift_dialog(self, selected: bool):
        rows = self.sel_rows() if selected else None
        if selected and not rows:
            return
        ms, ok = QInputDialog.getInt(self, "시간 이동", ("선택한 " + str(len(rows)) + "줄" if selected else "전체 자막") +
                                     "을 몇 ms 옮길까요? (앞당기기는 음수, 예: -500)", 0, -3_600_000, 3_600_000, 100)
        if ok and ms:
            notes: list[str] = []
            if self.apply(lambda segs, _d: edit.shift_fit(segs, rows, ms / 1000, notes), f"시간 {ms:+d}ms 이동", rows[0] if rows else -1):
                self.fit_log(notes)

    def fix_gaps(self):
        res = {}
        self.apply(lambda segs, _d: res.setdefault("n", edit.fix_gaps(segs)), "간격 정리")
        self.log(f"간격 정리: {res.get('n', 0)}줄 고침")

    def import_subs(self, field: str):
        if not self.cur:
            return
        f, _ = QFileDialog.getOpenFileName(self, "자막 불러오기", str(Path(self.cur).parent), "자막 (*.srt *.vtt)")
        if not f:
            return
        try:
            cues = subtitle.parse_srt(Path(f).read_text(encoding="utf-8-sig", errors="replace"))
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "자막 불러오기", f"읽지 못했습니다: {e}")
            return
        if not cues:
            QMessageBox.information(self, "자막 불러오기", "자막 줄을 찾지 못했습니다(SRT/VTT 형식인지 확인).")
            return

        def fn(segs, d):
            if field == "text" or not segs:            # 원문으로: 새 목록(번역칸에 넣을 때 표가 비어 있어도 새로 만듦)
                segs[:] = [{**c, field: c["text"], "text": c["text"] if field == "text" else "", "tr": c["text"] if field == "tr" else "",
                            "uncertain": False, "edited": True} for c in cues]
                return
            for s in segs:                                # 번역으로: 시간이 가장 많이 겹치는 자막 글을 채움
                best, ov = None, 0.0
                for c in cues:
                    o = min(s["end"], c["end"]) - max(s["start"], c["start"])
                    if o > ov:
                        best, ov = c, o
                if best:
                    s["tr"], s["tr_flag"], s["edited"] = best["text"], "", True
        if self.apply(fn, f"자막 불러오기({'원문' if field == 'text' else '번역'})"):
            self.log(f"자막 불러옴: {Path(f).name} ({len(cues)}줄 → {'원문' if field == 'text' else '번역'})")

    def open_review(self, selected: bool):
        """AI 문맥 교정 창(번역문만, 제안을 골라 적용). 원문·시각은 바꾸지 않는다."""
        if not self.cur or not any((s.get("tr") or "").strip() for s in self.segs()):
            QMessageBox.information(self, "AI 문맥 교정", "번역된 자막이 없습니다. 먼저 번역하세요.")
            return
        rows = self.sel_rows() if selected else None
        if selected and not rows:
            QMessageBox.information(self, "AI 문맥 교정", "표에서 교정할 줄을 먼저 고르세요.")
            return
        from .review_ui import ReviewDialog
        ReviewDialog(self, rows).exec()

    # ---------- 소리 편집(비파괴) ----------
    def on_audio_op(self, op: str, a: float, b: float):
        if op == "loop":
            self.player.loop = (a, b)
            self.player.seek_to(a)
            return
        if op == "loop_off":
            self.loop_off()
            return
        if op == "preview":
            self.preview_audio(a, b)
            return
        if op in ("newrow", "newhere"):
            # 고른 구간(newrow) 또는 누른 자리부터 2초(newhere)를 새 줄로 넣고 앞뒤 줄과 겹치지 않게 맞춘 뒤 바로 입력(Subtitle Edit 방식)
            if op == "newhere":
                b = a + 2.0
            res, notes = {}, []

            def fn(segs, _d):
                i = next((k for k, s in enumerate(segs) if s["start"] > a), len(segs))
                segs.insert(i, edit.new_seg(a, b))
                edit.fit_timing(segs, i, a, b, notes)
                res["i"] = i
            if self.apply(fn, "파형에서 새 자막 추가", -1):
                self.fit_log(notes)
                self.type_new_row(res["i"])
            return
        if op == "clear":
            def fn(_s, d):
                d["audio_ops"] = [o for o in d["audio_ops"] if o["end"] <= a or o["start"] >= b]
            self.apply(fn, "고른 구간 소리 편집 지움")
            return
        o = {"op": op, "start": round(a, 3), "end": round(b, 3)}
        if op.startswith("gain"):
            o = {"op": "gain", "start": round(a, 3), "end": round(b, 3), "db": float(op[4:])}
        self.apply(lambda _s, d: d["audio_ops"].append(o), {"gain": "소리 크기", "mute": "무음", "fade_in": "페이드 인", "fade_out": "페이드 아웃"}[o["op"]])

    def preview_audio(self, a: float, b: float):
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        try:
            out = media.render_audio(self.cur, self.files[self.cur].get("audio_ops", []), paths.CACHE / "preview.wav", a, b)
        except RuntimeError as e:
            QMessageBox.warning(self, "미리 듣기", str(e))
            return
        self.player.mp.pause()
        if not hasattr(self, "pv_mp"):
            self.pv_mp, self.pv_ao = QMediaPlayer(self), QAudioOutput(self)
            self.pv_mp.setAudioOutput(self.pv_ao)
        self.pv_ao.setVolume(self.player.ao.volume())
        self.pv_mp.setSource(QUrl())
        self.pv_mp.setSource(QUrl.fromLocalFile(str(out)))
        self.pv_mp.play()
        self.log(f"미리 듣기: {ts(a)} ~ {ts(b)} (소리 편집 반영)")

    def export_audio(self):
        if not self.cur or self.no_media():
            return
        out = self.out_for(self.cur)
        if out is None:
            return
        default = media.free_name(out / f"{Path(self.cur).stem}.edited.wav")
        f, _ = QFileDialog.getSaveFileName(self, "오디오 내보내기", str(default), "WAV (*.wav)")
        if f and not self.is_source(f):
            self._bg(lambda: media.render_audio(self.cur, self.files[self.cur].get("audio_ops", []), media.free_name(Path(f))), "오디오 내보내기")

    def export_video(self, replace: bool):
        if not self.cur or self.no_media():
            return
        new_audio, offset = None, 0.0
        if replace:
            new_audio, _ = QFileDialog.getOpenFileName(self, "넣을 오디오 파일", str(Path(self.cur).parent),
                                                       "오디오 (*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.opus *.mka);;모든 파일 (*.*)")
            if not new_audio:
                return
            ms, ok = QInputDialog.getInt(self, "오디오 시작 위치", "새 오디오를 몇 ms 늦게 시작할까요? (0 = 영상과 같이 시작)", 0, 0, 3_600_000, 100)
            if not ok:
                return
            offset = ms / 1000
        ext = Path(self.cur).suffix.lower() if Path(self.cur).suffix.lower() in (".mp4", ".mkv", ".mov") else ".mkv"
        out = self.out_for(self.cur)
        if out is None:
            return
        default = media.free_name(out / f"{Path(self.cur).stem}.{'newaudio' if replace else 'edited'}{ext}")
        f, _ = QFileDialog.getSaveFileName(self, "새 영상 저장(원본은 그대로)", str(default), f"*{ext}")
        if f and not self.is_source(f):
            src, ops = self.cur, ([] if replace else self.files[self.cur].get("audio_ops", []))
            self._bg(lambda: media.remux_with_audio(src, ops, Path(f), new_audio, offset), "새 영상 만들기")

    def _bg(self, fn, name: str):
        """오래 걸리는 FFmpeg 작업은 따로 돌려 화면이 멈추지 않게."""
        self.log(f"{name} 시작…")
        t = Task(lambda _log, _prog: fn())
        t.done.connect(lambda res, err: self.log(f"{name} 실패: {err}") if err else self.log(f"{name} 완료: {res}"))
        t.done.connect(lambda *_: setattr(self, "_task", None))
        self._task = t
        t.start()

    # ---------- 작업 ----------
    def update_buttons(self):
        busy = self.proc is not None
        has = bool(self.cur) and not is_sub(self.cur)        # 인식은 영상·음성이 있을 때만
        has_segs = bool(self.cur and self.files[self.cur]["segments"])
        self.b_asr.setEnabled(has and not busy)
        self.b_all.setEnabled(has and not busy)
        self.b_mt.setEnabled(has_segs and not busy)
        self.b_queue.setEnabled(bool(self.files) and not busy)
        self.b_cancel.setEnabled(busy)
        self.b_pause.setEnabled(busy)
        self.b_stop.setEnabled(busy)
        self.b_pause.setText("계속" if busy and self.paused else "일시정지")
        self.b_retry.setEnabled(not busy and self.job is not None)
        self.b_save.setEnabled(has_segs and not busy)
        self.flist.setEnabled(not busy)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers if busy else
                                   QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)   # 작업 중에는 결과가 덮어쓰므로 편집 잠금
        self.b_tools.setEnabled(not busy)
        self.b_undo.setEnabled(not busy and self.undo.canUndo())
        self.b_redo.setEnabled(not busy and self.undo.canRedo())

    def build_job(self, mode: str, path: str) -> dict | None:
        asr_key, mt_key = self.cb_asr.currentData(), self.cb_mt.currentData()
        tgt = self.cb_tgt.currentData()
        if mode in ("asr", "all") and not models.installed(asr_key or ""):
            QMessageBox.information(self, "모델 필요", "인식 모델이 설치되어 있지 않습니다. ‘모델’에서 내려받으세요.")
            return None
        if mode in ("asr", "all") and asr_key in model_info.JA_ONLY and self.cb_src.currentData() not in ("", "ja"):
            QMessageBox.information(self, "일본어 전용 모델", f"{self.cb_asr.currentText()} 은(는) 일본어 음성만 인식합니다.\n"
                                    "‘원본 언어’를 ‘일본어’ 또는 ‘자동 감지’로 고르거나, 다른 인식 모델(예: Qwen3-ASR)을 고르세요.")
            return None
        if mode in ("mt", "all") and tgt:
            if not models.installed(mt_key or ""):
                QMessageBox.information(self, "모델 필요", "번역 모델이 설치되어 있지 않습니다. ‘모델’에서 내려받으세요.")
                return None
        if mode == "mt" and not tgt:
            QMessageBox.information(self, "번역할 언어", "‘번역할 언어’를 먼저 고르세요.")
            return None
        if mode in ("asr", "all") and any(s.get("edited") for s in self.files[path]["segments"]):
            if QMessageBox.question(self, "다시 인식", "직접 고친 내용이 있습니다. 다시 인식하면 고친 내용이 사라집니다. 계속할까요?") != QMessageBox.Yes:
                return None
        for k, cb in (("job/src", self.cb_src), ("job/tgt", self.cb_tgt), ("job/device", self.cb_dev), ("job/asr", self.cb_asr), ("job/mt", self.cb_mt)):
            self.settings.setValue(k, cb.currentData())
        self.settings.setValue("job/align", "true" if self.ck_align.isChecked() else "false")
        self.settings.setValue("job/mark", "true" if self.ck_mark.isChecked() else "false")
        self.settings.setValue("job/dialog", "true" if self.ck_dialog.isChecked() else "false")
        self.settings.setValue("job/think", "true" if self.ck_think.isChecked() else "false")
        self.settings.setValue("job/way", self.cb_way.currentData())
        self.settings.setValue("job/refine", "true" if self.ck_refine.isChecked() else "false")
        d = self.files[path]
        segs = d["segments"] if mode == "mt" else []
        if mode == "mt" and is_sub(path) and self.cb_src.currentData():
            segs = [{**x, "lang": self.cb_src.currentData()} for x in segs]   # 자막 파일: 고른 원문 언어가 글자 추정보다 우선
        return {"mode": mode, "input": path, "segments": segs,
                "src": self.cb_src.currentData() or (d["lang"] if mode == "mt" else None), "tgt": tgt or None,
                "asr": models.CATALOG[asr_key]["engine"] if asr_key else "qwen", "asr_key": asr_key, "mt_key": mt_key,
                "aligner": self.ck_align.isChecked() and self.ck_align.isEnabled(), "device": self.cb_dev.currentData(),
                "diarize": self.ck_dialog.isChecked(), "think": self.ck_think.isChecked() and self.ck_think.isEnabled(),
                "way": self.cb_way.currentData(), "refine": self.ck_refine.isChecked(), "refine_key": self.refine_key(),
                "mt_model": str(models.path(mt_key)) if mt_key else "", "work": str(paths.CACHE / "work"),
                "lora": str(lora.active(self.settings, mt_key or "") or ""),
                "mt_opts": prompt_ui.load_opts(), "stop_file": str(paths.CACHE / "job.stop"),
                "pause_file": str(paths.CACHE / "job.pause")}

    def start(self, mode: str, only: list[int] | None = None):
        if self.proc or not self.cur:
            return
        job = self.build_job(mode, self.cur)
        if job:
            if only is not None:
                job["only"] = only
            self.queue = []
            self.run_job(job)

    def start_queue(self):
        if self.proc or not self.files:
            return
        self.queue = list(self.files)
        self.next_in_queue()

    def next_in_queue(self):
        while self.queue:
            p = self.queue.pop(0)
            job = self.build_job("mt" if is_sub(p) else "all", p)   # 자막 파일은 번역만
            if job:
                job["auto_save"] = True
                self.flist.setCurrentRow(list(self.files).index(p))
                self.run_job(job)
                return
        self.log("목록 전체 처리가 끝났습니다.")

    def run_job(self, job: dict):
        self.job = job
        if self.table.state() == QAbstractItemView.EditingState:
            self.table.setFocus()                                   # 고치던 칸을 먼저 확정
        self.job_before = edit.snap(self.files[job["input"]])
        jf = paths.CACHE / "job.json"
        jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        for f in (paths.CACHE / "job.stop", paths.CACHE / "job.pause"):   # 지난 작업의 신호 파일이 남아 있으면 지운다
            f.unlink(missing_ok=True)
        self.paused = False
        self.stopped = False
        self.proc = QProcess(self)
        env = self.proc.processEnvironment()
        env = env.systemEnvironment()
        env.insert("PYTHONUTF8", "1")
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("HF_HUB_OFFLINE", "1")          # 작업 중에는 인터넷을 쓰지 않는다
        env.remove("PYTHONHOME")
        env.remove("PYTHONPATH")
        self.proc.setProcessEnvironment(env)
        self.proc.setWorkingDirectory(str(paths.ROOT))
        self.proc.setProcessChannelMode(QProcess.SeparateChannels)
        self.proc.readyReadStandardOutput.connect(self.on_out)
        self.proc.readyReadStandardError.connect(self.on_err)
        self.proc.finished.connect(self.on_finished)
        self.buf = b""
        self.job_t0 = time.time()
        self.got_result = False
        self.set_stage("start")
        self.log(f"시작: {Path(job['input']).name} ({ {'asr': '인식', 'mt': '번역', 'all': '인식+번역', 'sync': '싱크 보정'}[job['mode']] }"
                 + (f" · 고른 {len(job['only'])}줄만" if job.get("only") is not None else "") + ")")
        py = Path(sys.executable)
        exe = py.with_name("python.exe") if py.with_name("python.exe").exists() else py
        # 콘솔 창 숨김은 따로 지정하지 않는다: PySide6 에는 setCreateProcessArgumentsModifier 가 없고(실행 시 AttributeError, 2026-12-14 확인),
        # Qt 는 콘솔이 없는 부모(pythonw)에서 띄울 때 CREATE_NO_WINDOW 를 스스로 붙인다.
        self.proc.start(str(exe), ["-m", "onmal.worker", str(jf)])
        self.update_buttons()

    def set_stage(self, st: str):
        self.stage, self.stage_t0 = st, time.time()
        self.lbl_stage.setText(STAGE_NAME.get(st, "준비 중") + "…")
        self.bar.setRange(0, 0)                      # 진행률을 모르는 동안은 움직이는 막대
        self.lbl_eta.setText("")
        self.update_chips()

    def on_out(self):
        self.buf += bytes(self.proc.readAllStandardOutput())
        *lines, self.buf = self.buf.split(b"\n")
        for ln in lines:
            try:
                m = json.loads(ln.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            t = m.get("t")
            if t == "stage":
                self.set_stage(m["stage"])
            elif t == "progress":
                if m["stage"] != self.stage:
                    self.set_stage(m["stage"])
                done, total = m["done"], max(m["total"], 1)
                self.bar.setRange(0, 100)
                self.bar.setValue(int(100 * done / total))
                el = time.time() - self.stage_t0
                speed = done / el if el > 0 else 0
                eta = (total - done) / speed if speed > 0 else 0
                unit = "초" if m["stage"] == "asr" and self.job.get("asr") == "whisper" else "개"
                self.lbl_eta.setText(f"{done}/{total}{unit} · {speed:.1f}{unit}/초 · 남은 시간 약 {fmt_dur(eta)} · 경과 {fmt_dur(time.time() - self.job_t0)}")
            elif t == "log":
                self.log(m["msg"])
            elif t == "paused":
                self.lbl_stage.setText("일시정지됨 — ‘계속’을 누르면 이어서 합니다")
                self.bar.setRange(0, 100)
                self.pause_t = time.time()
            elif t == "resumed":
                gap = time.time() - getattr(self, "pause_t", time.time())
                self.stage_t0 += gap                       # 멈춘 시간은 속도·남은 시간 계산에서 뺀다
                self.job_t0 += gap
                self.lbl_stage.setText(STAGE_NAME.get(self.stage, "준비 중") + "…")
            elif t == "stopped":
                self.stopped = True
            elif t == "result" and self.job["mode"] == "sync":     # 싱크 보정은 제안만 받음(자막은 창에서 고른 것만 적용)
                self.got_result = True
                self.sync_res = m.get("sync")
            elif t in ("partial", "result"):
                d = self.files[self.job["input"]]
                d["segments"] = m.get("segments", [])
                d["lang"] = m.get("lang") or d["lang"]
                if t == "result":
                    self.got_result = True
                    if self.job.get("tgt") and self.job["mode"] in ("mt", "all"):
                        d["tgt"] = self.job["tgt"]
                    elif self.job["mode"] == "asr":
                        d["tgt"] = ""
                self.mark_file(self.job["input"])
                if self.job["input"] == self.cur:
                    self.fill_table()
            elif t == "error":
                self.log("오류: " + m.get("msg", ""))
                (paths.LOGS / "last_error.txt").write_text(m.get("trace", ""), encoding="utf-8")
                QMessageBox.warning(self, "작업 실패", m.get("msg", "") + "\n\n자세한 내용: logs/last_error.txt")

    def on_err(self):
        txt = bytes(self.proc.readAllStandardError()).decode("utf-8", "ignore")
        with open(paths.LOGS / "worker_stderr.log", "a", encoding="utf-8") as f:
            f.write(txt)

    def on_finished(self, code: int, _status):
        job = self.job
        cancelled = getattr(self, "cancelled", False)
        self.cancelled = False
        self.proc.deleteLater()
        self.proc = None
        self.stage = ""
        self.bar.setRange(0, 100)
        self.paused = False
        for f in (paths.CACHE / "job.stop", paths.CACHE / "job.pause"):
            f.unlink(missing_ok=True)
        if getattr(self, "stopped", False) or (job.get("stop_req") and not self.got_result):
            self.lbl_stage.setText("정지됨 · 이전 결과 유지")
            self.bar.setValue(0)
            self.log("정지했습니다. 이전 결과는 그대로 둡니다.")
            self.queue = []
        elif cancelled:
            self.lbl_stage.setText("취소됨")
            self.bar.setValue(0)
            self.log("취소했습니다.")
            self.queue = []
        elif self.got_result and job.get("stop_req"):
            self.lbl_stage.setText("정지됨 · 번역한 줄까지 남김")
            self.bar.setValue(0)
            self.queue = []
        elif self.got_result:
            self.lbl_stage.setText(f"완료 · {fmt_dur(time.time() - self.job_t0)}")
            self.bar.setValue(100)
            self.lbl_eta.setText("")
            if job["mode"] == "sync" and getattr(self, "sync_res", None) and job["input"] == self.cur:
                QTimer.singleShot(0, lambda r=self.sync_res, rows=job["rows"]: self.open_sync(r, rows))
            if job.get("auto_save"):
                self.save_all(job["input"], ask=False)
        else:
            self.lbl_stage.setText("실패")
            self.log(f"작업 프로세스가 비정상 종료했습니다(코드 {code}). logs/worker_stderr.log 를 확인하세요.")
        if job and self.job_before is not None and job["input"] in self.files:
            d = self.files[job["input"]]
            if edit.snap(d) != self.job_before:                    # 인식·번역 결과도 되돌릴 수 있게(편집 기록에 한 단계로)
                name = {"asr": "인식", "mt": "번역", "all": "인식+번역", "sync": "싱크 보정"}[job["mode"]] + (" (고른 줄)" if job.get("only") is not None else "")
                self.stack_for(job["input"]).push(edit.Snap(self, job["input"], self.job_before, edit.snap(d), name))
            self.mark_dirty(job["input"])
        self.job_before = None
        self.update_chips()
        self.update_buttons()
        # 목록 전체 처리 중이면 다음 파일로. 마지막 파일이었으면 next_in_queue 가 '끝났습니다'를 알린다(빠뜨리면 완료 안내가 안 나옴)
        if job.get("auto_save") and not cancelled and not job.get("stop_req"):
            QTimer.singleShot(200, self.next_in_queue)

    def cancel(self):
        if self.proc:
            self.cancelled = True
            self.queue = []
            self.log("취소 중…")
            self.proc.kill()                          # 자식(llama-server)은 worker 의 with 블록이 못 닫으므로 아래에서 정리
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.processId())], capture_output=True, creationflags=NOWIN)

    def toggle_pause(self):
        if not self.proc:
            return
        f = paths.CACHE / "job.pause"
        self.paused = not self.paused
        if self.paused:
            f.write_text("1", encoding="utf-8")
            self.log("일시정지 요청: 지금 처리 중인 문장·묶음이 끝나면 멈춥니다.")
            self.lbl_stage.setText("일시정지 요청됨 — 지금 묶음이 끝나면 멈춥니다")
        else:
            f.unlink(missing_ok=True)
            self.log("계속합니다.")
        self.update_buttons()

    def stop_job(self):
        if not self.proc:
            return
        self.job["stop_req"] = True
        self.queue = []
        (paths.CACHE / "job.stop").write_text("1", encoding="utf-8")
        (paths.CACHE / "job.pause").unlink(missing_ok=True)
        self.paused = False
        self.log("정지 요청: 지금 처리 중인 문장·묶음이 끝나면 멈춥니다(번역한 줄은 남김).")
        self.lbl_stage.setText("정지하는 중…")
        self.update_buttons()

    def retry(self):
        if self.job and not self.proc:
            job = {k: v for k, v in self.job.items() if k != "stop_req"}
            if job["mode"] == "mt":
                job["segments"] = self.files[job["input"]]["segments"]
            self.run_job(job)

    # ---------- 저장 ----------
    def pick_out(self) -> bool:
        d = QFileDialog.getExistingDirectory(self, "출력 폴더", self.out_dir or (str(Path(self.cur).parent) if self.cur else ""))
        if d:
            self.out_dir = d
            self.settings.setValue("job/out_dir", d)
            self.update_out_tip()
        return bool(d)

    def no_media(self) -> bool:
        if is_sub(self.cur):
            QMessageBox.information(self, "소리 편집", "자막 파일만 연 상태라 소리·영상이 없습니다. 영상·음성 파일을 열어 주세요.")
            return True
        return False

    def is_source(self, f: str) -> bool:
        """고른 저장 경로가 작업 중인 원본 파일이면 알리고 True(원본 덮어쓰기 방지)."""
        if self.cur and Path(f).resolve() == Path(self.cur).resolve():
            QMessageBox.warning(self, "저장", "원본 파일은 덮어쓸 수 없습니다. 다른 이름을 고르세요.")
            return True
        return False

    def reset_out(self):
        self.out_dir = ""
        self.settings.remove("job/out_dir")
        self.update_out_tip()
        self.log("출력 폴더: 원본 파일과 같은 폴더(기본)")

    def update_out_tip(self):
        where = self.out_dir or "원본 파일과 같은 폴더(기본)"
        self.b_out.setToolTip(f"<b>출력 폴더</b><br>지금: {where}<br>‘모두 저장’과 ‘목록 전체 처리’ 결과가 저장될 폴더입니다. "
                              "한 번 고르면 다음 실행에도 유지됩니다.<br>‘저장’ 메뉴의 ‘출력 폴더를 원본 파일 폴더로’로 기본으로 되돌립니다.")

    def out_for(self, path: str) -> Path | None:
        """저장할 폴더. 지정한 폴더(없으면 원본 파일 폴더)가 없거나 쓸 수 없으면 알리고 다른 폴더를 고르게 한다. 취소하면 None."""
        while True:
            d = Path(self.out_dir) if self.out_dir else Path(path).parent
            if self.out_dir and not d.exists():
                try:
                    d.mkdir(parents=True, exist_ok=True)      # 지정한 폴더가 지워졌으면 다시 만들어 본다(만들 수 없으면 아래에서 안내)
                except OSError:
                    pass
            try:
                with tempfile.TemporaryFile(dir=d):
                    pass
                return d
            except OSError as e:
                if QMessageBox.warning(self, "출력 폴더", f"출력 폴더를 쓸 수 없습니다.\n{d}\n({e.strerror or e})\n\n다른 폴더를 고를까요?",
                                       QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes or not self.pick_out():
                    self.log(f"저장 취소: 출력 폴더를 쓸 수 없음 ({d})")
                    return None

    def save_one(self, which: str, ext: str):
        if not self.cur:
            return
        d = self.files[self.cur]
        if which in ("tr", "both") and not any(s.get("tr") for s in d["segments"]):
            QMessageBox.information(self, "번역 없음", "아직 번역하지 않았습니다.")
            return
        tag = {"text": d["lang"] or "orig", "tr": d.get("tgt") or "tr", "both": f"{d['lang']}+{d.get('tgt')}"}[which]
        out = self.out_for(self.cur)
        if out is None:
            return
        default = str(out / f"{Path(self.cur).stem}.{tag}{ext}")
        f, _ = QFileDialog.getSaveFileName(self, "저장", default, f"*{ext}")
        if f and not self.is_source(f):
            subtitle.save(d["segments"], Path(f), which, self.ck_mark.isChecked(), self.ck_dialog.isChecked())
            self.log(f"저장: {f}")

    def save_all(self, path: str | None, ask: bool):
        if not path or not self.files.get(path, {}).get("segments"):
            return
        d = self.files[path]
        out = self.out_for(path)
        if out is None:
            return
        stem, mark, dlg = Path(path).stem, self.ck_mark.isChecked(), self.ck_dialog.isChecked()
        plan = [(out / f"{stem}.{d['lang'] or 'orig'}{ext}", "text", dlg) for ext in (".srt", ".vtt", ".txt")]
        if any(s.get("tr") for s in d["segments"]):
            plan += [(out / f"{stem}.{d['tgt']}{ext}", "tr", dlg) for ext in (".srt", ".vtt", ".txt")]
            plan.append((out / f"{stem}.{d['lang']}+{d['tgt']}.srt", "both", False))
        src = Path(path).resolve()
        plan = [(media.free_name(f) if f.resolve() == src else f, w, g) for f, w, g in plan]   # 원본 파일은 절대 덮어쓰지 않음
        js = out / f"{stem}.onmal.json"
        old = [f.name for f, _w, _g in plan if f.exists()] + ([js.name] if js.exists() else [])
        if ask and old and QMessageBox.question(
                self, "덮어쓰기 확인", f"출력 폴더에 이미 있는 파일 {len(old)}개를 새 내용으로 덮어씁니다.\n{out}\n\n"
                + "\n".join(old[:8]) + ("\n…" if len(old) > 8 else "") + "\n\n계속할까요?") != QMessageBox.Yes:
            return
        saved = [subtitle.save(d["segments"], f, w, mark, g) for f, w, g in plan]
        js.write_text(json.dumps({"source": path, **d}, ensure_ascii=False, indent=1), encoding="utf-8")
        self.log(f"저장 {len(saved) + 1}개 → {out}")
        if ask:
            QMessageBox.information(self, "저장 완료", f"{len(saved) + 1}개 파일을 저장했습니다.\n{out}")

    def log(self, msg: str):
        line = time.strftime("%H:%M:%S ") + msg
        self.logbox.appendPlainText(no_path(line))
        with open(paths.LOGS / "onmal.log", "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d ") + line + "\n")

    def closeEvent(self, e):
        if self.proc:
            if QMessageBox.question(self, "종료", "작업이 진행 중입니다. 멈추고 종료할까요?") != QMessageBox.Yes:
                e.ignore()
                return
            self.cancel()
            if self.proc:
                self.proc.waitForFinished(5000)
        self.player.mp.stop()
        st = self.settings
        st.setValue("window/geometry", self.saveGeometry())
        for k, sp in self.splits.items():
            st.setValue(f"window/{k}", sp.saveState())
        st.setValue("window/table_cols", self.table.horizontalHeader().saveState())
        self.flush_saves()
        st.sync()
        super().closeEvent(e)


def install_korean(app) -> bool:
    """Qt 표준 문구(예/아니요 단추, 파일 선택 창, 오른쪽 클릭 메뉴)를 한국어로. PySide6 에 든 qtbase_ko.qm 을 쓴다."""
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
    QLocale.setDefault(QLocale(QLocale.Korean, QLocale.SouthKorea))
    tr = QTranslator(app)
    ok = tr.load("qtbase_ko", QLibraryInfo.path(QLibraryInfo.TranslationsPath))
    if ok:
        app.installTranslator(tr)
        app._ko_tr = tr                     # 가비지 컬렉션으로 사라지지 않게 붙잡아 둔다
    return ok


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    QApplication.setStyle("Fusion")      # 기본 Windows 스타일이 QSS 와 섞여 어긋나는 것 방지(Win10/11 동일 모양)
    install_korean(app)
    w = Main()
    w.show()
    QTimer.singleShot(0, w.mark_started)
    QTimer.singleShot(1500, w.after_start)
    if len(sys.argv) > 1:
        w.add_files(sys.argv[1:])
    sys.exit(app.exec())
