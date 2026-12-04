"""Focused tests for RETINA MELT display selection and safe fallback."""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.player import PlayerEngine, PlaybackState
from toroidamp.audio.playlist import PlaylistManager
from toroidamp.session import SessionManager
from toroidamp.ui.fullscreen import RetinaMeltWindow
from toroidamp.ui.preferences_dialog import PreferencesDialog
from toroidamp.ui.retina_displays import resolve_retina_display, screen_identity
from toroidamp.ui.theme import ThemeManager
from toroidamp.ui.window_manager import WindowManager


class FakeScreen:
    def __init__(self, name, manufacturer="", model="", serial=""):
        self._name = name
        self._manufacturer = manufacturer
        self._model = model
        self._serial = serial

    def name(self):
        return self._name

    def manufacturer(self):
        return self._manufacturer

    def model(self):
        return self._model

    def serialNumber(self):
        return self._serial


def _app():
    return QApplication.instance() or QApplication(sys.argv)


def _identity(name, manufacturer="Acme", model="Panel 4K", serial="SN-42"):
    return {
        "name": name,
        "manufacturer": manufacturer,
        "model": model,
        "serial_number": serial,
    }


def test_system_default_and_logical_resolution_survive_screen_order_changes():
    primary = FakeScreen("DISPLAY-A", "Acme", "Panel 4K", "SN-A")
    selected = FakeScreen("DISPLAY-B", "Acme", "Panel 4K", "SN-B")

    assert resolve_retina_display(None, [selected, primary], primary) == (primary, None)
    saved = screen_identity(selected)
    # Current Qt ordering can change; the persisted identity contains no index.
    resolved, error = resolve_retina_display(saved, [primary, selected], primary)
    assert resolved is selected
    assert error is None
    assert "index" not in saved


def test_missing_or_ambiguous_display_falls_back_without_mutating_identity():
    primary = FakeScreen("DISPLAY-A", "Acme", "Panel 4K", "SN-A")
    saved_missing = _identity("DISPLAY-Z", serial="SN-Z")
    resolved, error = resolve_retina_display(saved_missing, [primary], primary)
    assert resolved is primary
    assert error == "missing"
    assert saved_missing == _identity("DISPLAY-Z", serial="SN-Z")

    duplicate_one = FakeScreen("DISPLAY-B", "Acme", "Panel 4K", "DUP")
    duplicate_two = FakeScreen("DISPLAY-C", "Acme", "Panel 4K", "DUP")
    saved_ambiguous = screen_identity(duplicate_one)
    resolved, error = resolve_retina_display(
        saved_ambiguous,
        [primary, duplicate_one, duplicate_two],
        primary,
    )
    assert resolved is primary
    assert error == "ambiguous"
    assert saved_ambiguous == screen_identity(duplicate_one)


def test_session_persists_display_identity_and_accepts_legacy_session():
    with tempfile.TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "session.json"
        path.write_text('{"version": 1, "theme_id": "default"}', encoding="utf-8")
        manager = SessionManager(str(path))
        assert manager.load().retina_display is None

        selected = _identity("DISPLAY-B", serial="SN-B")
        manager.state.retina_display = selected
        manager.save()
        restored = SessionManager(str(path)).load()
        assert restored.retina_display == selected
        assert "index" not in restored.retina_display


def test_preferences_preserve_missing_choice_until_user_selects_and_keep_themes():
    app = _app()
    primary = FakeScreen("DISPLAY-A", "Acme", "Panel 4K", "SN-A")
    secondary = FakeScreen("DISPLAY-B", "Acme", "Panel 4K", "SN-B")
    missing = _identity("DISPLAY-Z", serial="SN-Z")
    dialog = PreferencesDialog(
        audio_output_device=None,
        output_devices=[],
        retina_display=missing,
        screens=[primary, secondary],
    )
    try:
        assert dialog.retina_display_combo.currentIndex() == 0
        assert dialog.retina_display_warning.text()
        assert dialog.retina_display_preference == missing
        assert "next RETINA MELT entry" in dialog.retina_display_note.text()

        themes = ThemeManager.get_instance()
        for theme_id in ("default", "cyber_yellow"):
            dialog.apply_theme(themes.get_theme(theme_id))
            assert "QComboBox" in dialog.styleSheet()
            assert dialog.retina_display_combo is not None

        dialog._on_retina_display_activated(0)
        assert dialog.retina_display_preference is None
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


def test_preferences_distinguish_screens_and_disable_ambiguous_logical_identities():
    app = _app()
    primary = FakeScreen("DISPLAY-A", "Acme", "Panel 4K", "SN-A")
    duplicate_one = FakeScreen("DISPLAY-B", "Acme", "Panel 4K", "DUP")
    duplicate_two = FakeScreen("DISPLAY-C", "Acme", "Panel 4K", "DUP")
    dialog = PreferencesDialog(
        output_devices=[],
        retina_display=screen_identity(duplicate_one),
        screens=[primary, duplicate_one, duplicate_two],
    )
    try:
        assert dialog.retina_display_combo.currentIndex() == 0
        assert "SN-A" in dialog.retina_display_combo.itemText(1)
        assert "DISPLAY-B" in dialog.retina_display_combo.itemText(2)
        assert "DUP" in dialog.retina_display_combo.itemText(2)
        assert dialog.retina_display_combo.model().item(2).isEnabled() is False
        assert dialog.retina_display_combo.model().item(3).isEnabled() is False
        assert dialog.retina_display_preference == screen_identity(duplicate_one)
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


def test_fullscreen_geometry_is_set_from_target_before_showing():
    app = _app()
    target = FakeScreen("DISPLAY-B")
    target.geometry = lambda: QRect(1920, 0, 2560, 1440)
    window = RetinaMeltWindow()
    order = []
    try:
        with patch("toroidamp.ui.fullscreen.pygame.Surface") as surface, \
                patch.object(window, "_apply_visualizer_selection"), \
                patch.object(window, "show_and_pin_hud"), \
                patch.object(window, "setGeometry", side_effect=lambda rect: order.append(("geometry", rect))), \
                patch.object(window, "showFullScreen", side_effect=lambda: order.append(("fullscreen", None))):
            assert window.show_fullscreen_experience(target) is True

        assert order == [("geometry", target.geometry()), ("fullscreen", None)]
        surface.assert_called_once_with((2560, 1440))
    finally:
        window.hide()
        window.close()
        app.processEvents()


def test_window_manager_applies_display_only_at_entry_and_exits_if_it_is_removed():
    app = _app()
    primary = FakeScreen("DISPLAY-A", "Acme", "Panel 4K", "SN-A")
    selected = FakeScreen("DISPLAY-B", "Acme", "Panel 4K", "SN-B")

    with tempfile.TemporaryDirectory() as temp_dir:
        session_path = Path(temp_dir) / "session.json"
        session_manager = SessionManager(str(session_path))
        session_manager.state.retina_display = screen_identity(selected)
        session_manager.save()
        handoff = AnalysisHandoff(2048)
        player = PlayerEngine(handoff=handoff)
        with patch("toroidamp.ui.window_manager.enumerate_output_devices", return_value=([], None)):
            wm = WindowManager(
                player=player,
                handoff=handoff,
                playlist=PlaylistManager(),
                session_manager=session_manager,
            )

        try:
            with patch.object(QGuiApplication, "screens", return_value=[primary, selected]), \
                    patch.object(QGuiApplication, "primaryScreen", return_value=primary), \
                    patch.object(wm.retina_melt, "show_fullscreen_experience", return_value=True) as show_retina:
                wm._enter_retina_melt()
            show_retina.assert_called_once_with(selected)
            assert wm._retina_active_screen is selected
            assert player.state == PlaybackState.STOPPED

            # Saving a new preference does not move the already active window.
            dialog = PreferencesDialog(
                output_devices=[],
                retina_display=screen_identity(selected),
                screens=[primary, selected],
            )
            try:
                assert dialog.retina_display_combo.currentIndex() == 2
                dialog.retina_display_combo.setCurrentIndex(1)
                dialog._on_retina_display_activated(1)
                wm._preferences_dialog = dialog
                wm._save_preferences()
                assert wm._retina_active_screen is selected
                assert SessionManager(str(session_path)).load().retina_display == screen_identity(primary)
            finally:
                dialog.close()
                dialog.deleteLater()

            with patch.object(wm.retina_melt, "isVisible", return_value=True):
                wm._enter_retina_melt()
            show_retina.assert_called_once_with(selected)

            with patch.object(wm.retina_melt, "isVisible", return_value=False):
                wm._on_screen_removed(primary)
                wm._on_screen_removed(selected)
                assert wm._retina_active_screen is None
                assert wm.chassis.isVisible()

            # The new request is resolved on the next entry only.
            with patch.object(QGuiApplication, "screens", return_value=[primary, selected]), \
                    patch.object(QGuiApplication, "primaryScreen", return_value=primary), \
                    patch.object(wm.retina_melt, "show_fullscreen_experience", return_value=True) as show_next:
                wm._enter_retina_melt()
            show_next.assert_called_once_with(primary)
        finally:
            wm.shutdown()
            app.processEvents()
