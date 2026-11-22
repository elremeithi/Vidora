"""'When playback ends' power actions: sleep or shut down after a cancelable countdown."""

import subprocess
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox

SECONDS = 30


def _command(mode):
    if sys.platform == "win32":
        if mode == "shutdown":
            return ["shutdown", "/s", "/t", "0"]
        # Note: sleeps, or hibernates if hibernation is enabled on this PC.
        return ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]
    # systemd-logind lets the logged-in desktop user do this without sudo.
    return ["systemctl", "poweroff" if mode == "shutdown" else "suspend"]


def countdown_then(parent, mode):
    what = "shut down" if mode == "shutdown" else "go to sleep"
    box = QMessageBox(QMessageBox.Warning, "Playback finished", "", QMessageBox.Cancel, parent)
    left = [SECONDS]

    def tick():
        if left[0] <= 0:
            timer.stop()
            box.done(1)  # plain int: exec() returns it as-is
            return
        box.setText(f"The computer will {what} in {left[0]} seconds.")
        left[0] -= 1

    timer = QTimer(box, interval=1000, timeout=tick)
    tick()
    timer.start()
    if box.exec() == 1:
        parent.close()  # save resume positions/settings first
        try:
            subprocess.Popen(_command(mode))
        except OSError:
            pass
