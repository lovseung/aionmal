"""스킨(배경 그림) — Stacy HEVC Studio 의 '스킨' 탭과 같은 구성·기본값을 Qt 로 옮김.
그림을 창 전체 맨 뒤에 깔고 어두운 막을 씌운 뒤, 카드·패널 배경을 '패널 투명도'만큼 비치게 한다.
고른 그림은 설정 폴더 Skins 에 복사해 둔다. 그림이 없거나 열리지 않으면 로그를 남기고 기본 스킨으로 돌아간다."""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFileDialog, QFrame, QGraphicsBlurEffect, QGraphicsPixmapItem,
                               QGraphicsScene, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QRadioButton, QSlider, QToolButton, QVBoxLayout, QWidget)

from . import paths

SKINS = paths.CONFIG / "Skins"
FITS = [("uniform", "전체보기", "그림 전체가 보이게 맞춥니다(남는 곳은 검게)."),
        ("fill", "꽉 채우기", "창을 빈틈없이 채웁니다(넘치는 부분은 잘림). 기본값."),
        ("stretch", "늘리기", "창 크기에 맞춰 늘립니다(비율이 바뀔 수 있음).")]
DEFAULTS = {"path": "", "fit": "fill", "opacity": 55, "dim": 35, "blur": 0}


def load_cfg(settings) -> dict:
    c = {k: settings.value(f"skin/{k}", v) for k, v in DEFAULTS.items()}
    for k in ("opacity", "dim", "blur"):
        c[k] = int(c[k])
    recent = settings.value("skin/recent", [])
    c["recent"] = [r for r in (recent if isinstance(recent, list) else [recent]) if r]
    return c


def blurred(src: QPixmap, radius: int) -> QPixmap:
    """흐린 그림: 최대 960px 로 줄여 흐린 뒤 쓴다(HEVC Studio 방식, 큰 그림도 빠름)."""
    small = src.scaled(QSize(960, 960), Qt.KeepAspectRatio, Qt.SmoothTransformation) if max(src.width(), src.height()) > 960 else src
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(small)
    eff = QGraphicsBlurEffect()
    eff.setBlurRadius(radius * 2)
    eff.setBlurHints(QGraphicsBlurEffect.QualityHint)
    item.setGraphicsEffect(eff)
    scene.addItem(item)
    out = QImage(small.size(), QImage.Format_ARGB32)
    out.fill(Qt.black)
    p = QPainter(out)
    scene.render(p, QRectF(out.rect()), QRectF(0, 0, small.width(), small.height()))
    p.end()
    return QPixmap.fromImage(out)


class Canvas(QWidget):
    """메인 창 가운데 위젯. 스킨이 있으면 그림 + 어두운 막을 그린다."""

    def __init__(self):
        super().__init__()
        self.pix: QPixmap | None = None
        self.fit, self.dim = "fill", 35
        self._cache: tuple = ()

    def set_skin(self, pix: QPixmap | None, fit: str, dim: int, blur: int, key: str):
        if pix is not None and blur > 0:
            if self._cache[:2] != (key, blur):
                self._cache = (key, blur, blurred(pix, blur))
            pix = self._cache[2]
        self.pix, self.fit, self.dim = pix, fit, dim
        self.update()

    def paintEvent(self, e):
        if not self.pix:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = self.rect()
        p.fillRect(r, Qt.black)
        if self.fit == "stretch":
            p.drawPixmap(r, self.pix)
        else:
            mode = Qt.KeepAspectRatio if self.fit == "uniform" else Qt.KeepAspectRatioByExpanding
            s = self.pix.size().scaled(r.size(), mode)
            p.drawPixmap((r.width() - s.width()) // 2, (r.height() - s.height()) // 2, s.width(), s.height(), self.pix)
        p.fillRect(r, QColor(0, 0, 0, int(255 * self.dim / 100)))
        p.end()


class SkinDialog(QDialog):
    changed = Signal()

    def __init__(self, win):
        super().__init__(win)
        self.win, self.st = win, win.settings
        self.setWindowTitle("스킨")
        self.resize(560, 640)
        v = QVBoxLayout(self)

        v.addWidget(self._title("현재 스킨"))
        cur = QFrame()
        cur.setObjectName("card")
        h = QHBoxLayout(cur)
        self.preview = QLabel()
        self.preview.setFixedSize(84, 52)
        self.preview.setStyleSheet("background:#14161C; border:1px solid #3A3F50; border-radius:4px;")
        h.addWidget(self.preview)
        col = QVBoxLayout()
        self.lbl_name = QLabel()
        self.lbl_name.setObjectName("cardTitle")
        self.lbl_desc = QLabel()
        self.lbl_desc.setObjectName("hint")
        col.addWidget(self.lbl_name)
        col.addWidget(self.lbl_desc)
        h.addLayout(col, 1)
        v.addWidget(cur)

        row = QHBoxLayout()
        b = QPushButton("스킨 추가…")
        b.setObjectName("primary")
        b.setToolTip("<b>스킨 추가</b><br>배경 스킨으로 쓸 사진을 고릅니다.<br>예) 바탕화면 사진, 좋아하는 영화 포스터(JPG·PNG·WEBP·BMP)")
        b.clicked.connect(self.add)
        row.addWidget(b)
        b = QPushButton("기본 스킨으로")
        b.setToolTip("<b>기본 스킨으로</b><br>사진 배경을 끄고 기본 배경(Stacy 기본 다크 테마)으로 되돌립니다.")
        b.clicked.connect(lambda: self.apply(""))
        row.addWidget(b)
        row.addStretch()
        v.addLayout(row)

        v.addWidget(self._title("맞춤 방식 (창 크기에 맞춤)"))
        row = QHBoxLayout()
        self.fit_group = QButtonGroup(self)
        for key, name, tip in FITS:
            r = QRadioButton(name)
            r.setToolTip(f"<b>{name}</b><br>{tip}")
            r.setProperty("key", key)
            self.fit_group.addButton(r)
            row.addWidget(r)
        row.addStretch()
        self.fit_group.buttonClicked.connect(lambda btn: self.set("fit", btn.property("key")))
        v.addLayout(row)

        v.addWidget(self._title("스킨 목록 (클릭: 적용 · ✕: 삭제)"))
        self.lst = QListWidget()
        self.lst.setToolTip("최근에 쓴 스킨 20개. 누르면 바로 적용되고, ✕ 를 누르면 목록에서 뺍니다(원본 사진은 지우지 않음).")
        self.lst.setIconSize(QSize(84, 52))
        self.lst.itemClicked.connect(lambda it: self.apply(it.data(Qt.UserRole)))
        v.addWidget(self.lst, 1)

        self.sl = {}
        for key, name, lo, hi, unit, tip in (
                ("opacity", "패널 투명도", 15, 95, "%", "카드·패널 배경의 불투명도. 낮을수록 배경 사진이 많이 비칩니다. 기본 55%"),
                ("dim", "배경 어둡게", 0, 80, "%", "배경 사진 위에 검은 막을 씌워 글자가 잘 보이게 합니다. 기본 35%"),
                ("blur", "배경 흐림", 0, 20, "", "배경 사진을 흐리게 합니다. 0 이면 끔. 글자가 많은 사진에 좋습니다.")):
            row = QHBoxLayout()
            lab = QLabel(name)
            lab.setFixedWidth(90)
            lab.setToolTip(f"<b>{name}</b><br>{tip}")
            s = QSlider(Qt.Horizontal)
            s.setRange(lo, hi)
            s.setToolTip(f"<b>{name}</b><br>{tip}")
            val = QLabel()
            val.setFixedWidth(40)
            s.valueChanged.connect(lambda x, k=key, vl=val, u=unit: (vl.setText(f"{x}{u}" if (k != "blur" or x) else "끔"), self.set(k, x)))
            row.addWidget(lab)
            row.addWidget(s, 1)
            row.addWidget(val)
            v.addLayout(row)
            self.sl[key] = (s, val, unit)
        hint = QLabel("투명도·어둡게·흐림은 사용자 스킨에만 적용됩니다. 고른 이미지는 " + str(SKINS) + " 에 복사해 둡니다.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        v.addWidget(hint)
        b = QPushButton("닫기")
        b.clicked.connect(self.accept)
        v.addWidget(b, 0, Qt.AlignRight)
        self.refresh()

    def _title(self, t: str) -> QLabel:
        lab = QLabel(t)
        lab.setObjectName("cardTitle")
        return lab

    def refresh(self):
        c = load_cfg(self.st)
        for btn in self.fit_group.buttons():
            btn.setChecked(btn.property("key") == c["fit"])
        for k, (s, val, unit) in self.sl.items():
            s.blockSignals(True)
            s.setValue(c[k])
            s.blockSignals(False)
            val.setText(f"{c[k]}{unit}" if (k != "blur" or c[k]) else "끔")
        if c["path"] and Path(c["path"]).exists():
            self.preview.setPixmap(QPixmap(c["path"]).scaled(84, 52, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
            self.lbl_name.setText(Path(c["path"]).stem)
            self.lbl_desc.setText("사용자 스킨")
        else:
            self.preview.clear()
            self.lbl_name.setText("기본 스킨")
            self.lbl_desc.setText("Stacy 기본 다크 테마")
        self.lst.clear()
        if not c["recent"]:
            it = QListWidgetItem("아직 사용한 이미지가 없습니다")
            it.setFlags(Qt.NoItemFlags)
            self.lst.addItem(it)
        for pth in c["recent"]:
            it = QListWidgetItem(QIcon(QPixmap(pth).scaled(84, 52, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)), Path(pth).stem)
            it.setData(Qt.UserRole, pth)
            self.lst.addItem(it)
            x = QToolButton()
            x.setText("✕")
            x.setToolTip("목록에서 빼기(사진 파일은 지우지 않습니다)")
            x.clicked.connect(lambda _=False, p=pth: self.remove(p))
            w = QWidget()
            hl = QHBoxLayout(w)
            hl.setContentsMargins(0, 0, 6, 0)
            hl.addStretch()
            hl.addWidget(x)
            self.lst.setItemWidget(it, w)

    def set(self, key, val):
        self.st.setValue(f"skin/{key}", val)
        self.changed.emit()

    def add(self):
        f, _ = QFileDialog.getOpenFileName(self, "스킨 사진 고르기", "", "사진 (*.jpg *.jpeg *.png *.webp *.bmp)")
        if not f:
            return
        if QPixmap(f).isNull():
            self.win.log(f"스킨: 사진을 열 수 없습니다: {f}")
            return
        SKINS.mkdir(parents=True, exist_ok=True)
        dst = SKINS / f"{hashlib.sha1(f.encode()).hexdigest()[:8]}_{Path(f).name}"
        if not dst.exists():
            shutil.copy2(f, dst)
        self.apply(str(dst))

    def apply(self, pth: str):
        c = load_cfg(self.st)
        if pth:
            c["recent"] = ([pth] + [r for r in c["recent"] if r != pth])[:20]
            self.st.setValue("skin/recent", c["recent"])
        self.set("path", pth)
        self.refresh()

    def remove(self, pth: str):
        c = load_cfg(self.st)
        self.st.setValue("skin/recent", [r for r in c["recent"] if r != pth])
        if c["path"] == pth:
            self.set("path", "")
        self.refresh()
