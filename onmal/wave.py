"""재생 화면 아래 오디오 파형 + 자막 타임라인.

파형: FFmpeg 로 8kHz 모노를 받아 10ms 마다 최소·최대 값 쌍을 만든다(BBC audiowaveform 과 같은 방식). 2시간 영상도 약 3MB,
cache/wave 에 저장해 두 번째부터는 바로 뜬다. 확대·축소는 화면 폭에 맞춰 그 쌍들을 다시 묶어 그린다.
조작: 파형 클릭 = 그 위치로 이동 · 파형(자막 띠 빈 곳 포함) 끌기 = 파형을 잡아 좌우로 밀며 영상과 함께 탐색 · Shift+끌기 = 구간 선택(반복 재생·오디오 편집) · 자막 상자 양 끝 끌기 = 길이 · 가운데 끌기 = 위치
· Ctrl+휠 = 확대/축소 · Alt+휠 = 파형 세로 크기 · 휠 = 앞뒤 이동 · Space = 재생/멈춤. 원본 파일은 읽기만 한다.
"""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QPushButton, QScrollBar, QToolTip, QVBoxLayout, QWidget

from . import edit, media, paths

RATE = 100            # 초당 봉우리 쌍 개수(10ms)
EDGE = 6              # 자막 상자 끝을 잡는 폭(픽셀)
VZOOMS = (0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0)   # 파형 세로 배율(그리기만 바뀜, 시간·자료와 무관)


def peaks_file(path: str) -> Path:
    st = Path(path).stat()
    key = f"{Path(path).resolve()}|{st.st_size}|{int(st.st_mtime)}".lower().encode("utf-8")
    return paths.CACHE / "wave" / (hashlib.sha1(key).hexdigest()[:16] + ".npy")


def compute_peaks(path: str, track: int = 0) -> np.ndarray:
    """(N, 2) int16 [최소, 최대]. 오디오가 없으면 빈 배열."""
    out = peaks_file(path)
    if out.exists():
        return np.load(out)
    p = subprocess.Popen([media.FFMPEG, "-nostdin", "-v", "error", "-i", path, "-map", f"0:a:{track}", "-vn", "-ac", "1",
                          "-ar", "8000", "-f", "s16le", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         creationflags=media.NOWIN)
    step = 8000 // RATE
    chunks, rest = [], b""
    while True:                                          # 한 번에 다 읽지 않고 조금씩(2시간 = 115MB 를 메모리에 올리지 않음)
        buf = p.stdout.read(1 << 20)
        if not buf:
            break
        buf = rest + buf
        n = len(buf) // (2 * step) * (2 * step)
        a = np.frombuffer(buf[:n], dtype=np.int16).reshape(-1, step)
        chunks.append(np.stack([a.min(1), a.max(1)], 1))
        rest = buf[n:]
    p.wait()
    pk = np.concatenate(chunks) if chunks else np.zeros((0, 2), np.int16)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.save(out, pk)
    return pk


class PeakLoader(QThread):
    done = Signal(str, object)

    def __init__(self, path: str):
        super().__init__()
        self.path = path

    def run(self):
        try:
            self.done.emit(self.path, compute_peaks(self.path))
        except Exception:  # noqa: BLE001 — 파형이 없어도 편집은 된다
            self.done.emit(self.path, np.zeros((0, 2), np.int16))


def gain_curve(ops: list[dict], t: np.ndarray) -> np.ndarray:
    """오디오 편집 목록(음량·무음·페이드)을 시각 t 에서의 배율로. 화면 표시와 내보내기가 같은 규칙을 쓴다."""
    g = np.ones_like(t, dtype=np.float32)
    for o in ops:
        a, b = o["start"], o["end"]
        m = (t >= a) & (t < b)
        if o["op"] == "gain":
            g[m] *= 10 ** (o.get("db", 0) / 20)
        elif o["op"] == "mute":
            g[m] = 0
        elif o["op"] == "fade_in":
            g[m] *= (t[m] - a) / max(b - a, 1e-3)
        elif o["op"] == "fade_out":
            g[m] *= (b - t[m]) / max(b - a, 1e-3)
    return g


class Timeline(QWidget):
    seekRequested = Signal(float)
    rowClicked = Signal(int)
    rowDoubleClicked = Signal(int)
    timingChanged = Signal(int, float, float)          # (줄, 새 시작, 새 끝) — 마우스를 놓을 때 한 번
    rangeChanged = Signal(float, float)                # 고른 구간(없으면 -1, -1)
    audioOp = Signal(str, float, float)                # (편집 종류, 시작, 끝) — 메뉴에서 고름
    toggleRequested = Signal()
    timingPreview = Signal(int, float, float)          # 끄는 동안 (줄, 시작, 끝) — 표 시각 칸 실시간 표시용
    scrubbing = Signal(bool)                           # 파형을 끌어 탐색 시작(True)·끝(False)
    deleteRequested = Signal(int)                      # 고른 자막 상자에서 Delete — 표의 줄 삭제와 같은 경로(되돌리기 포함)
    vzoomChanged = Signal(float)                       # 파형 세로 배율이 바뀜(Alt+휠)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(90)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.peaks = np.zeros((0, 2), np.int16)
        self.path = ""
        self.segs: list[dict] = []
        self.ops: list[dict] = []
        self.sel_row = -1
        self.pos = 0.0               # 재생 위치(초)
        self.dur = 0.0
        self.t0, self.span = 0.0, 20.0
        self.range = (-1.0, -1.0)
        self.drag = None             # ("scrub"|"range"|"move"|"start"|"end", 줄, 잡은 시각, 원래 시작, 원래 끝)
        self.preview = None          # 끄는 중인 (줄, 시작, 끝)
        self.preview_prev = None     # 끄는 동안 겹침을 풀려고 줄어들 앞 줄의 끝(edit.fit_timing 과 같은 결과)
        self.loader = None
        self.follow = True
        self._box_live = False
        self.vzoom = 1.0             # 파형 세로 배율

    # ---------- 자료 ----------
    def load(self, path: str | None):
        self.path, self.peaks, self.range = path or "", np.zeros((0, 2), np.int16), (-1.0, -1.0)
        self.t0 = 0.0
        if path:
            self.loader = PeakLoader(path)
            self.loader.done.connect(self._loaded)
            self.loader.start()
        self.update()

    def _loaded(self, path: str, pk):
        if path == self.path:
            self.peaks = pk
            self.dur = max(self.dur, len(pk) / RATE)
            self.update()

    def set_segments(self, segs: list[dict], ops: list[dict] | None = None):
        self.segs, self.ops = segs or [], ops or []
        self.update()

    def set_row(self, r: int):
        self.sel_row = r
        if 0 <= r < len(self.segs):
            s = self.segs[r]
            if not (self.t0 <= s["start"] and s["end"] <= self.t0 + self.span):
                self.t0 = max(0.0, s["start"] - self.span * 0.2)
        self.update()

    def set_pos(self, sec: float, dur: float):
        self.dur = max(dur, len(self.peaks) / RATE)
        if self.drag and self.drag[0] != "range":
            return                   # 끄는 동안 위치선은 마우스가 정한다(늦게 오는 재생 위치 알림으로 튀지 않게)
        self.pos = sec
        if self.follow and self.drag is None and not (self.t0 <= sec <= self.t0 + self.span):
            self.t0 = max(0.0, sec - self.span * 0.1)
        self.update()

    # ---------- 좌표 ----------
    def x_of(self, t: float) -> float:
        return (t - self.t0) / self.span * self.width()

    def t_of(self, x: float) -> float:
        return max(0.0, self.t0 + x / max(self.width(), 1) * self.span)

    def hit(self, x: float, y: float):
        """(줄, 'start'|'end'|'move') 또는 None. 자막 상자는 아래쪽 띠에 있다."""
        if y < self.height() * 0.62:
            return None
        for i, s in enumerate(self.segs):
            xa, xb = self.x_of(s["start"]), self.x_of(s["end"])
            if xa - EDGE <= x <= xb + EDGE:
                if abs(x - xa) <= EDGE:
                    return i, "start"
                if abs(x - xb) <= EDGE:
                    return i, "end"
                if xa < x < xb:
                    return i, "move"
        return None

    # ---------- 그리기 ----------
    def paintEvent(self, _e):
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#101218"))
        wave_h = h * 0.6
        mid = wave_h / 2
        # 고른 구간
        if self.range[0] >= 0:
            p.fillRect(QRectF(self.x_of(self.range[0]), 0, self.x_of(self.range[1]) - self.x_of(self.range[0]), h), QColor(255, 122, 69, 50))
        # 파형
        if len(self.peaks):
            a = int(self.t0 * RATE)
            b = min(len(self.peaks), int((self.t0 + self.span) * RATE) + 1)
            if b > a:
                seg = self.peaks[a:b].astype(np.float32) / 32768
                per = max(1, int(np.ceil(len(seg) / max(w, 1))))
                n = len(seg) // per * per
                if n:
                    mn = seg[:n, 0].reshape(-1, per).min(1)
                    mx = seg[:n, 1].reshape(-1, per).max(1)
                    tt = self.t0 + (np.arange(len(mn)) * per + a - self.t0 * RATE) / RATE
                    if self.ops:
                        g = gain_curve(self.ops, tt)
                        mn, mx = mn * g, mx * g
                    p.setPen(QPen(QColor("#3FA36B"), 1))
                    xs = (np.arange(len(mn)) * per) / max(len(seg), 1) * (b - a) / RATE / self.span * w
                    k = mid * 0.95 * self.vzoom
                    mn, mx = np.clip(mn * k, -mid, mid), np.clip(mx * k, -mid, mid)     # 키운 파형은 칸 안에서 자른다
                    for x, lo, hi in zip(xs, mn, mx):
                        p.drawLine(QPointF(x, mid - hi), QPointF(x, mid - lo))
        else:
            p.setPen(QColor("#555A66"))
            p.drawText(QRectF(0, 0, w, wave_h), Qt.AlignCenter, "파형을 만드는 중…" if self.path and self.loader and self.loader.isRunning()
                       else "파형 없음" if self.path else "파일을 고르면 파형이 나옵니다")
        # 오디오 편집 표시
        for o in self.ops:
            x0, x1 = self.x_of(o["start"]), self.x_of(o["end"])
            if x1 < 0 or x0 > w:
                continue
            p.fillRect(QRectF(x0, 0, x1 - x0, 4), QColor({"mute": "#E06A60", "gain": "#F5C400"}.get(o["op"], "#6AA0E0")))
        # 눈금
        p.setPen(QColor("#555A66"))
        p.setFont(QFont("Consolas", 8))
        step = next(s for s in (0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800) if self.span / s <= 12)
        t = (self.t0 // step) * step
        while t <= self.t0 + self.span:
            x = self.x_of(t)
            p.drawLine(QPointF(x, wave_h - 4), QPointF(x, wave_h))
            m, s = divmod(t, 60)
            p.drawText(QPointF(x + 2, wave_h - 4), f"{int(m // 60)}:{int(m % 60):02d}:{s:04.1f}" if step < 1 else f"{int(m // 60)}:{int(m % 60):02d}:{int(s):02d}")
            t += step
        # 자막 상자
        top, bh = h * 0.64, h * 0.32
        p.setFont(QFont("Malgun Gothic", 8))
        tm = [(s["start"], s["end"]) for s in self.segs]
        if self.preview and 0 <= self.preview[0] < len(tm):
            tm[self.preview[0]] = (self.preview[1], self.preview[2])   # 끄는 중인 시각으로 이웃 상자의 겹침도 같이 표시
            if self.preview_prev is not None and self.preview[0] > 0:
                tm[self.preview[0] - 1] = (tm[self.preview[0] - 1][0], self.preview_prev)
        for i, s in enumerate(self.segs):
            st, en = tm[i]
            x0, x1 = self.x_of(st), self.x_of(en)
            if x1 < 0 or x0 > w:
                continue
            prev_end = tm[i - 1][1] if i > 0 else -1
            nxt_start = tm[i + 1][0] if i + 1 < len(tm) else 1e12
            bad = st < prev_end or en > nxt_start or en <= st
            col = QColor("#8A2E2E") if bad else QColor("#3A3F50")
            if i == self.sel_row:
                col = QColor("#B5532E") if not bad else QColor("#C03A3A")
            r = QRectF(x0, top, max(x1 - x0, 2), bh)
            p.fillRect(r, col)
            p.setPen(QColor("#FF7A45") if i == self.sel_row else QColor("#5A6070"))
            p.drawRect(r)
            p.setPen(QColor("#E6E8EE"))
            txt = (s.get("tr") or s.get("text") or "").replace("\n", " / ")
            p.drawText(r.adjusted(3, 1, -2, 0), Qt.AlignLeft | Qt.AlignTop | Qt.TextSingleLine, f"{i + 1} {txt}")
        # 재생 위치
        x = self.x_of(self.pos)
        p.setPen(QPen(QColor("#F5C400"), 1.5))
        p.drawLine(QPointF(x, 0), QPointF(x, h))
        p.end()

    # ---------- 마우스·키 ----------
    def mousePressEvent(self, e):
        self.setFocus()
        x, y = e.position().x(), e.position().y()
        if e.button() == Qt.RightButton:
            self._menu(e.globalPosition().toPoint(), self.t_of(x))
            return
        if e.button() != Qt.LeftButton:
            return
        hit = self.hit(x, y)
        t = self.t_of(x)
        if hit:
            i, kind = hit
            s = self.segs[i]
            self.drag = (kind, i, t, s["start"], s["end"])
            self.rowClicked.emit(i)
        elif e.modifiers() & Qt.ShiftModifier:
            self.drag = ("range", -1, t, t, t)               # Shift+끌기 = 구간 선택
        else:
            if self.dur > 0:
                t = min(t, self.dur)
            self.drag = ("scrub", -1, t, t, x)               # 자막 상자가 아닌 곳(파형·자막 띠 빈 곳): 클릭 = 그 위치로, 끌기 = 파형을 잡아 끌기
            self.setCursor(Qt.ClosedHandCursor)
            self.scrubbing.emit(True)
            self._pan_to(x)

    def _pan_to(self, x: float):
        """파형을 잡아 끈다: 누른 자리의 위치선 아래로 파형이 지나가고, 그 시각이 재생 위치(끈 만큼 반대로).
        파형 처음·끝에 닿아 더 못 밀면 그때부터 위치선이 움직인다. 위치선 시각 = 누른 시각 - 끈 거리(확대·스크롤과 무관하게 정확)."""
        _k, _i, t_grab, _a, x0 = self.drag
        w = max(self.width(), 1)
        t = max(0.0, t_grab - (x - x0) / w * self.span)
        if self.dur > 0:
            t = min(t, self.dur)
        self.t0 = min(max(t - x0 / w * self.span, 0.0), max(self.dur - self.span, 0.0))
        self.pos = t
        self.seekRequested.emit(t)
        self.update()

    def mouseMoveEvent(self, e):
        x, y = e.position().x(), e.position().y()
        t = self.t_of(x)
        if self.drag is None:
            hit = self.hit(x, y)
            self.setCursor(Qt.SizeHorCursor if hit and hit[1] != "move" else Qt.OpenHandCursor if hit
                           else Qt.IBeamCursor if e.modifiers() & Qt.ShiftModifier else Qt.PointingHandCursor)
            return
        kind, i, t_grab, a, b = self.drag
        if kind == "scrub":
            self._pan_to(x)
            QToolTip.showText(e.globalPosition().toPoint(), hhmmss(self.pos), self)
            return
        if kind == "range":
            if abs(self.x_of(t) - self.x_of(t_grab)) > 3:
                self.range = (min(t, t_grab), max(t, t_grab))
            self.update()
            return
        d = t - t_grab
        na, nb = a, b
        if kind == "move":
            # 길이는 그대로, 앞 줄 끝 ~ 다음 줄 시작 사이에서만(겹치는 쪽으로는 못 감). 이미 겹쳐 있던 줄은 지금 자리에서 더 겹치지만 않게
            lo = max(0.0, min(self.segs[i - 1]["end"], a)) if i > 0 else 0.0
            hi = max(self.segs[i + 1]["start"] - (b - a), a) if i + 1 < len(self.segs) else float("inf")
            na = min(max(a + d, lo), hi)
            nb = na + (b - a)
        elif kind == "start":
            na = min(max(0.0, a + d), b - 0.1)
        elif kind == "end":
            nb = max(b + d, a + 0.1)
        # 놓았을 때 적용될 결과(앞뒤 줄과 겹치지 않게 맞춤)를 그대로 미리 보여 준다. 자리가 없으면 직전 미리보기에 머문다
        lo = max(0, i - 1)
        near = [dict(x) for x in self.segs[lo:i + 2]]
        try:
            edit.fit_timing(near, i - lo, na, nb)
        except ValueError:
            return
        na, nb = near[i - lo]["start"], near[i - lo]["end"]
        self.preview_prev = near[0]["end"] if i > 0 and near[0]["end"] != self.segs[i - 1]["end"] else None
        self.preview = (i, round(na, 3), round(nb, 3))
        if not self._box_live:                       # 실제로 움직이기 시작할 때 한 번: 재생 중이면 잠시 멈춤
            self._box_live = True
            self.scrubbing.emit(True)
        self.pos = nb if kind == "end" else na       # 영상은 조절하는 쪽 시각을 보여 준다(시작·이동 = 시작, 끝 = 끝)
        self.seekRequested.emit(self.pos)
        self.timingPreview.emit(i, *self.preview[1:])
        warn = f" · 앞 줄 끝을 {hhmmss(self.preview_prev)} 로 줄임" if self.preview_prev is not None else ""
        QToolTip.showText(e.globalPosition().toPoint(), f"{i + 1}번  {hhmmss(na)} → {hhmmss(nb)}  ({nb - na:.2f}초){warn}", self)
        self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is None:
            return
        kind, i, t_grab, a, b = self.drag
        if kind == "scrub":
            self._pan_to(e.position().x())                   # 놓은 자리로 한 번 더 맞춘 뒤 끝냄
            self.setCursor(Qt.PointingHandCursor)
            if abs(e.position().x() - self.drag[4]) <= 3 and self.range[0] >= 0 and not self.in_range(t_grab):
                self.range = (-1.0, -1.0)                    # 구간 바깥 빈 곳 클릭(끌지 않음) = 해제. 구간 안쪽 클릭·끌어서 밀기는 유지
                self.rangeChanged.emit(-1.0, -1.0)
            self.drag = None
            self.scrubbing.emit(False)
            self.update()
            return
        self.drag = None
        if self._box_live:
            self._box_live = False
            self.scrubbing.emit(False)
        if kind == "range":
            moved = abs(e.position().x() - self.x_of(t_grab)) > 3   # 끌지 않은 Shift+클릭이 앞서 그린 구간을 다시 확정하지 않게
            if moved and self.range[0] >= 0 and self.range[1] - self.range[0] > 0.05 and abs(self.x_of(self.range[1]) - self.x_of(self.range[0])) > 3:
                self.rangeChanged.emit(*self.range)
            elif not moved and self.in_range(t_grab):
                self.seekRequested.emit(t_grab)              # 구간 안쪽 Shift+클릭 = 구간 유지, 위치만 이동
            else:
                self.range = (-1.0, -1.0)
                self.rangeChanged.emit(-1.0, -1.0)
                self.seekRequested.emit(self.t_of(e.position().x()))
        elif self.preview and (self.preview[1], self.preview[2]) != (a, b):
            _, na, nb = self.preview
            self.preview = None
            self.timingChanged.emit(i, na, nb)
        self.preview = None
        self.preview_prev = None
        self.update()

    def mouseDoubleClickEvent(self, e):
        hit = self.hit(e.position().x(), e.position().y())
        if hit:
            self.rowDoubleClicked.emit(hit[0])

    def set_vzoom(self, z: float):
        z = min(VZOOMS, key=lambda v: abs(v - z))
        if z != self.vzoom:
            self.vzoom = z
            self.vzoomChanged.emit(z)
            self.update()

    def step_vzoom(self, d: int):
        i = min(range(len(VZOOMS)), key=lambda j: abs(VZOOMS[j] - self.vzoom))
        self.set_vzoom(VZOOMS[min(max(i + d, 0), len(VZOOMS) - 1)])

    def wheelEvent(self, e):
        k = e.angleDelta().y() or e.angleDelta().x()        # Windows 는 Alt+휠을 가로 휠(x)로 보낸다
        if e.modifiers() & Qt.AltModifier:                 # 파형 세로 크기만 바꾼다(시간 축·위치는 그대로)
            self.step_vzoom(1 if k > 0 else -1)
            return
        if e.modifiers() & Qt.ControlModifier:             # 마우스 위치를 중심으로 확대·축소
            t = self.t_of(e.position().x())
            self.span = min(max(self.span * (0.8 if k > 0 else 1.25), 1.0), max(self.dur, 30.0))
            self.t0 = max(0.0, t - e.position().x() / max(self.width(), 1) * self.span)
        else:
            self.t0 = max(0.0, self.t0 - (k / 120) * self.span * 0.2)
        self.follow = False
        QTimer.singleShot(4000, lambda: setattr(self, "follow", True))   # 손으로 옮긴 뒤 4초는 재생 위치를 따라가지 않음
        self.update()

    def in_range(self, t: float) -> bool:
        return self.range[0] >= 0 and self.range[0] <= t <= self.range[1]

    def event(self, e):
        # 구간이 있을 때 Esc 는 창의 ‘작업 취소’ 단축키보다 먼저 받아 구간만 지운다
        if e.type() == QEvent.ShortcutOverride and e.key() == Qt.Key_Escape and self.range[0] >= 0:
            e.accept()
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space:
            self.toggleRequested.emit()
        elif e.key() == Qt.Key_Insert and not e.modifiers():
            # 구간이 있으면 그 구간, 없으면 재생 위치부터 2초를 새 자막으로(바로 입력)
            self.audioOp.emit("newrow", *self.range) if self.range[0] >= 0 else self.audioOp.emit("newhere", self.pos, self.pos)
        elif e.key() == Qt.Key_Delete and not e.modifiers() and 0 <= self.sel_row < len(self.segs) and self.drag is None:
            self.deleteRequested.emit(self.sel_row)
        elif e.key() == Qt.Key_Escape:
            self.range = (-1.0, -1.0)
            self.rangeChanged.emit(-1.0, -1.0)
            self.update()
        else:
            super().keyPressEvent(e)

    def _menu(self, gpos, t):
        m = QMenu(self)
        a, b = self.range
        has = a >= 0
        m.addAction("여기로 이동", lambda: self.seekRequested.emit(t))
        m.addSeparator()
        for text, op in (("고른 구간 반복 재생", "loop"), ("반복 재생 끄기", "loop_off"), (None, None),
                         ("고른 구간 소리 +6dB", "gain+6"), ("고른 구간 소리 -6dB", "gain-6"), ("고른 구간 무음", "mute"),
                         ("고른 구간 페이드 인", "fade_in"), ("고른 구간 페이드 아웃", "fade_out"),
                         ("고른 구간 소리 편집 지우기", "clear"), (None, None),
                         ("고른 구간 편집 결과 미리 듣기", "preview"), ("고른 구간을 새 자막으로(바로 입력, Insert)", "newrow")):
            if text is None:
                m.addSeparator()
                continue
            act = m.addAction(text, lambda o=op: self.audioOp.emit(o, *self.range))
            act.setEnabled(has or op == "loop_off")
        if not has:
            m.addSeparator()
            m.addAction("(Shift+끌기로 구간을 먼저 고르세요)").setEnabled(False)
        m.addSeparator()
        m.addAction("여기에 새 자막 추가(2초, 바로 입력)", lambda: self.audioOp.emit("newhere", t, t))
        m.exec(gpos)


def hhmmss(t: float) -> str:
    m, s = divmod(max(t, 0), 60)
    return f"{int(m // 60):02d}:{int(m % 60):02d}:{s:06.3f}"


class WavePanel(QWidget):
    """타임라인 + 가로 스크롤."""

    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.tl = Timeline()
        self.tl.setToolTip("<b>파형 · 자막 타임라인</b><br>파형 클릭: 그 위치로 이동 · 파형을 누른 채 좌우로 끌기: 파형을 잡아 밀며 영상과 함께 탐색<br>"
                           "(왼쪽으로 밀면 앞으로, 오른쪽으로 밀면 뒤로 · 자막 띠의 빈 곳도 같음) · Shift+끌기: 구간 선택(오른쪽 클릭 메뉴로 반복·소리 편집)<br>"
                           "자막 상자 끝 끌기: 시작·끝 조절(다음 줄 시작에서 멈춤, 앞 줄은 0.5초 이상 남으면 끝이 줄어듦) · 가운데 끌기: 길이 그대로 옮기기 · 빨간 상자: 앞뒤 줄과 겹침<br>"
                           "자막 상자 클릭: 그 줄 선택 · Delete: 고른 자막 삭제(Ctrl+Z 로 되돌리기)<br>"
                           "<b>새 자막</b>: Shift+끌기로 구간을 고르고 Insert(또는 오른쪽 클릭 → 고른 구간을 새 자막으로) · 구간 없이 Insert = 재생 위치부터 2초 · "
                           "넣자마자 표의 글자 칸이 열려 바로 입력합니다<br>"
                           "Ctrl+휠: 확대/축소 · Alt+휠: 파형 세로 크기 · 휠: 앞뒤로 · Space: 재생/멈춤 · 구간 바깥 빈 곳 클릭 또는 Esc: 구간 선택 지우기")
        v.addWidget(self.tl, 1)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.bar = QScrollBar(Qt.Horizontal)
        self.bar.valueChanged.connect(self._scrolled)
        row.addWidget(self.bar, 1)
        tip = ("<b>파형 세로 크기</b><br>소리가 작아 파형이 잘 안 보일 때 키웁니다(0.5배~16배). 그리는 크기만 바뀌고 "
               "소리·자막 시간은 바뀌지 않습니다.<br>Alt+휠로도 바꿀 수 있고, 배율 글자를 두 번 누르면 1배로 돌아갑니다. 껐다 켜도 기억합니다.")
        self.b_vdn, self.b_vup = QPushButton("−"), QPushButton("+")
        self.lb_vz = QLabel()
        self.lb_vz.setAlignment(Qt.AlignCenter)
        self.lb_vz.setMinimumWidth(52)
        for wdg in (self.b_vdn, self.lb_vz, self.b_vup):
            wdg.setToolTip(tip)
        for b in (self.b_vdn, self.b_vup):
            b.setFixedSize(22, 18)
            b.setFocusPolicy(Qt.NoFocus)
        self.b_vdn.clicked.connect(lambda: self.tl.step_vzoom(-1))
        self.b_vup.clicked.connect(lambda: self.tl.step_vzoom(1))
        self.lb_vz.mouseDoubleClickEvent = lambda _e: self.tl.set_vzoom(1.0)
        row.addWidget(self.b_vdn)
        row.addWidget(self.lb_vz)
        row.addWidget(self.b_vup)
        v.addLayout(row)
        self.tl.vzoomChanged.connect(self._vzoom_changed)
        try:
            z = float(settings.value("wave/vzoom", 1.0)) if settings else 1.0
        except (TypeError, ValueError):
            z = 1.0
        self.tl.set_vzoom(z)
        self._vzoom_changed(self.tl.vzoom)
        self.t = QTimer(self)
        self.t.timeout.connect(self._sync_bar)
        self.t.start(200)

    def _vzoom_changed(self, z: float):
        self.lb_vz.setText(f"파형 {z:g}배")
        if self.settings is not None:
            self.settings.setValue("wave/vzoom", z)

    def _scrolled(self, v: int):
        if abs(v / 10 - self.tl.t0) > 0.05:
            self.tl.t0 = v / 10
            self.tl.follow = False
            QTimer.singleShot(4000, lambda: setattr(self.tl, "follow", True))
            self.tl.update()

    def _sync_bar(self):
        self.bar.blockSignals(True)
        self.bar.setRange(0, int(max(self.tl.dur - self.tl.span, 0) * 10))
        self.bar.setPageStep(int(self.tl.span * 10))
        self.bar.setValue(int(self.tl.t0 * 10))
        self.bar.blockSignals(False)
