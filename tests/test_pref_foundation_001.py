"""Focused tests for PREF-FOUNDATION-001 Preferences and welcome preference."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from toroidamp.__main__ import _start_welcome_if_enabled
from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.player import PlayerEngine, PlaybackState
from toroidamp.audio.playlist import PlaylistManager
from toroidamp.session import SessionManager
from toroidamp.ui.preferences_dialog import PreferencesDialog
from toroidamp.ui.theme import ThemeManager
from toroidamp.ui.tray import ToroidTrayIcon
from toroidamp.ui.window_manager import WindowManager


class TestPreferencesFoundation001(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.themes = ThemeManager.get_instance()
        self.themes.set_theme("default")

    def tearDown(self):
        self.themes.set_theme("default")

    def test_tray_preferences_action_is_present_and_themes_do_not_duplicate_actions(self):
        tray = ToroidTrayIcon()
        opened = []
        restored = []
        tray.preferences_requested.connect(lambda: opened.append(True))
        tray.restore_requested.connect(lambda: restored.append(True))
        initial_count = len(tray._menu.actions())

        for theme_id in ("cyber_yellow", "default", "cyber_yellow", "default"):
            self.themes.set_theme(theme_id)
            self.assertEqual(len(tray._menu.actions()), initial_count)
            self.assertEqual(
                sum(action.text() == "Preferences…" for action in tray._menu.actions()), 1
            )

        tray.action_preferences.trigger()
        tray.activated.emit(QSystemTrayIcon.Trigger)
        self.assertEqual(opened, [True])
        self.assertEqual(restored, [True])
        tray.hide()
        tray.deleteLater()
        self.app.processEvents()

    def test_preferences_dialog_uses_default_and_cyber_yellow_palettes(self):
        dialog = PreferencesDialog()
        self.assertEqual(dialog.windowTitle(), "Preferences")
        self.assertTrue(dialog.play_welcome_announcement)
        self.assertIn("#00f0ff", dialog.styleSheet())

        self.themes.set_theme("cyber_yellow")
        self.assertIn("#ffd700", dialog.styleSheet())
        self.themes.set_theme("default")
        self.assertIn("#00f0ff", dialog.styleSheet())
        dialog.deleteLater()
        self.app.processEvents()

    def test_session_default_round_trip_and_legacy_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            session_path = Path(tmp) / "session.json"
            manager = SessionManager(custom_path=str(session_path))
            self.assertTrue(manager.load().play_welcome_announcement)

            manager.state.play_welcome_announcement = False
            manager.state.volume = 0.37
            manager.save()
            restored = SessionManager(custom_path=str(session_path)).load()
            self.assertFalse(restored.play_welcome_announcement)
            self.assertEqual(restored.volume, 0.37)

            session_path.write_text(json.dumps({"version": 1, "volume": 0.61}), encoding="utf-8")
            legacy = SessionManager(custom_path=str(session_path)).load()
            self.assertTrue(legacy.play_welcome_announcement)
            self.assertEqual(legacy.volume, 0.61)

    def test_startup_welcome_policy_obeys_restored_preference(self):
        voice = Mock()
        _start_welcome_if_enabled(voice, False)
        voice.speak_startup_phrase_async.assert_not_called()

        _start_welcome_if_enabled(voice, True)
        voice.speak_startup_phrase_async.assert_called_once_with()

    def test_tray_opens_single_preferences_dialog_and_save_preserves_playback(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = SessionManager(custom_path=str(Path(tmp) / "session.json"))
            player = PlayerEngine(AnalysisHandoff(buffer_frames=128))
            playlist = PlaylistManager()
            wm = WindowManager(
                player=player,
                handoff=player.handoff,
                playlist=playlist,
                session_manager=manager,
            )
            try:
                player._state = PlaybackState.PAUSED
                before_state = player.state
                before_position = player.position
                before_playlist = list(playlist.items)

                wm.tray_icon.action_preferences.trigger()
                dialog = wm._preferences_dialog
                self.assertIsNotNone(dialog)
                self.assertTrue(dialog.isVisible())
                wm.tray_icon.action_preferences.trigger()
                self.assertIs(wm._preferences_dialog, dialog)

                dialog.play_welcome_checkbox.setChecked(False)
                dialog.accept()
                self.assertFalse(manager.state.play_welcome_announcement)

                reloaded = SessionManager(custom_path=str(Path(tmp) / "session.json")).load()
                self.assertFalse(reloaded.play_welcome_announcement)
                voice = Mock()
                _start_welcome_if_enabled(voice, reloaded.play_welcome_announcement)
                voice.speak_startup_phrase_async.assert_not_called()

                wm.tray_icon.action_preferences.trigger()
                self.assertIs(wm._preferences_dialog, dialog)
                dialog.play_welcome_checkbox.setChecked(True)
                dialog.accept()
                enabled = SessionManager(custom_path=str(Path(tmp) / "session.json")).load()
                self.assertTrue(enabled.play_welcome_announcement)
                _start_welcome_if_enabled(voice, enabled.play_welcome_announcement)
                voice.speak_startup_phrase_async.assert_called_once_with()

                self.assertEqual(player.state, before_state)
                self.assertEqual(player.position, before_position)
                self.assertEqual(playlist.items, before_playlist)
            finally:
                wm.shutdown()
                wm.deleteLater()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
