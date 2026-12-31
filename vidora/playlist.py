"""Playlist dock: drag to reorder, drop files in, double-click to play."""

import itertools
import os
import random

from PySide6.QtCore import QEvent, QModelIndex, QSignalBlocker, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem,
                               QMenu, QToolButton, QVBoxLayout, QWidget)

from .icons import icon
from .util import (display_name, is_media, is_playlist, is_url, media_in_folder, natural_key,
                   normalize_target, read_playlist, write_m3u)

ROLE_PATH = Qt.UserRole
ROLE_ID = Qt.UserRole + 1


class _List(QListWidget):
    """List that keeps navigation keys for itself instead of letting window shortcuts steal them."""

    files_dropped = Signal(list)
    delete_pressed = Signal()
    _OWN_KEYS = {Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown,
                 Qt.Key_Return, Qt.Key_Enter, Qt.Key_Delete}

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setAcceptDrops(True)
        self.setUniformItemSizes(True)

    def event(self, e):
        if e.type() == QEvent.ShortcutOverride and e.key() in self._OWN_KEYS \
                and not (e.modifiers() & (Qt.ControlModifier | Qt.AltModifier)):
            e.accept()
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.currentItem():
            self.itemActivated.emit(self.currentItem())
            return
        if e.key() == Qt.Key_Delete:
            self.delete_pressed.emit()
            return
        super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and e.source() is not self:
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls() and e.source() is not self:
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls() and e.source() is not self:
            paths = [u.toLocalFile() or u.toString() for u in e.mimeData().urls()]
            self.files_dropped.emit(paths)
            e.acceptProposedAction()
        else:
            super().dropEvent(e)


class PlaylistPanel(QWidget):
    play_requested = Signal(int)
    changed = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._current_item: QListWidgetItem | None = None
        self._ids = itertools.count()
        self._history = []
        self._seen = set()
        self._shuffle = False
        self.list = _List()
        self.list.itemActivated.connect(lambda it: self.play_requested.emit(self.list.row(it)))
        self.list.files_dropped.connect(self.add_paths)
        self.list.model().rowsMoved.connect(lambda *_: self.changed.emit())
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.delete_pressed.connect(self.remove_selected)

        def tb(name, tip, slot, checkable=False):
            b = QToolButton()
            b.setIcon(icon(name))
            b.setIconSize(QSize(16, 16))
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCheckable(checkable)
            b.clicked.connect(slot)
            return b

        self.btn_add = tb("open", "Add files", lambda: self.add_requested())
        self.btn_shuffle = tb("shuffle", "Shuffle", self._toggle_shuffle, True)
        self.btn_repeat = tb("repeat", "Repeat: off", self.cycle_repeat, True)
        self.btn_clear = QToolButton()
        self.btn_clear.setText("Clear")
        self.btn_clear.setFocusPolicy(Qt.NoFocus)
        self.btn_clear.clicked.connect(self.clear)
        self.btn_sort = QToolButton()
        self.btn_sort.setText("Sort")
        self.btn_sort.setFocusPolicy(Qt.NoFocus)
        self.btn_sort.clicked.connect(self.sort_by_name)

        bar = QHBoxLayout()
        bar.setContentsMargins(4, 4, 4, 0)
        bar.addWidget(self.btn_add)
        bar.addWidget(self.btn_shuffle)
        bar.addWidget(self.btn_repeat)
        bar.addStretch(1)
        bar.addWidget(self.btn_sort)
        bar.addWidget(self.btn_clear)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Find in playlist…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        self.filter.returnPressed.connect(self._play_match)
        self.filter.installEventFilter(self)
        self.summary = QLabel()
        self.summary.setMargin(5)
        self.changed.connect(lambda: self._apply_filter(self.filter.text()))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(bar)
        lay.addWidget(self.filter)
        lay.addWidget(self.list)
        lay.addWidget(self.summary)
        self._apply_filter("")
        self.sync_mode_buttons()

    # hook set by the main window for the "add" button
    def add_requested(self):
        pass

    def eventFilter(self, obj, event):
        if obj is self.filter and event.type() in (QEvent.ShortcutOverride, QEvent.KeyPress):
            if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
                if event.type() == QEvent.ShortcutOverride:
                    event.accept()
                    return True
                if event.key() == Qt.Key_Escape:
                    self.filter.clear()
                    self.list.setFocus()
                    return True
        return super().eventFilter(obj, event)

    def _play_match(self):
        for i in range(self.count()):
            if not self.list.item(i).isHidden():
                self.play_requested.emit(i)
                self.list.setFocus()
                return

    def _apply_filter(self, text):
        t = text.casefold().strip()
        matches = 0
        for i in range(self.count()):
            it = self.list.item(i)
            hidden = bool(t) and t not in it.data(ROLE_PATH).casefold()
            it.setHidden(hidden)
            matches += not hidden
        self.summary.setText(f"{matches} of {self.count()} shown" if t else
                             f"{matches} item" + ("" if matches == 1 else "s"))

    def save_playlist(self):
        if not self.count():
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save playlist", os.path.expanduser("~/playlist.m3u8"),
                                              "M3U playlist (*.m3u8 *.m3u)")
        if path:
            write_m3u(path, self.paths())

    def load_playlist(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open playlist", os.path.expanduser("~"),
                                              "Playlists (*.m3u8 *.m3u *.pls);;All files (*)")
        if path:
            self.set_paths(expand_targets([path]))
            if self.count():
                self.play_requested.emit(0)

    # -- model --------------------------------------------------------------------------
    def count(self):
        return self.list.count()

    def path_at(self, i):
        it = self.list.item(i)
        return it.data(ROLE_PATH) if it else None

    def paths(self):
        return [self.path_at(i) for i in range(self.count())]

    def current_index(self):
        if self._current_item is None:
            return -1
        r = self.list.row(self._current_item)
        return r

    def _make_item(self, path):
        it = QListWidgetItem(display_name(path))
        it.setData(ROLE_PATH, path)
        it.setData(ROLE_ID, next(self._ids))
        it.setToolTip(path)
        return it

    def set_paths(self, paths):
        self._history.clear()
        self._seen.clear()
        self._current_item = None
        self.list.clear()
        for p in paths:
            self.list.addItem(self._make_item(p))
        self.changed.emit()

    def add_paths(self, paths):
        """Add files/folders/URLs (expanding folders). Returns index of the first added item."""
        first = self.count()
        for p in expand_targets(paths):
            self.list.addItem(self._make_item(p))
        self.changed.emit()
        return first if self.count() > first else -1

    def set_current(self, i):
        if self._shuffle and 0 <= i < self.count():
            if self._current_item is not None and i != self.current_index():
                self._history.append(self._current_item)
                self._history = self._history[-self.count():]
            self._seen.add(self.list.item(i).data(ROLE_ID))
        f = QFont(self.list.font())
        if self._current_item is not None and self.list.row(self._current_item) >= 0:
            self._current_item.setFont(f)
            self._current_item.setText(display_name(self._current_item.data(ROLE_PATH)))
        self._current_item = self.list.item(i) if 0 <= i < self.count() else None
        if self._current_item is not None:
            f.setBold(True)
            self._current_item.setFont(f)
            self._current_item.setText("▶  " + display_name(self._current_item.data(ROLE_PATH)))
            self.list.scrollToItem(self._current_item)

    def clear(self):
        self.set_paths([])

    def remove_selected(self):
        for it in self.list.selectedItems():
            if it is self._current_item:
                self._current_item = None
            self._history = [entry for entry in self._history if entry is not it]
            self._seen.discard(it.data(ROLE_ID))
            self.list.takeItem(self.list.row(it))
        self.changed.emit()

    def play_next(self):
        """Move selected rows as a block immediately after the playing item."""
        items = sorted(self.list.selectedItems(), key=self.list.row)
        model = self.list.model()
        root = QModelIndex()
        # Each row move emits rowsMoved. Refresh the filter once for the whole selection.
        with QSignalBlocker(self):
            for item in reversed(items):
                if item is not self._current_item:
                    model.moveRow(root, self.list.row(item), root, self.current_index() + 1)
        self.changed.emit()

    def sort_by_name(self):
        items = [self.list.item(i) for i in range(self.count())]
        items.sort(key=lambda it: natural_key(display_name(it.data(ROLE_PATH))))
        while self.count():
            self.list.takeItem(self.count() - 1)
        for item in items:
            self.list.addItem(item)
        self.changed.emit()

    # -- navigation ---------------------------------------------------------------------
    def next_index(self, auto=False):
        n = self.count()
        if n == 0:
            return None
        cur = self.current_index()
        rep = self.settings["repeat"]
        if auto and rep == "one" and cur >= 0:
            return cur
        if self._shuffle:
            choices = [i for i in range(n) if self.list.item(i).data(ROLE_ID) not in self._seen]
            if not choices:
                if auto and rep != "all":
                    return None
                self._seen.clear()
                choices = [i for i in range(n) if i != cur] or [0]
            return random.choice(choices)
        nxt = cur + 1
        if nxt >= n:
            return 0 if (rep == "all" or not auto) else None
        return nxt

    def prev_index(self):
        n = self.count()
        if n == 0:
            return None
        cur = self.current_index()
        if self._shuffle and self._history:
            previous = self._history.pop()
            # Going back should not put the departed track on the back stack.
            self.set_current(-1)
            return self.list.row(previous)
        return (cur - 1) % n if cur >= 0 else 0

    # -- modes --------------------------------------------------------------------------
    def cycle_repeat(self):
        order = ["off", "all", "one"]
        self.settings["repeat"] = order[(order.index(self.settings["repeat"]) + 1) % 3] \
            if self.settings["repeat"] in order else "off"
        self.sync_mode_buttons()
        return self.settings["repeat"]

    def _toggle_shuffle(self):
        self.settings["shuffle"] = not self.settings["shuffle"]
        self.sync_mode_buttons()

    def sync_mode_buttons(self):
        if self._shuffle != self.settings["shuffle"]:
            self._shuffle = self.settings["shuffle"]
            self._history.clear()
            self._seen = {self._current_item.data(ROLE_ID)} if self._current_item is not None else set()
        rep = self.settings["repeat"]
        self.btn_repeat.setChecked(rep != "off")
        self.btn_repeat.setToolTip({"off": "Repeat: off", "all": "Repeat: playlist",
                                    "one": "Repeat: current file"}.get(rep, "Repeat"))
        self.btn_repeat.setText("1" if rep == "one" else "")
        self.btn_repeat.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if rep == "one"
                                           else Qt.ToolButtonIconOnly)
        self.btn_shuffle.setChecked(bool(self.settings["shuffle"]))

    # -- interaction --------------------------------------------------------------------
    def _menu(self, pos):
        it = self.list.itemAt(pos)
        m = QMenu(self)
        if it:
            m.addAction("Play", lambda: self.play_requested.emit(self.list.row(it)))
            if not self._shuffle:
                m.addAction("Play Next", self.play_next)
            m.addAction("Remove", self.remove_selected)
            path = it.data(ROLE_PATH)
            if not is_url(path):
                m.addAction("Open Containing Folder",
                            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path))))
            m.addSeparator()
        m.addAction("Add Files...", self.add_requested)
        m.addAction("Open Playlist...", self.load_playlist)
        save = m.addAction("Save Playlist...", self.save_playlist)
        save.setEnabled(self.count() > 0)
        m.addAction("Sort by Name", self.sort_by_name)
        m.addAction("Clear", self.clear)
        m.exec(self.list.viewport().mapToGlobal(pos))


def expand_targets(paths):
    out = []
    for p in paths:
        if not p:
            continue
        p = normalize_target(p)
        if is_url(p):
            out.append(p)
        elif os.path.isdir(p):
            out.extend(media_in_folder(p, recursive=True))
        elif os.path.isfile(p) and is_playlist(p):
            out.extend(e if is_url(e) else normalize_target(e) for e in read_playlist(p))
        elif os.path.isfile(p):
            out.append(p)
    return out


__all__ = ["PlaylistPanel", "expand_targets", "is_media"]
