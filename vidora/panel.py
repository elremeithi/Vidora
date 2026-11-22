"""Control panel (Alt+G): picture sliders, 10-band audio equalizer and A/V sync in one window.

Non-modal, so it can stay open beside the video while you adjust things live.
"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QGridLayout,
                               QHBoxLayout, QLabel, QPushButton, QSlider, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

from .engine import EQ_LABELS, EQ_PRESETS

PICTURE = [("brightness", "Brightness"), ("contrast", "Contrast"), ("saturation", "Saturation"),
           ("hue", "Hue"), ("gamma", "Gamma")]


def _hslider(lo, hi):
    s = QSlider(Qt.Horizontal)
    s.setRange(lo, hi)
    s.setFocusPolicy(Qt.NoFocus)
    return s


class ControlPanel(QDialog):
    def __init__(self, mw):
        super().__init__(mw)
        self.mw = mw
        self.e = mw.engine
        self.s = mw.s
        self._loading = False
        self.setWindowTitle("Control Panel")
        self.setModal(False)
        self.resize(560, 420)
        tabs = QTabWidget()
        tabs.addTab(self._picture_tab(), "Picture")
        tabs.addTab(self._audio_tab(), "Audio")
        tabs.addTab(self._sync_tab(), "Sync")
        self.tabs = tabs
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addLayout(bottom)
        # Values can also change from the keyboard (Q/W, -/=, ...) while the panel is open.
        self._refresh_timer = QTimer(self, interval=500, timeout=self.refresh)

    def showEvent(self, e):
        self.refresh()
        self._refresh_timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._refresh_timer.stop()
        super().hideEvent(e)

    # -- picture ----------------------------------------------------------------------------
    def _picture_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        self.pic = {}
        for row, (prop, label) in enumerate(PICTURE):
            s = _hslider(-100, 100)
            val = QLabel("0")
            val.setMinimumWidth(36)
            s.valueChanged.connect(lambda v, p=prop, l=val: self._set_pic(p, v, l))
            g.addWidget(QLabel(label), row, 0)
            g.addWidget(s, row, 1)
            g.addWidget(val, row, 2)
            self.pic[prop] = (s, val)
        r = len(PICTURE)
        reset = QPushButton("Reset Picture")
        reset.clicked.connect(lambda: (self.mw.picture_reset(), self.refresh()))
        g.addWidget(reset, r, 1, alignment=Qt.AlignLeft)
        self.sharpen = QCheckBox("Sharpen")
        self.sharpen.toggled.connect(lambda on: self._guard(self.mw.set_sharpen, on))
        self.denoise = QCheckBox("Denoise")
        self.denoise.toggled.connect(lambda on: self._guard(self.mw.set_denoise, on))
        self.deint = QCheckBox("Deinterlace")
        self.deint.toggled.connect(lambda on: self._guard(lambda v: self.e.set("deinterlace", v), on))
        self.smooth = QCheckBox("Smooth motion (frame interpolation)")
        self.smooth.toggled.connect(lambda on: self._guard(self.mw.set_smooth_motion, on))
        g.addWidget(self.sharpen, r + 1, 0, 1, 2)
        g.addWidget(self.denoise, r + 2, 0, 1, 2)
        g.addWidget(self.deint, r + 3, 0, 1, 2)
        g.addWidget(self.smooth, r + 4, 0, 1, 3)
        hint = QLabel("Sharpen and denoise run on the CPU, so hardware decoding switches to copy-back mode.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #A0A0A0;")
        g.addWidget(hint, r + 5, 0, 1, 3)
        g.setRowStretch(r + 6, 1)
        return w

    def _set_pic(self, prop, v, label):
        label.setText(f"{v:+d}" if v else "0")
        if not self._loading:
            self.e.set(prop, int(v))

    # -- audio ------------------------------------------------------------------------------
    def _audio_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        top = QHBoxLayout()
        self.eq_on = QCheckBox("Equalizer")
        self.eq_on.toggled.connect(lambda on: self._eq_changed())
        self.preset = QComboBox()
        self.preset.addItem("Custom")
        self.preset.addItems(list(EQ_PRESETS))
        self.preset.currentTextChanged.connect(self._apply_preset)
        top.addWidget(self.eq_on)
        top.addStretch(1)
        top.addWidget(QLabel("Preset:"))
        top.addWidget(self.preset)
        v.addLayout(top)

        bands = QGridLayout()
        self.bands = []
        self.preamp = QSlider(Qt.Vertical)
        self.preamp.setRange(-120, 120)  # tenths of a dB
        self.preamp.setFocusPolicy(Qt.NoFocus)
        self.preamp.valueChanged.connect(lambda _: self._eq_changed())
        self.preamp_val = QLabel("0")
        bands.addWidget(self.preamp_val, 0, 0, alignment=Qt.AlignHCenter)
        bands.addWidget(self.preamp, 1, 0, alignment=Qt.AlignHCenter)
        bands.addWidget(QLabel("Pre"), 2, 0, alignment=Qt.AlignHCenter)
        for i, name in enumerate(EQ_LABELS):
            s = QSlider(Qt.Vertical)
            s.setRange(-120, 120)
            s.setFocusPolicy(Qt.NoFocus)
            s.setMinimumHeight(140)
            val = QLabel("0")
            s.valueChanged.connect(lambda _, i=i: self._band_moved(i))
            bands.addWidget(val, 0, i + 1, alignment=Qt.AlignHCenter)
            bands.addWidget(s, 1, i + 1, alignment=Qt.AlignHCenter)
            bands.addWidget(QLabel(name), 2, i + 1, alignment=Qt.AlignHCenter)
            self.bands.append((s, val))
        v.addLayout(bands)
        reset = QPushButton("Flat")
        reset.clicked.connect(lambda: self.preset.setCurrentText("Flat"))
        row = QHBoxLayout()
        row.addWidget(QLabel("Range ±12 dB"))
        row.addStretch(1)
        row.addWidget(reset)
        v.addLayout(row)

        self.norm = QCheckBox("Normalize loudness")
        self.norm.toggled.connect(lambda on: self._guard(self._set_norm, on))
        self.downmix = QCheckBox("Downmix to stereo (for headphones / 2 speakers)")
        self.downmix.toggled.connect(lambda on: self._guard(self.mw.set_downmix, on))
        v.addWidget(self.norm)
        v.addWidget(self.downmix)
        dev = QHBoxLayout()
        dev.addWidget(QLabel("Output device:"))
        self.device = QComboBox()
        self.device.activated.connect(lambda _: self._guard(self.mw.set_audio_device,
                                                            self.device.currentData()))
        dev.addWidget(self.device, 1)
        v.addLayout(dev)
        return w

    def _band_moved(self, i):
        s, val = self.bands[i]
        val.setText(f"{s.value() / 10:+.0f}" if s.value() else "0")
        if not self._loading:
            self.preset.blockSignals(True)
            self.preset.setCurrentText("Custom")
            self.preset.blockSignals(False)
            self._eq_changed()

    def _apply_preset(self, name):
        if self._loading or name not in EQ_PRESETS:
            return  # refresh() only re-labels the combo; it must not apply anything
        self._loading = True
        for (s, val), g in zip(self.bands, EQ_PRESETS[name]):
            s.setValue(int(g * 10))
            val.setText(f"{g:+d}" if g else "0")
        self._loading = False
        if not self.eq_on.isChecked() and name != "Flat":
            self.eq_on.setChecked(True)  # triggers _eq_changed
        else:
            self._eq_changed()

    def _eq_changed(self):
        self.preamp_val.setText(f"{self.preamp.value() / 10:+.0f}" if self.preamp.value() else "0")
        if self._loading:
            return
        gains = [s.value() / 10 for s, _ in self.bands]
        self.mw.set_equalizer(self.eq_on.isChecked(), gains, self.preamp.value() / 10)

    def _set_norm(self, on):
        if bool(self.s["normalize"]) != on:
            self.mw.toggle_normalize()

    # -- sync -------------------------------------------------------------------------------
    def _sync_tab(self):
        w = QWidget()
        g = QGridLayout(w)

        def spin(lo, hi, step, suffix):
            sp = QSpinBox()
            sp.setRange(lo, hi)
            sp.setSingleStep(step)
            sp.setSuffix(suffix)
            return sp

        self.sub_delay = spin(-600000, 600000, 100, " ms")
        self.sub_delay.valueChanged.connect(lambda v: self._guard(lambda x: self.e.set("sub-delay", x / 1000), v))
        self.audio_delay = spin(-600000, 600000, 50, " ms")
        self.audio_delay.valueChanged.connect(lambda v: self._guard(lambda x: self.e.set("audio-delay", x / 1000), v))
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.1, 8.0)
        self.speed.setSingleStep(0.05)
        self.speed.setDecimals(2)
        self.speed.setSuffix(" x")
        self.speed.valueChanged.connect(lambda v: self._guard(lambda x: self.e.set("speed", x), v))
        rows = [("Subtitle delay:", self.sub_delay, "sub-delay", 0.0),
                ("Audio delay:", self.audio_delay, "audio-delay", 0.0),
                ("Playback speed:", self.speed, "speed", 1.0)]
        for r, (label, widget, prop, default) in enumerate(rows):
            g.addWidget(QLabel(label), r, 0)
            g.addWidget(widget, r, 1)
            b = QPushButton("Reset")
            b.clicked.connect(lambda _=False, p=prop, d=default: (self.e.set(p, d), self.refresh()))
            g.addWidget(b, r, 2)
        hint = QLabel("Positive subtitle delay shows subtitles later; positive audio delay plays sound later.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #A0A0A0;")
        g.addWidget(hint, len(rows), 0, 1, 3)
        g.setRowStretch(len(rows) + 1, 1)
        g.setColumnStretch(1, 1)
        return w

    # -- shared -----------------------------------------------------------------------------
    def _guard(self, fn, value):
        if not self._loading:
            fn(value)

    def refresh(self):
        """Pull current values from mpv/settings without triggering change handlers."""
        if self._loading:
            return
        self._loading = True
        try:
            for prop, (s, val) in self.pic.items():
                if not s.isSliderDown():
                    v = int(self.e.get(prop, 0) or 0)
                    s.setValue(v)
                    val.setText(f"{v:+d}" if v else "0")
            self.sharpen.setChecked(self.mw._vf_has("sharpen"))
            self.denoise.setChecked(self.mw._vf_has("denoise"))
            d = self.e.get("deinterlace", False)
            self.deint.setChecked(d is True or d == "yes")
            self.smooth.setChecked(bool(self.s["smooth_motion"]))
            if not any(s.isSliderDown() for s, _ in self.bands) and not self.preamp.isSliderDown():
                self.eq_on.setChecked(bool(self.s["eq_enabled"]))
                gains = list(self.s["eq_gains"] or [0.0] * 10)
                for (s, val), gn in zip(self.bands, gains):
                    s.setValue(int(round(gn * 10)))
                    val.setText(f"{gn:+.0f}" if gn else "0")
                self.preamp.setValue(int(round(float(self.s["eq_preamp"]) * 10)))
                self.preamp_val.setText(f"{float(self.s['eq_preamp']):+.0f}" if self.s["eq_preamp"] else "0")
                match = next((n for n, p in EQ_PRESETS.items()
                              if all(abs(a - b) < 0.05 for a, b in zip(p, gains))), "Custom")
                self.preset.setCurrentText(match)
            self.norm.setChecked(bool(self.s["normalize"]))
            self.downmix.setChecked(bool(self.s["downmix_stereo"]))
            devices = self.e.audio_devices()
            if devices != getattr(self, "_devices", None) and not self.device.view().isVisible():
                self._devices = devices
                self.device.clear()
                for name, desc in devices:
                    self.device.addItem(desc, name)
            i = self.device.findData(self.e.get("audio-device", "auto"))
            if i >= 0:
                self.device.setCurrentIndex(i)
            for widget, prop, scale in ((self.sub_delay, "sub-delay", 1000), (self.audio_delay, "audio-delay", 1000)):
                if not widget.hasFocus():
                    widget.setValue(int(round(float(self.e.get(prop, 0.0) or 0.0) * scale)))
            if not self.speed.hasFocus():
                self.speed.setValue(float(self.e.get("speed", 1.0) or 1.0))
        finally:
            self._loading = False
