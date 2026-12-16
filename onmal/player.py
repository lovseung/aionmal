"""오른쪽 재생 플레이어: 영상 위에 원문/번역 자막을 겹쳐 보여 주고, 아래에 팟플레이어식 조작 막대를 둔다.
- 영상은 QGraphicsVideoItem 에 그린다(QVideoWidget 위에는 다른 위젯이 겹쳐 보이지 않는 경우가 있음).
- 재생 위치가 바뀌면 지금 자막 줄 번호를 알린다(가운데 표 강조). 표의 줄을 누르면 그 시각으로 간다.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSizeF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import (QFrame, QGraphicsItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QMenu,
                               QSlider, QToolButton, QVBoxLayout, QWidget)

from . import media

YELLOW = "#F5C400"
BAR_STYLE = f"""
#pbar {{ background: #1A1A1A; border-top: 1px solid #2A2A2A; }}
#pbar QToolButton {{ background: transparent; border: none; color: #D0D0D0; font-size: 15px; padding: 4px 8px; min-width: 22px; }}
#pbar QToolButton:hover {{ background: #2C2C2C; border-radius: 4px; }}
#pbar QToolButton:checked {{ color: {YELLOW}; }}
#pbar QToolButton#psub {{ min-width: 40px; font-size: 13px; }}
#pbar QToolButton::menu-indicator {{ image: none; }}
#ptime {{ color: #E0E0E0; font-family: Consolas; font-size: 12px; }}
#ptimeTotal {{ color: #8A8A8A; font-family: Consolas; font-size: 12px; }}
#ptag {{ background: #2E2E2E; color: #9A9A9A; border-radius: 2px; padding: 0 4px; font-size: 11px; }}
#pbar QSlider::groove:horizontal {{ height: 3px; background: #3A3A3A; }}
#pbar QSlider::sub-page:horizontal {{ background: {YELLOW}; }}
#pbar QSlider::handle:horizontal {{ background: #FFFFFF; width: 10px; height: 10px; margin: -4px 0; border-radius: 5px; }}
"""


def icon(kind: str, color: str = "#D8D8D8") -> "QIcon":
    """팟플레이어처럼 단색 아이콘을 직접 그린다(표준 아이콘은 어두운 막대에서 안 보이고, 그림 문자는 컬러 이모지가 됨)."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QIcon, QPixmap, QPolygonF
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))

    def tri(x0, x1, y0=7, y1=25):
        p.drawPolygon(QPolygonF([QPointF(x0, y0), QPointF(x1, (y0 + y1) / 2), QPointF(x0, y1)]))
    if kind == "play":
        tri(10, 25)
    elif kind == "pause":
        p.drawRect(9, 7, 5, 18)
        p.drawRect(18, 7, 5, 18)
    elif kind == "stop":
        p.drawRect(9, 9, 14, 14)
    elif kind == "prev":
        p.drawRect(8, 8, 3, 16)
        p.drawPolygon(QPolygonF([QPointF(24, 8), QPointF(11, 16), QPointF(24, 24)]))
    elif kind == "next":
        tri(8, 21, 8, 24)
        p.drawRect(21, 8, 3, 16)
    elif kind == "eject":
        p.drawPolygon(QPolygonF([QPointF(16, 8), QPointF(25, 18), QPointF(7, 18)]))
        p.drawRect(7, 21, 18, 3)
    elif kind in ("vol", "mute"):
        p.drawPolygon(QPolygonF([QPointF(6, 12), QPointF(11, 12), QPointF(17, 7), QPointF(17, 25), QPointF(11, 20), QPointF(6, 20)]))
        pen = QPen(QColor(color), 2)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        if kind == "vol":
            p.drawArc(14, 10, 8, 12, -60 * 16, 120 * 16)
            p.drawArc(15, 6, 12, 20, -60 * 16, 120 * 16)
        else:
            p.drawLine(20, 12, 27, 20)
            p.drawLine(27, 12, 20, 20)
    p.end()
    return QIcon(pm)


def hms(ms: int) -> str:
    s = max(ms, 0) // 1000
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def hms_ms(ms: int) -> str:
    return f"{hms(ms)}.{max(ms, 0) % 1000:03d}"


class SubtitleItem(QGraphicsItem):
    """검은 테두리 흰 글자 자막(영상 아래쪽 가운데). 줄바꿈 지원."""

    def __init__(self):
        super().__init__()
        self.text, self.rect, self.size, self.color = "", QRectF(0, 0, 640, 360), 26, QColor("#FFFFFF")
        self.setZValue(10)

    def set(self, text: str, rect: QRectF, size: int):
        self.prepareGeometryChange()
        self.text, self.rect, self.size = text, rect, size
        self.update()

    def boundingRect(self):
        return self.rect

    def paint(self, p: QPainter, *_):
        if not self.text:
            return
        f = QFont("Malgun Gothic", 1, QFont.Bold)
        f.setPixelSize(max(int(self.size * self.rect.height() / 540), 12))   # 영상 높이에 비례
        fm = QFontMetricsF(f)
        lines = self.text.split("\n")
        y = self.rect.bottom() - self.rect.height() * 0.06 - fm.height() * (len(lines) - 1) - fm.descent()
        path = QPainterPath()
        for ln in lines:
            path.addText(self.rect.center().x() - fm.horizontalAdvance(ln) / 2, y, f, ln)
            y += fm.height()
        p.setRenderHint(QPainter.Antialiasing)
        p.strokePath(path, QPen(QColor(0, 0, 0, 230), max(f.pixelSize() / 7, 2.5), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.fillPath(path, self.color)


class VideoView(QGraphicsView):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setStyleSheet("background: #000; border: none;")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.video = QGraphicsVideoItem()
        self.scene().addItem(self.video)
        self.sub = SubtitleItem()
        self.scene().addItem(self.sub)
        self.note = self.scene().addText("")
        self.note.setDefaultTextColor(QColor("#777777"))
        self.note.setFont(QFont("Malgun Gothic", 11))
        self.video.nativeSizeChanged.connect(lambda *_: self.fit())

    def fit(self):
        r = QRectF(0, 0, max(self.viewport().width(), 1), max(self.viewport().height(), 1))
        self.scene().setSceneRect(r)
        self.video.setSize(QSizeF(r.width(), r.height()))       # 비율 유지는 QGraphicsVideoItem 이 함(KeepAspectRatio)
        self.note.setPos(r.center().x() - self.note.boundingRect().width() / 2, r.center().y() - 12)
        self.sub.set(self.sub.text, r, self.sub.size)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def mousePressEvent(self, e):
        self.clicked.emit()


class Player(QWidget):
    rowChanged = Signal(int)          # 지금 재생 중인 자막 줄(-1 = 없음)
    setStartHere = Signal(int, float)  # (줄, 초) 지금 위치를 그 줄 시작으로
    setEndHere = Signal(int, float)

    MODES = [("tr", "번역"), ("text", "원문"), ("both", "원문+번역"), ("off", "끔")]

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.segs: list[dict] = []
        self.row = -1
        self.path = ""
        self.loop: tuple[float, float] | None = None   # 구간 반복 (시작, 끝) 초
        self.mode = settings.value("player/mode", "tr")
        self.size = int(settings.value("player/size", 26))
        self.mp = QMediaPlayer(self)
        self.ao = QAudioOutput(self)
        self.mp.setAudioOutput(self.ao)
        self.ao.setVolume(float(settings.value("player/volume", 0.8)))
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.view = VideoView()
        self.view.clicked.connect(self.toggle)
        self.mp.setVideoOutput(self.view.video)
        v.addWidget(self.view, 1)
        v.addWidget(self._bar())
        self.mp.positionChanged.connect(self.on_pos)
        self.mp.durationChanged.connect(lambda d: (self.seek.setRange(0, d), self.on_pos(self.mp.position())))
        self.mp.playbackStateChanged.connect(self.on_state)
        self.mp.errorOccurred.connect(lambda _e, msg: self.view.note.setPlainText("재생할 수 없는 파일입니다: " + msg))
        self.setFocusPolicy(Qt.StrongFocus)
        self.set_note("파일을 고르면 여기에서 재생됩니다")

    # ---------- 조작 막대 ----------
    def _btn(self, text: str, tip: str, fn=None, checkable=False, icon=None) -> QToolButton:
        b = QToolButton()
        if icon is not None:
            b.setIcon(globals()["icon"](icon))
        else:
            b.setText(text)
        b.setToolTip(tip)
        b.setCheckable(checkable)
        if fn:
            b.clicked.connect(fn)
        return b

    def _bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("pbar")
        bar.setStyleSheet(BAR_STYLE)
        v = QVBoxLayout(bar)
        v.setContentsMargins(8, 4, 8, 4)
        v.setSpacing(2)
        top = QHBoxLayout()
        self.seek = QSlider(Qt.Horizontal)
        self.seek.setToolTip("<b>재생 위치</b><br>끌거나 눌러서 원하는 곳으로 이동합니다.<br>예) 막대 가운데를 누르면 영상 절반 지점부터 재생")
        self.seek.sliderMoved.connect(self.mp.setPosition)
        self.seek.sliderPressed.connect(lambda: self.mp.setPosition(self.seek.value()))
        top.addWidget(self.seek, 1)
        top.addSpacing(10)
        self.b_mute = self._btn("", "<b>소리 끄기/켜기</b>", self.toggle_mute, True, "vol")
        top.addWidget(self.b_mute)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setFixedWidth(80)
        self.vol.setRange(0, 100)
        self.vol.setValue(int(self.ao.volume() * 100))
        self.vol.setToolTip("<b>음량</b><br>0~100. 마우스 휠로도 바꿀 수 있습니다.")
        self.vol.valueChanged.connect(self.set_volume)
        top.addWidget(self.vol)
        v.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(2)
        self.b_play = self._btn("", "<b>재생 / 일시정지</b> (Space)<br>영상 화면을 눌러도 됩니다.", self.toggle, icon="play")
        row.addWidget(self.b_play)
        row.addWidget(self._btn("", "<b>정지</b><br>처음 위치로 돌아갑니다.", self.stop, icon="stop"))
        row.addWidget(self._btn("", "<b>이전 자막</b> (PgUp)<br>앞 자막 줄의 시작으로 갑니다.", lambda: self.jump(-1), icon="prev"))
        row.addWidget(self._btn("", "<b>다음 자막</b> (PgDn)<br>다음 자막 줄의 시작으로 갑니다.", lambda: self.jump(1), icon="next"))
        row.addWidget(self._btn("", "<b>닫기</b><br>재생 중인 파일을 닫습니다(파일은 그대로).", self.unload, icon="eject"))
        row.addSpacing(8)
        self.lbl_t = QLabel("00:00:00.000")
        self.lbl_t.setObjectName("ptime")
        self.lbl_d = QLabel(" / 00:00:00")
        self.lbl_d.setObjectName("ptimeTotal")
        f = QFont("Consolas")                           # 스타일(#ptime)과 같은 글꼴로 재야 좁은 창에서 시각이 잘리지 않음
        f.setPixelSize(12)
        fm = QFontMetrics(f)
        self.lbl_t.setMinimumWidth(fm.horizontalAdvance("00:00:00.000") + 6)
        self.lbl_d.setMinimumWidth(fm.horizontalAdvance(" / 00:00:00") + 6)
        row.addWidget(self.lbl_t)
        row.addWidget(self.lbl_d)
        row.addSpacing(6)
        self.tags = QHBoxLayout()
        self.tags.setSpacing(3)
        row.addLayout(self.tags)
        row.addStretch()
        self.b_sub = self._btn("自", "", self.cycle_mode, True)
        self.b_sub.setText("자막")
        self.b_sub.setObjectName("psub")
        self.b_sub.setChecked(self.mode != "off")
        self._sub_tip()
        row.addWidget(self.b_sub)
        self.b_set = self._btn("⚙", "<b>자막 설정</b><br>글자 크기를 바꿉니다.")
        m = QMenu(self)
        for label, sz in (("작게", 20), ("보통", 26), ("크게", 34), ("아주 크게", 44)):
            a = QAction(label, self, checkable=True)
            a.setChecked(sz == self.size)
            a.triggered.connect(lambda _=False, s=sz: self.set_size(s))
            m.addAction(a)
        self.size_menu = m
        self.b_set.setMenu(m)
        self.b_set.setPopupMode(QToolButton.InstantPopup)
        row.addWidget(self.b_set)
        self.b_menu = self._btn("≡", "<b>재생 메뉴</b><br>재생 속도, 자막 시각 고치기")
        mm = QMenu(self)
        for r in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
            a = QAction(f"재생 속도 {r}배", self)
            a.triggered.connect(lambda _=False, x=r: self.mp.setPlaybackRate(x))
            mm.addAction(a)
        mm.addSeparator()
        a = QAction("지금 위치를 현재 자막 시작으로  (Ctrl+[)", self)
        a.setToolTip("싱크가 어긋난 줄을 고칠 때: 대사가 들리는 순간 누르면 그 줄 시작 시각이 지금 위치로 바뀝니다.")
        a.triggered.connect(lambda: self.mark_here(True))
        mm.addAction(a)
        a = QAction("지금 위치를 현재 자막 끝으로  (Ctrl+])", self)
        a.triggered.connect(lambda: self.mark_here(False))
        mm.addAction(a)
        self.b_menu.setMenu(mm)
        self.b_menu.setPopupMode(QToolButton.InstantPopup)
        row.addWidget(self.b_menu)
        v.addLayout(row)
        return bar

    def _sub_tip(self):
        name = dict(self.MODES)[self.mode]
        self.b_sub.setToolTip(f"<b>자막 표시: {name}</b><br>누를 때마다 번역 → 원문 → 원문+번역 → 끔 순서로 바뀝니다.")

    # ---------- 동작 ----------
    def set_note(self, text: str):
        self.view.note.setPlainText(text)
        self.view.fit()

    def load(self, path: str | None):
        if (path or "") == self.path:
            return
        self.mp.stop()
        self.path = path or ""
        while self.tags.count():
            w = self.tags.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not path:
            self.mp.setSource(QUrl())
            self.set_note("파일을 고르면 여기에서 재생됩니다")
            return
        self.mp.setSource(QUrl.fromLocalFile(path))
        self.set_note("" if Path(path).suffix.lower() not in (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma", ".mka")
                      else "♪ 음성 파일")
        QTimer.singleShot(0, lambda p=path: self._tags(p))

    def _tags(self, path: str):
        if path != self.path:
            return
        for t in media.info(path):
            lab = QLabel(t)
            lab.setObjectName("ptag")
            self.tags.addWidget(lab)

    def unload(self):
        self.load(None)

    def set_segments(self, segs: list[dict]):
        self.segs = segs or []
        self.row = -2
        self.on_pos(self.mp.position())

    def toggle(self):
        if not self.path:
            return
        self.mp.pause() if self.mp.playbackState() == QMediaPlayer.PlayingState else self.mp.play()

    def stop(self):
        self.mp.stop()
        self.mp.setPosition(0)

    def seek_to(self, sec: float, play: bool = True):
        if not self.path:
            return
        self.mp.setPosition(int(sec * 1000))
        if play:
            self.mp.play()
        elif self.mp.playbackState() == QMediaPlayer.StoppedState:
            self.mp.pause()                              # 정지 상태(파일을 연 직후)에서는 위치를 옮겨도 화면이 안 바뀜 → 일시 멈춤으로 바꿔 그 자리 화면을 그림

    def jump(self, d: int):
        if not self.segs:
            return
        cur = self.row if self.row >= 0 else self.find(self.mp.position() / 1000)
        i = min(max((cur if cur >= 0 else -1) + d, 0), len(self.segs) - 1)
        self.seek_to(self.segs[i]["start"])

    def fps(self) -> float:
        """영상 프레임 수(초당). 영상 정보에 없으면 30."""
        try:
            v = float(self.mp.metaData().value(QMediaMetaData.Key.VideoFrameRate) or 0)
        except (TypeError, ValueError):
            v = 0
        return v if 1 <= v <= 240 else 30.0

    def mark_here(self, start: bool):
        if self.row >= 0 or self.segs:
            r = self.row if self.row >= 0 else self.find(self.mp.position() / 1000, nearest=True)
            if r >= 0:
                (self.setStartHere if start else self.setEndHere).emit(r, self.mp.position() / 1000)

    def cycle_mode(self):
        keys = [k for k, _ in self.MODES]
        self.mode = keys[(keys.index(self.mode) + 1) % len(keys)]
        self.settings.setValue("player/mode", self.mode)
        self.b_sub.setChecked(self.mode != "off")
        self._sub_tip()
        self.row = -2
        self.on_pos(self.mp.position())

    def set_size(self, s: int):
        self.size = s
        self.settings.setValue("player/size", s)
        for a, sz in zip(self.size_menu.actions(), (20, 26, 34, 44)):
            a.setChecked(sz == s)
        self.row = -2
        self.on_pos(self.mp.position())

    def set_volume(self, v: int):
        self.ao.setVolume(v / 100)
        self.settings.setValue("player/volume", v / 100)

    def toggle_mute(self):
        self.ao.setMuted(self.b_mute.isChecked())
        self.b_mute.setIcon(icon("mute" if self.b_mute.isChecked() else "vol"))

    def find(self, t: float, nearest: bool = False) -> int:
        for i, s in enumerate(self.segs):
            if s["start"] <= t < s["end"]:
                return i
        if nearest and self.segs:
            return min(range(len(self.segs)), key=lambda i: abs(self.segs[i]["start"] - t))
        return -1

    def text_of(self, s: dict) -> str:
        if self.mode == "off":
            return ""
        if self.mode == "both":
            return "\n".join(x for x in ((s.get("text") or "").strip(), (s.get("tr") or "").strip()) if x)
        return (s.get(self.mode) or "").strip() or ((s.get("text") or "").strip() if self.mode == "tr" else "")

    def on_pos(self, ms: int):
        if self.loop and ms >= self.loop[1] * 1000 and self.mp.playbackState() == QMediaPlayer.PlayingState:
            self.mp.setPosition(int(self.loop[0] * 1000))
            return
        if not self.seek.isSliderDown():
            self.seek.setValue(ms)
        self.lbl_t.setText(hms_ms(ms))
        self.lbl_d.setText(" / " + hms(self.mp.duration()))
        r = self.find(ms / 1000)
        if r != self.row:
            self.row = r
            self.view.sub.set(self.text_of(self.segs[r]) if r >= 0 else "", self.view.sceneRect(), self.size)
            self.rowChanged.emit(r)

    def on_state(self, st):
        self.b_play.setIcon(icon("pause" if st == QMediaPlayer.PlayingState else "play"))

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Space:
            self.toggle()
        elif k == Qt.Key_Left:
            self.mp.setPosition(max(self.mp.position() - 5000, 0))
        elif k == Qt.Key_Right:
            self.mp.setPosition(self.mp.position() + 5000)
        elif k == Qt.Key_PageUp:
            self.jump(-1)
        elif k == Qt.Key_PageDown:
            self.jump(1)
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        self.vol.setValue(self.vol.value() + (5 if e.angleDelta().y() > 0 else -5))
