"""Contact sheet ("thumbnail image"): a grid of evenly spaced frames with a file-info header."""

import os

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QProgressDialog, QSpinBox)

from .thumbnailer import Thumbnailer
from .util import display_name, fmt_time


class SheetOptions(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Create Thumbnail Image")
        self.cols = QSpinBox()
        self.cols.setRange(1, 10)
        self.cols.setValue(4)
        self.rows = QSpinBox()
        self.rows.setRange(1, 20)
        self.rows.setValue(5)
        self.width_ = QSpinBox()
        self.width_.setRange(120, 1280)
        self.width_.setSingleStep(40)
        self.width_.setValue(400)
        self.width_.setSuffix(" px")
        f = QFormLayout(self)
        f.addRow("Columns:", self.cols)
        f.addRow("Rows:", self.rows)
        f.addRow("Thumbnail width:", self.width_)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


class ContactSheet(QObject):
    """Grabs frames one after another with its own silent decoder, then paints the sheet."""

    finished = Signal(str)  # saved path, or "" on failure/cancel

    def __init__(self, path, dw, dh, info_lines, cols, rows, width, out_path, parent=None):
        super().__init__(parent)
        self.path, self.cols, self.rows = path, cols, rows
        self.info_lines = info_lines
        self.out_path = out_path
        self.duration = 0.0
        self.times = []
        self.frames = {}
        self.thumbs = Thumbnailer(width=width, parent=self)
        self.thumbs.ready.connect(self._on_frame)
        self.thumbs.set_file(path, dw, dh)
        self._idx = 0
        self._cancelled = False
        self._watchdog = QTimer(self, singleShot=True, interval=4000, timeout=self._skip)

    def start(self, duration):
        if not self.thumbs.active or not duration:
            self.finished.emit("")
            return
        n = self.cols * self.rows
        self.duration = duration
        # Skip the very start/end (often black or credits).
        self.times = [duration * (i + 0.5) / n for i in range(n)]
        QTimer.singleShot(400, self._next)  # let the decoder open the file first

    def cancel(self):
        self._cancelled = True
        self.thumbs.close()
        self.finished.emit("")

    @property
    def progress(self):
        return self._idx

    def _next(self):
        if self._cancelled:
            return
        if self._idx >= len(self.times):
            self._render()
            return
        self._watchdog.start()
        self.thumbs.request(self.times[self._idx])

    def _on_frame(self, t, img):
        if self._cancelled or self._idx >= len(self.times):
            return
        if abs(t - self.times[self._idx]) > 0.01:
            return
        self._watchdog.stop()
        self.frames[self._idx] = img
        self._idx += 1
        self._next()

    def _skip(self):
        self._idx += 1  # this position failed to decode; leave its cell blank
        self._next()

    def _render(self):
        self.thumbs.close()
        tw, th = self.thumbs.size
        gap, header_h = 8, 26 + 20 * len(self.info_lines)
        label_h = 18
        W = self.cols * tw + (self.cols + 1) * gap
        H = header_h + self.rows * (th + label_h) + (self.rows + 1) * gap
        img = QImage(W, H, QImage.Format_RGB32)
        img.fill(QColor("#202020"))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont()
        f.setPixelSize(16)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#F0F0F0"))
        p.drawText(QRectF(gap, gap, W - 2 * gap, 22), Qt.AlignLeft | Qt.AlignVCenter, display_name(self.path))
        f.setBold(False)
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QColor("#A0A0A0"))
        for i, line in enumerate(self.info_lines):
            p.drawText(QRectF(gap, gap + 24 + 20 * i, W - 2 * gap, 18), Qt.AlignLeft | Qt.AlignVCenter, line)
        f.setPixelSize(12)
        p.setFont(f)
        for i, t in enumerate(self.times):
            r, c = divmod(i, self.cols)
            x = gap + c * (tw + gap)
            y = header_h + gap + r * (th + label_h + gap)
            frame = self.frames.get(i)
            if frame is not None:
                p.drawImage(QRectF(x, y, tw, th), frame)
            else:
                p.fillRect(QRectF(x, y, tw, th), QColor("#2B2B2B"))
            p.setPen(QColor("#F0F0F0"))
            p.drawText(QRectF(x, y + th, tw, label_h), Qt.AlignCenter, fmt_time(t, self.duration >= 3600))
        p.end()
        os.makedirs(os.path.dirname(self.out_path), exist_ok=True)
        ok = img.save(self.out_path)
        self.finished.emit(self.out_path if ok else "")


def run_with_progress(parent, sheet: ContactSheet, duration):
    total = sheet.cols * sheet.rows
    dlg = QProgressDialog("Grabbing frames...", "Cancel", 0, total, parent)
    dlg.setWindowTitle("Thumbnail Image")
    dlg.setMinimumDuration(0)
    dlg.setWindowModality(Qt.WindowModal)
    timer = QTimer(dlg, interval=150, timeout=lambda: dlg.setValue(min(sheet.progress, total)))
    timer.start()
    dlg.canceled.connect(sheet.cancel)
    sheet.finished.connect(lambda _: (timer.stop(), dlg.reset(), dlg.deleteLater()))
    sheet.start(duration)
    return dlg
