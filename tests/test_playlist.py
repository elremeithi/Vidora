"""Run with QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests."""

import sys
import unittest
import uuid
from unittest.mock import Mock, patch

from PySide6.QtCore import QProcess, Qt
from PySide6.QtNetwork import QLocalServer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from vidora import app
from vidora.playlist import PlaylistPanel


_application = QApplication.instance() or QApplication([])


class PlaylistTests(unittest.TestCase):
    def setUp(self):
        self.panel = PlaylistPanel({"repeat": "off", "shuffle": False})
        self.addCleanup(self.panel.deleteLater)
        self.panel.set_paths(["10.mp4", "2.mp4", "2.mp4", "4.mp4", "5.mp4"])
        self.panel.set_current(2)

    def test_play_next_across_current(self):
        p = self.panel
        for i in (0, 2, 4):
            p.list.item(i).setSelected(True)
        p.play_next()
        self.assertEqual(p.paths(), ["2.mp4", "2.mp4", "10.mp4", "5.mp4", "4.mp4"])
        self.assertEqual(p.current_index(), 1)
        self.assertEqual(p.path_at(p.next_index(auto=True)), "10.mp4")

    def test_find_after_add_and_sort(self):
        p = self.panel
        played = []
        p.play_requested.connect(played.append)
        p.filter.setText("2.MP4")
        p.add_paths(["https://example.org/a.mp4"])
        p.sort_by_name()
        self.assertEqual(p.current_index(), 1)
        self.assertEqual(p.summary.text(), "2 of 6 shown")
        self.assertTrue(p.list.item(5).isHidden())
        QTest.keyClick(p.filter, Qt.Key_Return)
        p.filter.setText("absent")
        QTest.keyClick(p.filter, Qt.Key_Return)
        self.assertEqual(played, [0])
        QTest.keyClick(p.filter, Qt.Key_Escape)
        self.assertEqual(p.summary.text(), "6 items")

    def test_shuffle_cycle_and_repeat(self):
        p = self.panel
        p._toggle_shuffle()
        order = [p.current_index()]
        for _ in range(p.count() - 1):
            order.append(p.next_index(auto=True))
            p.set_current(order[-1])
        self.assertEqual(sorted(order), list(range(p.count())))
        self.assertIsNone(p.next_index(auto=True))
        p.cycle_repeat()
        self.assertNotEqual(p.next_index(auto=True), order[-1])
        p.cycle_repeat()
        self.assertEqual(p.next_index(auto=True), order[-1])

    def test_shuffle_history_after_sort_and_removal(self):
        p = self.panel
        p._toggle_shuffle()
        p.set_current(0)
        p.set_current(4)
        p.sort_by_name()
        p.list.item(4).setSelected(True)
        p.remove_selected()
        self.assertEqual(p.prev_index(), 1)
        p.clear()
        self.assertIsNone(p.next_index())
        self.assertIsNone(p.prev_index())


class HandoffTests(unittest.TestCase):
    def test_message_round_trip(self):
        window = QWidget()
        window.receive_args = Mock()
        self.addCleanup(window.deleteLater)
        with patch("PySide6.QtNetwork.QLocalServer") as listener, \
                patch("PySide6.QtNetwork.QLocalSocket") as client:
            server = app._start_server(window)
            sock = client.return_value
            server.nextPendingConnection.return_value = sock
            for enqueue in (False, True):
                targets = ["/tmp/episode ١.mp4"]
                self.assertTrue(app._send_to_running(targets, enqueue))
                payload = sock.write.call_args.args[0]
                sock.readAll.side_effect = [payload[:5], payload[5:]]
                listener.return_value.newConnection.connect.call_args.args[0]()
                sock.readyRead.connect.call_args.args[0]()
                sock.disconnected.connect.call_args.args[0]()
                window.receive_args.assert_called_once_with(targets, enqueue=enqueue)
                window.receive_args.reset_mock()

    def test_open_and_enqueue(self):
        probe = QLocalServer()
        if not probe.listen("vidora-probe-" + uuid.uuid4().hex):
            self.skipTest("Local sockets unavailable: " + probe.errorString())
        probe.close()
        window = QWidget()
        window.receive_args = Mock()
        self.addCleanup(window.deleteLater)
        with patch.object(app, "_server_name", return_value="vidora-test-" + uuid.uuid4().hex):
            server = app._start_server(window)
            self.assertIsNotNone(server)
            self.addCleanup(server.close)
            for enqueue in (False, True):
                targets = ["/tmp/episode ١.mp4"]
                # Windows named pipes need the receiving event loop to keep running
                # while the other process writes and disconnects.
                client = QProcess()
                client.start(sys.executable, ["-c", """
import sys
from PySide6.QtCore import QCoreApplication
from vidora import app
qt = QCoreApplication([])
app._server_name = lambda: sys.argv[1]
sys.exit(0 if app._send_to_running(sys.argv[3:], sys.argv[2] == "True") else 1)
""", app._server_name(), str(enqueue), *targets])
                self.assertTrue(client.waitForStarted())
                for _ in range(1000):
                    QTest.qWait(10)
                    if window.receive_args.called and client.state() == QProcess.NotRunning:
                        break
                self.assertEqual(client.state(), QProcess.NotRunning)
                self.assertEqual(client.exitCode(), 0, bytes(client.readAllStandardError()))
                window.receive_args.assert_called_once_with(targets, enqueue=enqueue)
                window.receive_args.reset_mock()
