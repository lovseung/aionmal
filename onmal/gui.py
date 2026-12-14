"""Stacy Onmal AI 메인 화면(PySide6). 모델은 onmal.worker 자식 프로세스에서 돌린다(QProcess).
흐름: 파일 추가 → 인식 → 원문 확인·수정 → 번역 → 번역 확인·수정 → 저장. 글자는 사용자가 고친 것 외에는 바꾸지 않는다."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QProcess, QRect, QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QGuiApplication, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import models, paths, prompt_ui, subtitle, update
from .help import MODEL_HELP, HelpDialog
from .player import Player
from .skin import Canvas, SkinDialog
from .skin import load_cfg as skin_cfg
from .version import APP_NAME, AUTHOR, RELEASE_DATE, VERSION

MEDIA_EXT = {".mp4", ".mkv", ".mov", ".avi", ".wmv", ".webm", ".ts", ".m2ts", ".flv", ".mp3", ".wav", ".m4a", ".aac",
             ".flac", ".ogg", ".opus", ".wma", ".mka"}
LANGS = [("ko", "한국어"), ("ja", "일본어"), ("zh", "중국어"), ("en", "영어"), ("es", "스페인어"), ("fr", "프랑스어"),
         ("de", "독일어"), ("ru", "러시아어"), ("pt", "포르투갈어"), ("it", "이탈리아어"), ("vi", "베트남어"), ("th", "태국어"),
         ("id", "인도네시아어"), ("ar", "아랍어"), ("hi", "힌디어"), ("tr", "터키어")]
LANG_NAME = dict(LANGS)
STAGE_NAME = {"paused": "일시정지됨", "extract": "음성 추출", "asr": "음성 인식", "align": "시각 정렬", "mt_load": "번역 모델 불러오는 중", "mt": "번역"}
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

DARK = {"bg": "#14161C", "panel": "#1B1E27", "line": "#2A2E3A", "btn": "#2A2E3A", "btnh": "#343947", "btnl": "#353A49",
        "text": "#E6E8EE", "sub": "#8D93A5", "head": "#A9AFC0", "input": "#101218", "sel": "#3A2F2A", "accent": "#FF7A45",
        "accenth": "#FF8F63", "white": "#FFFFFF", "warn": "#4A3D1F", "edit": "#1F3A2E", "scroll": "#3A3F50", "hdr": "#1F222B"}
LIGHT = {"bg": "#F4F5F8", "panel": "#FFFFFF", "line": "#D9DCE3", "btn": "#ECEEF2", "btnh": "#E1E4EA", "btnl": "#CDD1DA",
         "text": "#1E2028", "sub": "#5F6575", "head": "#4A5060", "input": "#FFFFFF", "sel": "#FFE3D6", "accent": "#E8622B",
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
    parts = [float(x) for x in s.replace(",", ".").split(":")]
    v = 0.0
    for p in parts:
        v = v * 60 + p
    return v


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


class Downloader(QThread):
    """모델 내려받기(HF). 사용자 환경에 HF_HUB_OFFLINE=1 이 있어도 이 작업에서만 끈다."""
    done = Signal(str, str)        # key, 오류('' = 성공)

    def __init__(self, key: str):
        super().__init__()
        self.key = key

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

    def run(self):
        try:
            self.done.emit(self.fn(self.logged.emit, lambda d, n: self.prog.emit(d, n)), "")
        except Exception as e:  # noqa: BLE001
            from .worker import korean_error
            self.done.emit(None, korean_error(e))


def run_selftest(key: str, log) -> bool:
    """업데이트한 모델을 별도 작업 프로세스에서 실제로 불러와 시험 음성을 처리해 본다(화면 프로세스에 모델을 올리지 않음)."""
    jf = paths.CACHE / f"selftest_{key}.json"
    jf.write_text(json.dumps({"mode": "selftest", "key": key}), encoding="utf-8")
    py = Path(sys.executable)
    exe = py.with_name("python.exe") if py.with_name("python.exe").exists() else py
    env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"}
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    r = subprocess.run([str(exe), "-m", "onmal.worker", str(jf)], cwd=str(paths.ROOT), capture_output=True,
                       env=env, creationflags=NOWIN, timeout=1800)
    ok = False
    for line in r.stdout.decode("utf-8", "ignore").splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("t") in ("log", "error"):
            log(m.get("msg", ""))
        ok = ok or (m.get("t") == "result" and (m.get("selftest") or {}).get("ok"))
    return bool(ok)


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
        row = QHBoxLayout()
        row.addWidget(QLabel("프로그램 업데이트 정보 주소"))
        self.url = QLineEdit(win.settings.value("update/url", update.DEFAULT_UPDATE_URL))
        self.url.setToolTip("새 버전 정보(onmal_update.json)를 읽을 주소입니다. 모델 업데이트는 Hugging Face 에서 직접 확인합니다.")
        row.addWidget(self.url, 1)
        v.addLayout(row)
        self.t = QTableWidget(0, 7)
        self.t.setHorizontalHeaderLabels(["선택", "구분", "대상", "현재 버전", "새 버전", "용량", "변경 사항"])
        self.t.verticalHeader().setVisible(False)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        v.addWidget(self.t, 1)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        v.addWidget(self.bar)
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
        b_close = QPushButton("닫기")
        b_close.setToolTip("업데이트 창을 닫습니다. 진행 중인 업데이트가 있으면 끝날 때까지 닫히지 않습니다.")
        b_close.clicked.connect(self.close)
        row.addWidget(self.b_check)
        row.addWidget(self.b_apply)
        row.addStretch()
        row.addWidget(b_close)
        v.addLayout(row)
        self.items: list[dict] = []
        self.task: Task | None = None

    def log(self, msg: str):
        self.logbox.appendPlainText(time.strftime("%H:%M:%S ") + msg)
        self.win.log("[업데이트] " + msg)

    def busy(self, on: bool):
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

    # ----- 확인 -----
    def check(self):
        url = self.url.text().strip()
        self.win.settings.setValue("update/url", url)

        def work(log, prog):
            found, keys = [], [k for k in models.CATALOG if models.installed(k)]
            try:
                app = update.check_app(update.fetch_update_info(url))
                log(f"프로그램: {'새 버전 ' + app['version'] if app else '최신 버전입니다'} (현재 {VERSION})")
                if app:
                    found.append({"kind": "app", "app": app})
            except Exception as e:  # noqa: BLE001
                code = getattr(e, "code", None)
                why = {404: "서버 응답 404: 파일을 찾을 수 없음", 403: "서버 응답 403: 접근 거부", 401: "서버 응답 401: 로그인 필요"}.get(
                    code, f"서버 응답 {code}" if code else "연결 실패")
                log(f"프로그램 업데이트 정보를 받지 못했습니다({why}). 저장소가 비공개이거나, 인터넷 연결이 없거나, 주소가 틀렸을 수 있습니다.")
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
                vals = ["프로그램", APP_NAME, VERSION, a["version"],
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
                lines.append(f"· 프로그램 {VERSION} → {it['app']['version']}")
            else:
                u = it["upd"]
                lines.append(f"· {u['name']} {u['current']} → {u['new']} ({u['size'] / 2**20:.1f}MB)")
        if QMessageBox.question(self, "업데이트 설치", "다음 항목을 설치할까요?\n\n" + "\n".join(lines)
                                + "\n\n기존 버전은 지우지 않고 보관합니다. 설치 뒤 검사에 실패하면 이전 버전으로 되돌립니다.") != QMessageBox.Yes:
            return

        def work(log, prog):
            res = []
            for it in chosen:
                if it["kind"] == "model":
                    u = it["upd"]
                    try:
                        backup = update.apply_model_update(u["key"], u, progress=prog, log=log)
                    except Exception as e:  # noqa: BLE001
                        from .worker import korean_error
                        log(f"{u['name']} 설치 실패, 기존 모델을 그대로 둡니다: {korean_error(e)}")
                        res.append((u["name"], False))
                        continue
                    log(f"{u['name']}: 실제로 불러와 시험 음성을 처리해 봅니다…")
                    if run_selftest(u["key"], log):
                        res.append((u["name"], True))
                    else:
                        update.rollback_model(u["key"], backup, log=log)
                        res.append((u["name"], False))
                else:
                    update.apply_code_update(it["app"], progress=prog, log=log)
                    res.append(("프로그램", True))
            return res
        self.start(work, self.on_applied)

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
        restart = any(n == "프로그램" and ok for n, ok in res)
        QMessageBox.information(self, "업데이트 결과", msg + ("\n\n프로그램을 다시 시작하면 새 버전이 적용됩니다." if restart else ""))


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
                it.setToolTip(MODEL_HELP.get(key, m.get("note", "")))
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
        self.out_dir = self.settings.value("job/out_dir", str(paths.DEFAULT_OUT))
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
        s = self.settings.value("window/split3")
        if s:
            self.split.restoreState(s)
        QTimer.singleShot(0, self.ensure_on_screen)
        QGuiApplication.instance().screenRemoved.connect(lambda *_: QTimer.singleShot(300, self.ensure_on_screen))
        self.gpu_timer = QTimer(self)
        self.gpu_timer.timeout.connect(self.update_gpu)
        self.gpu_timer.start(3000)
        self.update_gpu()
        self.refresh_choices()
        self.update_buttons()
        self.log(f"{APP_NAME} {VERSION} 시작. 데이터 폴더: {paths.DATA}")
        QTimer.singleShot(600, self.first_run_check)

    def first_run_check(self):
        missing = [models.CATALOG[k]["name"] for k in models.DEFAULTS if k in models.CATALOG and not models.installed(k)]
        if missing and QMessageBox.question(
                self, "처음 실행", "AI 모델이 아직 없습니다(처음 한 번만 받으면 이후에는 인터넷 없이 동작).\n\n"
                + "\n".join("· " + m for m in missing) + f"\n\n저장 위치: {paths.MODELS_W}\n지금 모델 관리 창을 열까요?") == QMessageBox.Yes:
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
        t1 = QLabel("Stacy")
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
                              ("업데이트", "<b>업데이트</b><br>프로그램·AI 모델의 새 버전을 확인하고 고른 것만 설치합니다.", self.open_update),
                              ("스킨", "<b>스킨</b><br>배경 사진, 맞춤 방식, 패널 투명도·어둡게·흐림을 정합니다.", self.open_skin),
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
        outer.addWidget(body, 1)
        self.split = QSplitter(Qt.Horizontal)
        bl.addWidget(self.split, 1)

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
        ll.addWidget(fc, 2)

        sc, sl = card("② 설정")

        def combo(label: str, tip: str) -> QComboBox:
            lab = QLabel(label)
            lab.setObjectName("hint")
            cb = QComboBox()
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
                                             "Qwen3-ASR: 52개 언어 · Cohere 2.0: 14개 언어 고정밀 · Whisper: 가볍고 빠름")
        self.ck_align = QCheckBox("정밀 시각 정렬(Qwen3-ForcedAligner)")
        self.ck_align.setToolTip("단어·글자 단위로 시작·끝 시각을 맞춥니다. 끄면 빠르지만 자막 시각이 거칠어집니다.\n지원: 한·일·중·영 등 11개 언어")
        self.ck_align.setChecked(self.settings.value("job/align", "true") == "true")
        sl.addWidget(self.ck_align)
        self.cb_tgt = combo("번역할 언어", "‘번역 안 함’이면 원문 자막만 만듭니다.")
        self.cb_tgt.addItem("번역 안 함", "")
        for c, n in LANGS:
            self.cb_tgt.addItem(n, c)
        self.cb_mt = combo("번역 모델", "<b>번역 모델</b><br>목록의 모델에 마우스를 올리면 자세한 설명이 나옵니다.<br>"
                                         "기본은 Hy-MT3-7B(빠름). 더 좋은 번역이 필요하면 30B·Gemma 4 등 큰 모델(느림).")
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
        self.ck_dialog = QCheckBox("저장할 때 짧은 대사 두 줄 합치기( - 표시)")
        self.ck_dialog.setToolTip("<b>대화 두 줄 합치기</b><br>짧은 대사 두 줄을 한 자막에 ‘- ’를 붙여 합쳐 저장합니다.<br>"
                                  "예)<br>00:02:39,840 --> 00:02:41,315<br>- 응, 여기<br>- 그래")
        self.ck_dialog.setChecked(self.settings.value("job/dialog", "false") == "true")
        sl.addWidget(self.ck_dialog)
        for cb, key in ((self.cb_src, "job/src"), (self.cb_tgt, "job/tgt"), (self.cb_dev, "job/device")):
            i = cb.findData(self.settings.value(key, cb.itemData(0)))
            cb.setCurrentIndex(max(i, 0))
        self.cb_asr.currentIndexChanged.connect(self.update_chips)
        self.cb_mt.currentIndexChanged.connect(self.update_chips)
        sl.addStretch()
        ll.addWidget(sc, 3)
        self.split.addWidget(left)

        # 가운데: 구간 표
        mid = QWidget()
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        mc, mcl = card("③ 원문 · 번역", "칸을 두 번 누르면 고칠 수 있습니다 · ⚠ 확인 필요 · ✎ 직접 고침")
        self.lbl_info = QLabel("")
        self.lbl_info.setObjectName("hint")
        mcl.addWidget(self.lbl_info)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["#", "시작", "끝", "원문", "번역", "표시"])
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        for c, w in ((0, 40), (1, 92), (2, 92), (5, 104)):
            self.table.setColumnWidth(c, w)
        self.table.itemChanged.connect(self.on_edit)
        self.table.cellClicked.connect(self.on_row_click)
        mcl.addWidget(self.table, 1)
        ml.addWidget(mc)
        self.split.addWidget(mid)
        pc_, pcl = card("④ 재생", "줄을 누르면 그 대사부터 재생 · Space 재생/멈춤")
        self.player = Player(self.settings)
        self.player.rowChanged.connect(self.on_play_row)
        self.player.setStartHere.connect(lambda r, t: self.set_time(r, 1, t))
        self.player.setEndHere.connect(lambda r, t: self.set_time(r, 2, t))
        pcl.addWidget(self.player, 1)
        self.split.addWidget(pc_)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 1)
        self.split.setSizes([270, 720, 470])

        # 실행 버튼
        act = QHBoxLayout()
        self.b_asr = QPushButton("인식")
        self.b_asr.setToolTip("선택한 파일의 음성을 원문 텍스트로 바꿉니다(Ctrl+R). 다시 누르면 다시 인식합니다.")
        self.b_mt = QPushButton("번역")
        self.b_mt.setToolTip("가운데 표의 원문(고친 내용 포함)을 번역합니다(Ctrl+T). 원문은 바뀌지 않습니다.")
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
        self.b_save.setMenu(menu)
        for b in (self.b_asr, self.b_mt, self.b_all, self.b_queue):
            act.addWidget(b)
        act.addStretch()
        for b in (self.b_pause, self.b_stop, self.b_cancel, self.b_retry, self.b_out, self.b_save):
            act.addWidget(b)
        bl.addLayout(act)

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
        self.logbox.setFixedHeight(78)
        self.logbox.setToolTip("작업 기록과 오류. logs 폴더에도 저장됩니다.")
        pl.addWidget(self.logbox)
        bl.addWidget(pc)

        for seq, fn in (("Ctrl+O", self.pick_files), ("Ctrl+R", lambda: self.start("asr")), ("Ctrl+T", lambda: self.start("mt")),
                        ("Ctrl+Return", lambda: self.start("all")), ("Escape", self.cancel), ("Ctrl+M", self.open_models),
                        ("Ctrl+S", lambda: self.save_all(self.cur, ask=True)), ("F1", self.open_help),
                        ("Ctrl+P", self.toggle_pause), ("Ctrl+[", lambda: self.player.mark_here(True)),
                        ("Ctrl+]", lambda: self.player.mark_here(False))):
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(fn)
            self.addAction(a)

    def apply_theme(self, name: str | None = None):
        """테마 + 스킨. 스킨이 있으면 창 배경은 그림(Canvas)이 그리고, 카드·패널은 '패널 투명도'만큼 비친다."""
        if name:
            self.theme = name if name in ("dark", "light") else "dark"
        self.colors = dict(DARK if self.theme == "dark" else LIGHT)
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

    def ensure_on_screen(self):
        """모니터가 빠졌거나 해상도가 바뀌어 창이 화면 밖이면 주 모니터 안으로 옮긴다(Stacy LipSync AI 방식)."""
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
                    cb.setItemData(cb.count() - 1, MODEL_HELP.get(key, m.get("note", "")) + f"<br><i>크기 {m['size']} · {m['license']}</i>",
                                   Qt.ToolTipRole)
            i = cb.findData(want)
            cb.setCurrentIndex(max(i, 0))
            cb.blockSignals(False)
        self.ck_align.setEnabled(self.cb_asr.currentData() == "qwen-asr" and models.installed("qwen-aligner"))
        self.update_chips()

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
                               capture_output=True, text=True, timeout=3, creationflags=NOWIN)
            used, total = (int(x) for x in r.stdout.split("\n")[0].split(","))
            self.chip_gpu.setText(f"GPU {used / 1024:.1f}/{total / 1024:.0f}GB")
        except Exception:  # noqa: BLE001
            self.chip_gpu.setText("GPU 없음(CPU)")

    def open_models(self):
        ModelDialog(self).exec()

    def open_update(self):
        UpdateDialog(self).exec()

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
                                             "영상·음성 (" + " ".join("*" + e for e in sorted(MEDIA_EXT)) + ");;모든 파일 (*.*)")
        if fs:
            self.settings.setValue("job/last_dir", str(Path(fs[0]).parent))
            self.add_files(fs)

    def add_files(self, fs: list[str]):
        added = 0
        for f in fs:
            p = Path(f)
            if p.is_dir():
                self.add_files([str(x) for x in sorted(p.iterdir()) if x.suffix.lower() in MEDIA_EXT])
                continue
            if p.suffix.lower() not in MEDIA_EXT or str(p) in self.files:
                continue
            self.files[str(p)] = {"segments": [], "lang": "", "tgt": ""}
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
        self.files.pop(it.data(Qt.UserRole), None)
        self.flist.takeItem(self.flist.row(it))
        self.update_buttons()

    def select_file(self, path: str | None):
        self.cur = path
        self.player.load(path)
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
    def fill_table(self):
        if not hasattr(self, "table"):
            return
        self.filling = True
        segs = self.files.get(self.cur, {}).get("segments", []) if self.cur else []
        self.table.setRowCount(len(segs))
        warn, edit = QColor(self.colors["warn"]), QColor(self.colors["edit"])
        for r, s in enumerate(segs):
            flags = []
            if s.get("uncertain"):
                flags.append("⚠ 불확실")
            if s.get("tr_flag"):
                flags.append("⚠ " + s["tr_flag"])
            if s.get("edited"):
                flags.append("✎")
            vals = [str(r + 1), ts(s["start"]), ts(s["end"]), s.get("text", ""), s.get("tr", ""), " ".join(flags)]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c in (0, 5):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if (s.get("uncertain") and c == 3) or (s.get("tr_flag") and c == 4):
                    it.setBackground(warn)
                elif s.get("edited") and c in (3, 4):
                    it.setBackground(edit)
                self.table.setItem(r, c, it)
        self.table.resizeRowsToContents()
        if hasattr(self, "player"):
            self.player.set_segments(segs)
        d = self.files.get(self.cur) if self.cur else None
        if d and segs:
            n_u = sum(1 for s in segs if s.get("uncertain"))
            n_f = sum(1 for s in segs if s.get("tr_flag"))
            self.lbl_info.setText(f"구간 {len(segs)}개 · 언어 {LANG_NAME.get(d['lang'], d['lang'] or '?')}"
                                  + (f" → {LANG_NAME.get(d['tgt'], d['tgt'])}" if d.get("tgt") else "")
                                  + (f" · 불확실 {n_u}" if n_u else "") + (f" · 번역 확인 필요 {n_f}" if n_f else ""))
        else:
            self.lbl_info.setText("파일을 고르고 ‘인식’을 누르세요." if self.cur else "왼쪽에 파일을 끌어다 놓으세요.")
        self.filling = False

    def on_edit(self, it: QTableWidgetItem):
        if self.filling or not self.cur:
            return
        s = self.files[self.cur]["segments"][it.row()]
        c = it.column()
        try:
            if c == 1:
                s["start"] = parse_ts(it.text())
            elif c == 2:
                s["end"] = parse_ts(it.text())
            elif c == 3:
                s["text"] = it.text()
            elif c == 4:
                s["tr"] = it.text()
                s["tr_flag"] = ""
            else:
                return
        except ValueError:
            self.log(f"시각 형식이 맞지 않습니다: {it.text()} (예: 00:01:02.500)")
        s["edited"] = True
        QTimer.singleShot(0, self.fill_table)

    def on_row_click(self, r: int, c: int):
        segs = self.files.get(self.cur, {}).get("segments", []) if self.cur else []
        if 0 <= r < len(segs) and c in (0, 1, 2, 5):          # 글자 칸은 두 번 눌러 고치므로 시각·번호 칸에서만 바로 재생
            self.player.seek_to(segs[r]["start"])
        elif 0 <= r < len(segs):
            self.player.seek_to(segs[r]["start"], play=False)

    def on_play_row(self, r: int):
        if r >= 0 and r < self.table.rowCount() and self.table.state() != QAbstractItemView.EditingState:
            self.table.selectRow(r)
            self.table.scrollToItem(self.table.item(r, 0), QAbstractItemView.PositionAtCenter)

    def set_time(self, r: int, col: int, t: float):
        """플레이어 메뉴 ‘지금 위치를 시작/끝으로’: 싱크가 어긋난 줄을 손으로 맞춤."""
        segs = self.files.get(self.cur, {}).get("segments", []) if self.cur else []
        if 0 <= r < len(segs):
            segs[r]["start" if col == 1 else "end"] = round(t, 3)
            if segs[r]["end"] <= segs[r]["start"]:
                segs[r]["end"] = round(segs[r]["start"] + 0.5, 3)
            segs[r]["edited"] = True
            self.log(f"{r + 1}번 줄 {'시작' if col == 1 else '끝'}을 {ts(t)} 로 고쳤습니다.")
            self.fill_table()

    # ---------- 작업 ----------
    def update_buttons(self):
        busy = self.proc is not None
        has = bool(self.cur)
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

    def build_job(self, mode: str, path: str) -> dict | None:
        asr_key, mt_key = self.cb_asr.currentData(), self.cb_mt.currentData()
        tgt = self.cb_tgt.currentData()
        if mode in ("asr", "all") and not models.installed(asr_key or ""):
            QMessageBox.information(self, "모델 필요", "인식 모델이 설치되어 있지 않습니다. ‘모델’에서 내려받으세요.")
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
        d = self.files[path]
        return {"mode": mode, "input": path, "segments": d["segments"] if mode == "mt" else [],
                "src": self.cb_src.currentData() or (d["lang"] if mode == "mt" else None), "tgt": tgt or None,
                "asr": models.CATALOG[asr_key]["engine"] if asr_key else "qwen", "asr_key": asr_key, "mt_key": mt_key,
                "aligner": self.ck_align.isChecked() and self.ck_align.isEnabled(), "device": self.cb_dev.currentData(),
                "mt_model": str(models.path(mt_key)) if mt_key else "", "work": str(paths.CACHE / "work"),
                "mt_opts": prompt_ui.load_opts(), "stop_file": str(paths.CACHE / "job.stop"),
                "pause_file": str(paths.CACHE / "job.pause")}

    def start(self, mode: str):
        if self.proc or not self.cur:
            return
        job = self.build_job(mode, self.cur)
        if job:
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
            job = self.build_job("all", p)
            if job:
                job["auto_save"] = True
                self.flist.setCurrentRow(list(self.files).index(p))
                self.run_job(job)
                return
        self.log("목록 전체 처리가 끝났습니다.")

    def run_job(self, job: dict):
        self.job = job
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
        self.log(f"시작: {Path(job['input']).name} ({ {'asr': '인식', 'mt': '번역', 'all': '인식+번역'}[job['mode']] })")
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
            if job.get("auto_save"):
                self.save_all(job["input"], ask=False)
        else:
            self.lbl_stage.setText("실패")
            self.log(f"작업 프로세스가 비정상 종료했습니다(코드 {code}). logs/worker_stderr.log 를 확인하세요.")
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
    def pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "출력 폴더", self.out_dir)
        if d:
            self.out_dir = d
            self.settings.setValue("job/out_dir", d)

    def save_one(self, which: str, ext: str):
        if not self.cur:
            return
        d = self.files[self.cur]
        if which in ("tr", "both") and not any(s.get("tr") for s in d["segments"]):
            QMessageBox.information(self, "번역 없음", "아직 번역하지 않았습니다.")
            return
        tag = {"text": d["lang"] or "orig", "tr": d.get("tgt") or "tr", "both": f"{d['lang']}+{d.get('tgt')}"}[which]
        default = str(Path(self.out_dir) / f"{Path(self.cur).stem}.{tag}{ext}")
        f, _ = QFileDialog.getSaveFileName(self, "저장", default, f"*{ext}")
        if f:
            subtitle.save(d["segments"], Path(f), which, self.ck_mark.isChecked(), self.ck_dialog.isChecked())
            self.log(f"저장: {f}")

    def save_all(self, path: str | None, ask: bool):
        if not path or not self.files.get(path, {}).get("segments"):
            return
        d = self.files[path]
        out = Path(self.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        stem, mark, dlg = Path(path).stem, self.ck_mark.isChecked(), self.ck_dialog.isChecked()
        saved = []
        for ext in (".srt", ".vtt", ".txt"):
            saved.append(subtitle.save(d["segments"], out / f"{stem}.{d['lang'] or 'orig'}{ext}", "text", mark, dlg))
        if any(s.get("tr") for s in d["segments"]):
            for ext in (".srt", ".vtt", ".txt"):
                saved.append(subtitle.save(d["segments"], out / f"{stem}.{d['tgt']}{ext}", "tr", mark, dlg))
            saved.append(subtitle.save(d["segments"], out / f"{stem}.{d['lang']}+{d['tgt']}.srt", "both", mark))
        (out / f"{stem}.onmal.json").write_text(json.dumps({"source": path, **d}, ensure_ascii=False, indent=1), encoding="utf-8")
        self.log(f"저장 {len(saved) + 1}개 → {out}")
        if ask:
            QMessageBox.information(self, "저장 완료", f"{len(saved) + 1}개 파일을 저장했습니다.\n{out}")

    def log(self, msg: str):
        line = time.strftime("%H:%M:%S ") + msg
        self.logbox.appendPlainText(line)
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
        st.setValue("window/split3", self.split.saveState())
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
    if len(sys.argv) > 1:
        w.add_files(sys.argv[1:])
    sys.exit(app.exec())
