"""Focused tests for Playlist's track context menu actions."""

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


class TestPlaylistContextMenu(unittest.TestCase):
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
        event = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse,
            position,
            viewport.mapToGlobal(position),
        )
        QApplication.sendEvent(viewport, event)

    def _context_actions(self, position):
        actions = {}
        with patch("toroidamp.ui.modules.playlist_module.QMenu") as menu_factory:
            menu = menu_factory.return_value

            def add_action(label):
                action = MagicMock()
                actions[label] = action
                return action

            menu.addAction.side_effect = add_action
            self._send_context_menu(position)
            menu.exec.assert_called_once()
            self.context_menu_stylesheet = menu.setStyleSheet.call_args.args[0]

        callbacks = {
            label: action.triggered.connect.call_args.args[0]
            for label, action in actions.items()
        }
        return list(actions), callbacks

    def test_menu_keeps_existing_actions_and_play_uses_filtered_canonical_row(self):
        self.module.search_edit.setText("café")
        self.assertEqual(self.module._filtered_indices, [1, 2])
        self.module.list_widget.item(0).setSelected(True)
        played_indices = []
        self.module.track_double_clicked.connect(played_indices.append)

        names, callbacks = self._context_actions(self._row_position(1))
        self.assertEqual(
            names, ["Play", "Play Next", "Open File Location", "Remove from Playlist"]
        )
        self.assertEqual(
            [item.data(Qt.UserRole) for item in self.module.list_widget.selectedItems()],
            [1],
        )

        callbacks["Play"](False)

        self.assertEqual(self.manager.current_index, 2)
        self.assertEqual(played_indices, [2])
        self.assertEqual(
            [item.data(Qt.UserRole) for item in self.module.list_widget.selectedItems()],
            [1],
        )

    def test_remove_on_selected_row_removes_the_full_filtered_selection_only(self):
        self.module.search_edit.setText("café")
        self.assertEqual(self.module._filtered_indices, [1, 2])
        self.module.list_widget.item(0).setSelected(True)
        self.module.list_widget.item(1).setSelected(True)

        _, callbacks = self._context_actions(self._row_position(1))
        callbacks["Remove from Playlist"](False)

        self.assertEqual([item.filepath for item in self.manager.items], [self.paths[0], self.paths[3]])
        self.assertEqual(self.manager.current_index, 0)
        self.assertTrue(Path(self.paths[1]).is_file())
        self.assertTrue(Path(self.paths[2]).is_file())
        self.assertEqual(self.module.list_widget.count(), 0)

    def test_remove_on_unselected_row_removes_only_that_row_and_preserves_selection(self):
        self.module.list_widget.item(1).setSelected(True)
        _, callbacks = self._context_actions(self._row_position(2))

        callbacks["Remove from Playlist"](False)

        self.assertEqual(
            [item.filepath for item in self.manager.items],
            [self.paths[0], self.paths[1], self.paths[3]],
        )
        self.assertEqual(
            [item.data(Qt.UserRole) for item in self.module.list_widget.selectedItems()],
            [1],
        )
        self.assertEqual(self.manager.current_index, 0)
        self.assertTrue(Path(self.paths[2]).is_file())

    def test_open_location_keeps_qol_003_invocation_and_playlist_state(self):
        playlist_before = self.manager.items
        current_before = self.manager.current_index
        shuffle_before = list(self.manager._shuffle_order)
        filepath = self.paths[2]
        _, callbacks = self._context_actions(self._row_position(2))

        with patch.object(playlist_module.subprocess, "Popen") as popen:
            callbacks["Open File Location"](False)

        popen.assert_called_once_with(
            ["explorer.exe", "/select,", os.path.normpath(filepath)], shell=False
        )
        self.assertEqual(self.manager.items, playlist_before)
        self.assertEqual(self.manager.current_index, current_before)
        self.assertEqual(self.manager._shuffle_order, shuffle_before)

    def test_context_menu_on_blank_space_has_no_actions(self):
        position = QPoint(5, self.module.list_widget.viewport().height() - 3)
        self.assertIsNone(self.module.list_widget.itemAt(position))
        with patch("toroidamp.ui.modules.playlist_module.QMenu") as menu_factory:
            self._send_context_menu(position)
        menu_factory.assert_not_called()

    def test_context_menu_reuses_m3u_style_in_default_and_cyber_yellow(self):
        for theme_id in ("default", "cyber_yellow"):
            with self.subTest(theme=theme_id):
                theme = self.module._theme_manager.get_theme(theme_id)
                self.module.apply_theme(theme)

                with patch("toroidamp.ui.modules.playlist_module.QMenu") as menu_factory:
                    menu = menu_factory.return_value
                    menu.exec.return_value = None
                    self.module._m3u_menu()
                    m3u_stylesheet = menu.setStyleSheet.call_args.args[0]

                self._context_actions(self._row_position(0))
                context_stylesheet = self.context_menu_stylesheet
                self.assertEqual(context_stylesheet, m3u_stylesheet)
                self.assertIn(
                    f"background-color: {theme.palette.bg_surface_alt};",
                    context_stylesheet,
                )
                self.assertIn(
                    f"border: 1px solid {theme.palette.border_panel};",
                    context_stylesheet,
                )
                self.assertIn(f"color: {theme.palette.text_primary};", context_stylesheet)
                self.assertIn(
                    f"background-color: {theme.palette.primary};", context_stylesheet
                )
                self.assertIn(f"color: {theme.palette.bg_lcd};", context_stylesheet)


if __name__ == "__main__":
    unittest.main()
