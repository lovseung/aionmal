"""싱크 보정 결과 창: 줄마다 지금 시각 ↔ 제안 시각을 비교해 듣고, 고른 줄만 적용(되돌리기 한 번). 글자는 바꾸지 않는다.
긴 번역 나누기 제안도 같은 표에 나온다(원문은 실제 말이 쉬는 곳에서, 번역은 AI 또는 띄어쓰기로 — 글자 그대로)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import edit, sync

ALIGNER_NAMES = {"w2v": "wav2vec2 (영·일 추천)", "qwen": "Qwen3-ForcedAligner", "mfa": "MFA (느림, 처음 준비 30초 이상)"}


def ts(t: float) -> str:
    m, s = divmod(max(t, 0.0), 60)
    return f"{int(m // 60)}:{int(m % 60):02d}:{s:06.3f}"


class SyncDialog(QDialog):
    def __init__(self, win, res: dict, rows: list[int]):
        super().__init__(win)
        self.win, self.res, self.rows = win, res, rows
        self.setWindowTitle("싱크 보정 — 원본 음성 기준")
        self.resize(1100, 620)
        lay = QVBoxLayout(self)
        props, splits = res["props"], res["splits"]
        n_ok = sum(1 for p in props if p["new"] and not p["change"])
        low = [p for p in props if p["new"] and p["conf"] < sync.LOW_CONF]
        off = res.get("av_offset")
        head = QLabel(f"<b>{len(props)}줄</b>을 원본 음성에 맞춰 봤습니다 · 이미 맞음 {n_ok}줄(바꾸지 않음) · "
                      f"바꿀 줄 {sum(p['change'] for p in props)} · <span style='color:#E0A030'>⚠ 확인 필요 {len(low)}</span> · "
                      f"정렬 못 함 {sum(1 for p in props if not p['new'])} · 긴 번역 나누기 {len(splits)}"
                      + (f"<br><span style='color:#E0A030'>⚠ 이 파일은 영상과 음성의 시작이 {off * 1000:+.0f}ms 다릅니다.</span>"
                         if off is not None and abs(off) >= 0.04 else ""))
        head.setWordWrap(True)
        head.setToolTip("시각만 바뀌고 원문·번역 글자는 그대로입니다. 체크한 줄만 적용되며 Ctrl+Z 한 번으로 모두 되돌립니다.<br>"
                        "⚠ = 정렬이 실제 말소리와 잘 겹치지 않거나 길이가 크게 달라진 줄(자동 체크 안 함). 들어 보고 고르세요.")
        lay.addWidget(head)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["적용", "#", "종류", "원문", "지금", "제안", "차이 / 내용", "신뢰도"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().hide()
        hh = self.table.horizontalHeader()
        for c, mode in enumerate((QHeaderView.ResizeToContents, QHeaderView.ResizeToContents, QHeaderView.ResizeToContents,
                                  QHeaderView.Stretch, QHeaderView.ResizeToContents, QHeaderView.ResizeToContents,
                                  QHeaderView.Stretch, QHeaderView.ResizeToContents)):
            hh.setSectionResizeMode(c, mode)
        self.items = []
        segs = win.segs()
        for p in props:
            if p["new"] and not p["change"] and p["conf"] >= sync.LOW_CONF:
                continue                                  # 이미 맞는 줄은 보여 주지 않음(그대로 둠)
            s = segs[p["row"]]
            if not p["new"]:
                self.add(None, p["row"], "정렬 못 함", s.get("text", ""), f"{ts(s['start'])} ~ {ts(s['end'])}", "-", p["note"], "")
                continue
            d0, d1 = p["new"][0] - s["start"], p["new"][1] - s["end"]
            warn = p["conf"] < sync.LOW_CONF
            self.add({"kind": "time", **p}, p["row"], "시각" + (" ⚠" if warn else ""), s.get("text", ""),
                     f"{ts(s['start'])} ~ {ts(s['end'])}", f"{ts(p['new'][0])} ~ {ts(p['new'][1])}",
                     f"시작 {d0 * 1000:+.0f}ms · 끝 {d1 * 1000:+.0f}ms" + (f" · {p['note']}" if p["note"] else ""),
                     f"{p['conf']:.0%}", checked=p["change"] and not warn)
        for sp in splits:
            s = segs[sp["row"]]
            a, b = sp["tr_parts"]
            self.add({"kind": "split", **sp}, sp["row"], "나누기", f"{sp['src'][0]} ‖ {sp['src'][1]}",
                     f"번역 {len((s.get('tr') or ''))}자 / {s['end'] - s['start']:.1f}초", f"{ts(sp['t'])} 에서 둘로",
                     f"{a} ‖ {b}  (번역 나눔: {sp.get('by', '')}, 말 쉼 {sp['gap']:.2f}초)", "", checked=True)
        lay.addWidget(self.table, 1)
        self.table.currentCellChanged.connect(lambda r, *_: r >= 0 and self.items[r][1] >= 0 and win.select_row(self.items[r][1]))
        row = QHBoxLayout()

        def btn(text, tip, fn):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
            return b
        btn("▶ 지금 시각으로 듣기", "고른 줄을 지금 자막 시각으로 재생합니다(줄 끝에서 멈춤).", lambda: self.listen(False))
        btn("▶ 제안 시각으로 듣기", "고른 줄을 제안 시각으로 재생합니다. 자막이 말과 맞는지 귀로 확인하세요.", lambda: self.listen(True))
        btn("모두 체크", "표의 모든 제안을 적용 대상으로", lambda: self.check_all(True))
        btn("모두 해제", "적용하지 않음", lambda: self.check_all(False))
        row.addStretch()
        row.addWidget(QLabel("정렬 도구"))
        self.cb_al = QComboBox()
        for k in ("w2v", "qwen", "mfa"):
            if sync.aligner_for(win.sync_lang, k) == k:
                self.cb_al.addItem(ALIGNER_NAMES[k], k)
        self.cb_al.setCurrentIndex(max(self.cb_al.findData(res.get("aligner")), 0))
        self.cb_al.setToolTip("영어·일본어는 wav2vec2 가 비교 시험에서 가장 정확했습니다(작업기록 sync_bench). "
                              "⚠ 줄이 많으면 다른 도구로 ‘다시 정렬’해 보세요.")
        row.addWidget(self.cb_al)
        btn("다시 정렬", "고른 도구로 같은 줄들을 다시 정렬합니다(이 창은 닫힘).", self.realign)
        self.b_apply = btn("체크한 줄 적용", "체크한 제안만 적용합니다. 글자는 바뀌지 않고 Ctrl+Z 한 번으로 되돌립니다.", self.apply)
        btn("닫기", "적용하지 않고 닫기", self.reject)
        lay.addLayout(row)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(lambda: win.player.mp.pause())

    def add(self, data, row, kind, text, cur, new, diff, conf, checked=False):
        r = self.table.rowCount()
        self.table.insertRow(r)
        ck = QTableWidgetItem()
        if data:
            ck.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            ck.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.table.setItem(r, 0, ck)
        for c, v in enumerate((str(row + 1), kind, text, cur, new, diff, conf), 1):
            it = QTableWidgetItem(v)
            it.setToolTip(v)
            self.table.setItem(r, c, it)
        self.items.append((data, row))

    def check_all(self, on: bool):
        for r, (data, _row) in enumerate(self.items):
            if data:
                self.table.item(r, 0).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def listen(self, proposed: bool):
        r = self.table.currentRow()
        if r < 0:
            return
        data, row = self.items[r]
        s = self.win.segs()[row]
        a, b = (data["new"] if proposed and data and data["kind"] == "time" else (s["start"], s["end"]))
        self.win.player.seek_to(max(0.0, a - 0.3), play=True)
        self.timer.start(int((b - a + 0.6) * 1000))

    def realign(self):
        self.win.settings.setValue("sync/aligner", self.cb_al.currentData())
        rows = self.rows
        self.reject()
        QTimer.singleShot(0, lambda: self.win.start_sync(rows))

    def chosen(self):
        return [data for r, (data, _row) in enumerate(self.items) if data and self.table.item(r, 0).checkState() == Qt.Checked]

    def apply(self):
        todo = self.chosen()
        # 뒤 줄부터: 앞 줄의 새 끝이 아직 옮기기 전인 다음 줄 시작에 잘리지 않게(다음 줄이 먼저 제자리로 감)
        times = sorted((d for d in todo if d["kind"] == "time"), key=lambda d: -d["row"])
        splits = sorted((d for d in todo if d["kind"] == "split"), key=lambda d: -d["row"])
        notes: list = []

        def fn(segs, _d):
            for p in times:
                s = segs[p["row"]]
                s.setdefault("orig", [s["start"], s["end"]])      # 원본 시각이 없던 줄(자막 불러오기)은 보정 전 시각을 원본으로
                edit.fit_timing(segs, p["row"], p["new"][0], p["new"][1], notes)
                s["words"] = [list(w) for w in p["words"]]
            for sp in splits:                                     # 뒤 줄부터 나눠 앞 줄 번호가 어긋나지 않게
                tr = segs[sp["row"]].get("tr") or ""
                need, k = len("".join(sp["tr_parts"][0].split())), 0
                for pos, ch in enumerate(tr):                      # 번역 앞부분의 글자 수(공백 빼고)만큼 지난 곳에서 자름
                    if k >= need:
                        break
                    k += not ch.isspace()
                else:
                    pos = len(tr)
                edit.split_seg(segs, sp["row"], sp["text_pos"], pos, sp["t"])
        if todo and self.win.apply(fn, f"싱크 보정 ({len(times)}줄 시각, {len(splits)}줄 나눔)", todo[0]["row"]):
            self.win.fit_log(notes)
            self.win.log(f"싱크 보정 적용: 시각 {len(times)}줄, 긴 번역 나눔 {len(splits)}줄(글자는 그대로). Ctrl+Z 로 되돌릴 수 있습니다.")
            self.accept()
        elif not todo:
            self.reject()
