"""Thin Qt-friendly wrapper around a libmpv handle (python-mpv).

mpv calls property observers on its own thread; everything is forwarded to the Qt main
thread through the ``prop_changed`` signal so the UI never touches widgets off-thread.
"""

import sys

from PySide6.QtCore import QObject, Signal

import mpv

OBSERVED = [
    "pause", "duration", "volume", "mute", "eof-reached", "track-list", "media-title", "path",
    "video-params", "speed", "ab-loop-a", "ab-loop-b", "chapter-list", "idle-active",
    "sub-delay", "audio-delay", "hwdec-current", "seekable",
]


class Engine(QObject):
    prop_changed = Signal(str, object)

    def __init__(self, settings, wid=None, debug=False, parent=None):
        super().__init__(parent)
        self.settings = settings
        pre_init = dict(
            idle="yes",
            keep_open="yes",
            input_default_bindings=False,
            input_vo_keyboard=False,
            input_cursor=False,
            cursor_autohide="no",
            config=bool(settings["load_mpv_config"]),
            ytdl=True,
            osd_level=1,
            osd_duration=1500,
            osd_font_size=32,
            osd_border_size=2,
            hwdec=settings["hwdec"],
        )
        if wid is None:
            pre_init["vo"] = "libmpv"
        else:
            pre_init["wid"] = str(int(wid))
        self.mpv = mpv.MPV(log_handler=self._on_log, loglevel="v" if debug else "warn", **pre_init)
        self._debug = debug
        for name in OBSERVED:
            self.mpv.observe_property(name, self._on_prop)
        self.apply_settings(settings, initial=True)

    # -- plumbing -------------------------------------------------------------------------
    def _on_prop(self, name, value):
        self.prop_changed.emit(name, value)

    def _on_log(self, level, component, message):
        if self._debug or level in ("fatal", "error"):
            sys.stderr.write(f"[mpv/{component}] {level}: {message.rstrip()}\n")

    # Note: python-mpv's mpv["x"] reads/writes "options/x", not the live property, and its
    # attribute API silently swallows some errors, so talk to the property layer directly.
    def get(self, name, default=None):
        try:
            v = self.mpv._get_property(name, mpv.lazy_decoder)
        except Exception:
            return default
        return default if v is None else v

    def set(self, name, value) -> bool:
        try:
            self.mpv._set_property(name, value)
            return True
        except Exception as e:
            if self._debug:
                sys.stderr.write(f"set {name}={value!r} failed: {e}\n")
            return False

    def command(self, *args) -> bool:
        try:
            self.mpv.command(*args)
            return True
        except Exception as e:
            if self._debug:
                sys.stderr.write(f"command {args!r} failed: {e}\n")
            return False

    def osd(self, text: str, ms: int = 1500):
        self.command("show-text", text, ms)

    def terminate(self):
        try:
            self.mpv.terminate()
        except Exception:
            pass

    # -- settings -------------------------------------------------------------------------
    def apply_settings(self, s, initial=False):
        props = {
            "volume-max": float(s["volume_max"]),
            "audio-pitch-correction": bool(s["pitch_correction"]),
            "hr-seek": "yes" if s["precise_seek"] else "default",
            "hwdec": s["hwdec"],
            "sub-auto": s["sub_auto"],
            "slang": s["sub_langs"] or "",
            "alang": s["audio_langs"] or "",
            "sub-font": s["sub_font"],
            "sub-font-size": float(s["sub_font_size"]),
            "sub-color": s["sub_color"],
            "sub-border-color": s["sub_border_color"],
            "sub-border-size": float(s["sub_border_size"]),
            "sub-bold": bool(s["sub_bold"]),
            "sub-pos": int(s["sub_pos"]),
            "sub-scale": float(s["sub_scale"]),
            "sub-ass-override": "force" if s["sub_override_ass"] else "scale",
            "sub-codepage": s["sub_codepage"] or "auto",
            "screenshot-format": s["screenshot_format"],
            "screenshot-template": "%F-%wH.%wM.%wS.%wT-%n",
            "screenshot-directory": s["screenshot_dir"] or _default_shot_dir(),
        }
        if initial:
            props["deinterlace"] = bool(s["deinterlace"])
            if s["remember_volume"]:
                props["volume"] = float(s["volume"])
                props["mute"] = bool(s["muted"])
        props["audio-device"] = s["audio_device"] or "auto"
        props["audio-channels"] = "stereo" if s["downmix_stereo"] else "auto-safe"
        for k, v in props.items():
            self.set(k, v)
        self.set_normalize(bool(s["normalize"]))
        self.set_equalizer(bool(s["eq_enabled"]), s["eq_gains"], float(s["eq_preamp"]))
        self.set_smooth_motion(bool(s["smooth_motion"]))
        self.set("glsl-shaders", [p for p in (s["shaders"] or []) if p])

    def set_normalize(self, on: bool):
        self.command("af", "remove", "@norm")
        if on:
            self.command("af", "add", "@norm:lavfi=[dynaudnorm=f=250:g=15]")

    def set_equalizer(self, on: bool, gains, preamp=0.0):
        """10-band graphic equalizer built from ffmpeg's `equalizer` filter (one per band)."""
        self.command("af", "remove", "@eq")
        gains = [float(g) for g in (list(gains or []) + [0.0] * 10)[:10]]
        if not on or (not any(abs(g) > 0.05 for g in gains) and abs(preamp) < 0.05):
            return
        parts = [f"volume={preamp:.1f}dB"] if abs(preamp) >= 0.05 else []
        parts += [f"equalizer=f={f}:t=o:w=1:g={g:.1f}" for f, g in zip(EQ_BANDS, gains) if abs(g) >= 0.05]
        self.command("af", "add", f"@eq:lavfi=[{','.join(parts)}]")

    def set_smooth_motion(self, on: bool):
        self.set("video-sync", "display-resample" if on else "audio")
        self.set("interpolation", on)
        if on:
            self.set("tscale", "oversample")

    def audio_devices(self) -> list[tuple[str, str]]:
        out = []
        for d in self.get("audio-device-list", []) or []:
            if isinstance(d, dict) and d.get("name"):
                out.append((d["name"], d.get("description") or d["name"]))
        return out


EQ_BANDS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
EQ_LABELS = ["31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]
EQ_PRESETS = {
    "Flat": [0] * 10,
    "Bass Boost": [6, 5, 4, 2, 0, 0, 0, 0, 0, 0],
    "Treble Boost": [0, 0, 0, 0, 0, 1, 2, 4, 5, 6],
    "Vocal / Dialog": [-2, -2, -1, 1, 3, 4, 4, 2, 0, -1],
    "Rock": [5, 4, 2, -1, -2, -1, 2, 3, 4, 4],
    "Pop": [-1, 1, 3, 4, 3, 0, -1, -1, 1, 2],
    "Classical": [4, 3, 2, 1, 0, 0, 0, 2, 3, 4],
    "Jazz": [3, 2, 1, 2, -1, -1, 0, 1, 2, 3],
    "Electronic": [5, 4, 1, 0, -2, 2, 1, 1, 4, 5],
    "Loudness (night)": [4, 3, 0, 0, -1, 0, 0, 1, 3, 4],
}


def _default_shot_dir():
    import os
    from .config import pictures_dir
    d = pictures_dir()
    os.makedirs(d, exist_ok=True)
    return d
