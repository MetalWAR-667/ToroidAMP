"""Focused tests for Playlist's Open File Location context action."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QApplication

from toroidamp.audio.playlist import PlaylistManager
from toroidamp.ui.modules import playlist_module
from toroidamp.ui.modules.playlist_module import PlaylistModule


class TestOpenTrackLocation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.paths = []
        for filename in (
            "00-current.ogg",
            "01 Café theme.mp3",
            "02 Café outro 東京.ogg",
            "03-final.wav",
        ):
            path = self.root / filename
            path.write_bytes(b"fixture")
            self.paths.append(str(path))

        self.manager = PlaylistManager()
        for path in self.paths:
            self.manager.add_file(path)
        self.module = PlaylistModule(self.manager)
        self.module.show()
        self.module.refresh()
        self.app.processEvents()

    def tearDown(self):
        self.module.close()
        self.module.deleteLater()
        self.app.processEvents()
        self.temp_dir.cleanup()

    def _row_position(self, row):
        item = self.module.list_widget.item(row)
        return self.module.list_widget.visualItemRect(item).center()

    def _send_context_menu(self, position):
        viewport = self.module.list_widget.viewport()
        global_position = viewport.mapToGlobal(position)
        event = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, position, global_position
        )
        QApplication.sendEvent(viewport, event)

    def test_existing_unicode_path_uses_safe_explorer_arguments(self):
        filepath = self.paths[2]
        self.assertTrue(Path(filepath).is_absolute())
        with patch.object(playlist_module.subprocess, "Popen") as popen:
            self.assertTrue(playlist_module.open_file_location_in_explorer(filepath))

        popen.assert_called_once_with(
            ["explorer.exe", "/select,", os.path.normpath(filepath)], shell=False
        )

    def test_relative_playlist_entry_is_resolved_to_absolute_path(self):
        relative_name = "02 Café outro 東京.ogg"
        manager = PlaylistManager()
        previous_cwd = os.getcwd()
        os.chdir(self.root)
        try:
            manager.add_file(relative_name)
        finally:
            os.chdir(previous_cwd)

        canonical_path = manager.items[0].filepath
        self.assertTrue(Path(canonical_path).is_absolute())
        self.assertEqual(Path(canonical_path).name, relative_name)
        with patch.object(playlist_module.subprocess, "Popen") as popen:
            self.assertTrue(playlist_module.open_file_location_in_explorer(canonical_path))
        popen.assert_called_once_with(
            ["explorer.exe", "/select,", os.path.normpath(canonical_path)], shell=False
        )

    def test_filtered_row_under_pointer_uses_canonical_entry_without_state_changes(self):
        self.manager.shuffle = True
        self.manager.repeat = True
        self.module.search_edit.setText("café")
        self.assertEqual(self.module._filtered_indices, [1, 2])
        self.assertEqual(self.manager.items[2].filepath, os.path.abspath(self.paths[2]))
        self.module.list_widget.setCurrentRow(0)
        self.assertEqual(self.module.list_widget.selectedItems()[0].data(Qt.UserRole), 1)

        playlist_before = self.manager.items
        shuffle_before = list(self.manager._shuffle_order)
        current_index_before = self.manager.current_index
        selected_before = [item.data(Qt.UserRole) for item in self.module.list_widget.selectedItems()]
        double_clicks = []
        self.module.track_double_clicked.connect(double_clicks.append)

        with patch("toroidamp.ui.modules.playlist_module.QMenu") as menu_factory, patch.object(
            playlist_module.subprocess, "Popen"
        ) as popen:
            actions = {}

            def add_action(label):
                action = MagicMock()
                actions[label] = action
                return action

            menu_factory.return_value.addAction.side_effect = add_action
            self._send_context_menu(self._row_position(1))
            menu = menu_factory.return_value
            self.assertIn("Open File Location", actions)
            menu.exec.assert_called_once()
            action = actions["Open File Location"]
            callback = action.triggered.connect.call_args.args[0]
            callback(False)

        popen.assert_called_once_with(
            ["explorer.exe", "/select,", os.path.normpath(self.paths[2])], shell=False
        )
        self.assertEqual(self.manager.items, playlist_before)
        self.assertEqual(self.manager.current_index, current_index_before)
        self.assertEqual(self.manager._shuffle_order, shuffle_before)
        self.assertEqual(self.manager.repeat, True)
        self.assertEqual(
            [item.data(Qt.UserRole) for item in self.module.list_widget.selectedItems()],
            selected_before,
        )
        self.assertEqual(double_clicks, [])

    def test_empty_space_does_not_open_context_menu(self):
        position = QPoint(5, self.module.list_widget.viewport().height() - 3)
        self.assertIsNone(self.module.list_widget.itemAt(position))
        with patch("toroidamp.ui.modules.playlist_module.QMenu") as menu_factory, patch.object(
            playlist_module.subprocess, "Popen"
        ) as popen:
            self._send_context_menu(position)
        menu_factory.assert_not_called()
        popen.assert_not_called()

    def test_missing_file_and_explorer_launch_error_fail_gracefully(self):
        missing = str(self.root / "gone Café.mp3")
        with patch.object(playlist_module.subprocess, "Popen") as popen:
            self.assertFalse(playlist_module.open_file_location_in_explorer(missing))
        popen.assert_not_called()

        with patch.object(
            playlist_module.subprocess, "Popen", side_effect=OSError("Explorer unavailable")
        ):
            with self.assertLogs(playlist_module.logger, level="WARNING"):
                self.assertFalse(playlist_module.open_file_location_in_explorer(self.paths[0]))


if __name__ == "__main__":
    unittest.main()
