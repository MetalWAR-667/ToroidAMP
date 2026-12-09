"""Focused UI and persistence tests for DSP-002C."""

import json
import os
from unittest.mock import patch
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect, QSize
from PySide6.QtWidgets import QApplication

from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.equalizer import EqualizerSettings
from toroidamp.audio.equalizer_presets import EQUALIZER_PRESETS
from toroidamp.audio.player import PlaybackState, PlayerEngine
from toroidamp.audio.playlist import PlaylistManager
from toroidamp.session import SessionManager
from toroidamp.ui.equalizer_dialog import EqualizerDialog
from toroidamp.ui import equalizer_dialog as equalizer_dialog_module
from toroidamp.ui.theme import ThemeManager
from toroidamp.ui.window_manager import WindowManager


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def default_theme(app):
    themes = ThemeManager.get_instance()
    themes.set_theme("default")
    yield
    themes.set_theme("default")


def test_eq_defaults_and_old_or_incomplete_sessions_restore_flat_bypass(tmp_path):
    path = tmp_path / "session.json"
    manager = SessionManager(str(path))
    state = manager.load()
    assert state.equalizer_bypass is True
    assert state.equalizer_band_gains_db == [0.0] * 10
    assert state.equalizer_preamp_db == 0.0
    assert state.equalizer_preset_id == "flat"

    path.write_text(json.dumps({"version": 1, "volume": 0.4}), encoding="utf-8")
    legacy = SessionManager(str(path)).load()
    assert legacy.equalizer_band_gains_db == [0.0] * 10
    assert legacy.equalizer_bypass is True

    path.write_text(json.dumps({
        "equalizer_bypass": False,
        "equalizer_band_gains_db": [1.0] * 10,
    }), encoding="utf-8")
    incomplete = SessionManager(str(path)).load()
    assert incomplete.equalizer_band_gains_db == [0.0] * 10
    assert incomplete.equalizer_preset_id == "flat"


def test_eq_session_validates_and_round_trips_settings(tmp_path):
    path = tmp_path / "session.json"
    manager = SessionManager(str(path))
    manager.load()
    preset = EQUALIZER_PRESETS["rock"]
    manager.state.equalizer_bypass = False
    manager.state.equalizer_band_gains_db = list(preset.band_gains_db)
    manager.state.equalizer_preamp_db = preset.preamp_db
    manager.state.equalizer_preset_id = preset.preset_id
    manager.save()

    restored = SessionManager(str(path)).load()
    assert restored.equalizer_bypass is False
    assert restored.equalizer_band_gains_db == list(preset.band_gains_db)
    assert restored.equalizer_preamp_db == preset.preamp_db
    assert restored.equalizer_preset_id == "rock"

    data = json.loads(path.read_text(encoding="utf-8"))
    data["equalizer_band_gains_db"][0] = 50
    path.write_text(json.dumps(data), encoding="utf-8")
    invalid = SessionManager(str(path)).load()
    assert invalid.equalizer_bypass is True
    assert invalid.equalizer_band_gains_db == [0.0] * 10


@pytest.mark.parametrize(
    "invalid_gain",
    [10**400, float("nan"), float("inf"), True, "12"],
    ids=("huge-json-integer", "nan", "infinity", "boolean", "string"),
)
def test_invalid_eq_gain_defaults_eq_without_discarding_valid_session(tmp_path, invalid_gain):
    path = tmp_path / "session.json"
    valid_playlist = [
        {"filepath": "kept.wav", "title": "Kept track", "duration": 12.5}
    ]
    payload = {
        "version": 1,
        "scale": "mini",
        "volume": 0.27,
        "fade_enabled": False,
        "shuffle": True,
        "repeat": True,
        "theme_id": "cyber_yellow",
        "play_welcome_announcement": False,
        "playlist_files": valid_playlist,
        "equalizer_bypass": False,
        "equalizer_band_gains_db": [invalid_gain] + [0.0] * 9,
        "equalizer_preamp_db": 3.0,
        "equalizer_preset_id": "custom",
    }
    # json.dumps emits large integers as decimal JSON tokens (400 digits, well
    # below Python's parser digit limit), so json.load reaches the EQ validator.
    path.write_text(json.dumps(payload), encoding="utf-8")

    restored = SessionManager(str(path)).load()

    assert restored.volume == 0.27
    assert restored.playlist_files == valid_playlist
    assert restored.scale == "mini"
    assert restored.fade_enabled is False
    assert restored.shuffle is True
    assert restored.repeat is True
    assert restored.theme_id == "cyber_yellow"
    assert restored.play_welcome_announcement is False
    assert restored.equalizer_bypass is True
    assert restored.equalizer_band_gains_db == [0.0] * 10
    assert restored.equalizer_preamp_db == 0.0
    assert restored.equalizer_preset_id == "flat"


def test_eq_dialog_presets_custom_bypass_reset_and_themes(app):
    assert set(EQUALIZER_PRESETS) == {"flat", "rock", "electronic", "vocal", "bass_boost"}
    assert all(len(preset.band_gains_db) == 10 for preset in EQUALIZER_PRESETS.values())
    assert all(-12.0 <= preset.preamp_db <= 12.0 for preset in EQUALIZER_PRESETS.values())
    dialog = EqualizerDialog(EqualizerSettings(), "flat")
    changes = []
    resets = []
    dialog.settings_changed.connect(lambda settings, preset: changes.append((settings, preset)))
    dialog.reset_requested.connect(lambda: resets.append(True))

    dialog.preset_combo.setCurrentIndex(dialog.preset_combo.findData("bass_boost"))
    dialog.preset_combo.activated.emit(dialog.preset_combo.currentIndex())
    assert dialog.settings.band_gains_db == EQUALIZER_PRESETS["bass_boost"].band_gains_db
    assert dialog.settings.preamp_db == EQUALIZER_PRESETS["bass_boost"].preamp_db
    assert changes[-1][1] == "bass_boost"

    dialog.band_sliders[4].setValue(17)
    assert dialog.settings.band_gains_db[4] == 1.7
    assert dialog.preset_id == "custom"
    dialog.bypass_checkbox.setChecked(False)
    assert dialog.settings.bypass is False

    themes = ThemeManager.get_instance()
    themes.set_theme("cyber_yellow")
    assert "#ffd700" in dialog.styleSheet().lower()
    themes.set_theme("default")
    assert "#00f0ff" in dialog.styleSheet().lower()

    dialog.reset_button.click()
    assert dialog.settings == EqualizerSettings()
    assert dialog.preset_id == "flat"
    assert resets == [True]
    dialog.deleteLater()
    app.processEvents()


def test_equalizer_uses_module_shell_chrome_matching_playlist(app):
    from PySide6.QtCore import Qt
    from toroidamp.ui.modules.base import ModuleShell
    from toroidamp.ui.neon import ReactiveNeonController
    from toroidamp.ui.theme import ThemeManager

    dialog = EqualizerDialog(EqualizerSettings(), "flat")
    assert isinstance(dialog, ModuleShell)
    assert bool(dialog.windowFlags() & Qt.FramelessWindowHint)
    assert dialog.title_label.text() == "// MODULE: EQUALIZER"
    assert dialog.btn_reset is not None
    assert dialog.btn_close is not None

    # Reactive neon border + both production themes apply cleanly
    neon_state = ReactiveNeonController().update(0.016, None)
    dialog.apply_neon_state(neon_state)
    tm = ThemeManager.get_instance()
    prev_theme_id = tm.current_theme.id
    try:
        for theme_id in ("default", "cyber_yellow"):
            tm.set_theme(theme_id)
            assert dialog._current_theme.id == theme_id
    finally:
        tm.set_theme(prev_theme_id)

    # Clicking module close button hides without destroying
    vis_events = []
    dialog.visibility_changed.connect(vis_events.append)
    dialog.show()
    app.processEvents()
    dialog.btn_close.click()
    app.processEvents()
    assert not dialog.isVisible()
    assert vis_events[-1] is False

    dialog.deleteLater()
    app.processEvents()


def test_eq_dialog_geometry_stays_fully_inside_available_screen():
    available = QRect(0, 0, 1920, 1080)
    player = QRect(20, 200, 420, 135)
    player_target, panel = EqualizerDialog.position_pair_left_of_player(
        player, QSize(420, 135), QSize(600, 390), available
    )
    assert panel.right() + 8 < player_target.left()
    assert player_target.left() >= 608
    assert panel.top() == 200
    assert panel.right() < available.right()
    assert panel.bottom() < available.bottom()
    offscreen = EqualizerDialog.clamp_geometry(QRect(-1000, 900, 600, 390), available)
    assert available.contains(offscreen)


def test_eq_window_persists_on_hide_and_live_update_does_not_change_playback(app, tmp_path):
    session = SessionManager(str(tmp_path / "session.json"))
    engine = PlayerEngine(AnalysisHandoff(buffer_frames=128))
    playlist = PlaylistManager()
    wm = WindowManager(engine, engine.handoff, playlist, session)
    try:
        assert wm._equalizer_dialog is None  # never auto-opens at startup
        assert wm.chassis.chip_eq.parentWidget() is wm.chassis.chip_fade.parentWidget()
        chip_layout = wm.chassis.chip_fade.parentWidget().layout()
        assert chip_layout.indexOf(wm.chassis.chip_eq) == chip_layout.indexOf(wm.chassis.chip_fade) + 1
        engine._state = PlaybackState.PLAYING
        engine._position_seconds = 12.5
        before_items = list(playlist.items)
        before_stream = engine._stream

        wm._toggle_equalizer(True)
        dialog = wm._equalizer_dialog
        assert dialog is not None and dialog.isVisible()
        dialog.preset_combo.setCurrentIndex(dialog.preset_combo.findData("vocal"))
        dialog.preset_combo.activated.emit(dialog.preset_combo.currentIndex())
        assert engine.equalizer_settings.band_gains_db == EQUALIZER_PRESETS["vocal"].band_gains_db
        assert engine.state is PlaybackState.PLAYING
        assert engine.position == 12.5
        assert engine._stream is before_stream
        assert playlist.items == before_items

        wm._toggle_equalizer(False)
        app.processEvents()
        restored = SessionManager(str(tmp_path / "session.json")).load()
        assert restored.equalizer_preset_id == "vocal"
        assert not dialog.isVisible()

        wm._toggle_equalizer(True)
        assert wm._equalizer_dialog is dialog
        assert dialog.isVisible()
        assert dialog.settings.band_gains_db == EQUALIZER_PRESETS["vocal"].band_gains_db
        assert engine.state is PlaybackState.PLAYING
        assert engine.position == 12.5
    finally:
        wm.shutdown()
        wm.deleteLater()
        app.processEvents()


def _mock_retina_visibility(wm, monkeypatch):
    state = {"visible": False}
    monkeypatch.setattr(wm.retina_melt, "isVisible", lambda: state["visible"])
    monkeypatch.setattr(
        wm.retina_melt,
        "show_fullscreen_experience",
        lambda _screen: state.update(visible=True) or True,
    )
    monkeypatch.setattr(
        wm.retina_melt,
        "hide",
        lambda: state.update(visible=False),
    )
    return state


def _create_eq_window(wm):
    wm._toggle_equalizer(True)
    assert wm._equalizer_dialog is not None
    return wm._equalizer_dialog


def test_retina_hides_and_restores_eq_only_when_it_was_visible(app, tmp_path, monkeypatch):
    engine = PlayerEngine(AnalysisHandoff(buffer_frames=128))
    wm = WindowManager(engine, engine.handoff, PlaylistManager(), SessionManager(str(tmp_path / "session.json")))
    state = _mock_retina_visibility(wm, monkeypatch)
    try:
        panel = _create_eq_window(wm)
        panel.band_sliders[2].setValue(25)
        expected_settings = wm.player_engine.equalizer_settings
        wm.player_engine._state = PlaybackState.PLAYING
        wm.player_engine._position_seconds = 9.25

        wm._enter_retina_melt()
        assert state["visible"] is True
        assert not panel.isVisible()
        assert wm._retina_restore_equalizer is True
        assert wm.player_engine.equalizer_settings == expected_settings
        assert wm.player_engine.state is PlaybackState.PLAYING
        assert wm.player_engine.position == 9.25

        # Ordinary exit restores the panel; reentry followed by Alt+F4 uses
        # the same transition and must restore it exactly once.
        wm._exit_retina_melt()
        assert panel.isVisible()
        assert wm._retina_restore_equalizer is False
        wm._enter_retina_melt()
        assert not panel.isVisible()
        assert wm.retina_melt.close() is False
        assert panel.isVisible()
        assert state["visible"] is False

        # A panel hidden before entry stays hidden after the next exit.
        panel.hide()
        wm._enter_retina_melt()
        assert wm._retina_restore_equalizer is False
        wm._exit_retina_melt()
        assert not panel.isVisible()
    finally:
        wm.shutdown()
        wm.deleteLater()
        app.processEvents()


def test_retina_disconnect_restores_visible_eq_and_shutdown_does_not(app, tmp_path, monkeypatch):
    engine = PlayerEngine(AnalysisHandoff(buffer_frames=128))
    wm = WindowManager(engine, engine.handoff, PlaylistManager(), SessionManager(str(tmp_path / "session.json")))
    state = _mock_retina_visibility(wm, monkeypatch)
    try:
        panel = _create_eq_window(wm)
        wm._enter_retina_melt()
        removed = wm._retina_active_screen
        wm._on_screen_removed(removed)
        assert state["visible"] is False
        assert panel.isVisible()
        assert wm._retina_restore_equalizer is False

        wm._enter_retina_melt()
        assert not panel.isVisible()
        with patch.object(panel, "show", wraps=panel.show) as panel_show, \
                patch.object(wm.player_engine, "stop"), \
                patch.object(wm.player_engine, "close"), \
                patch.object(wm.retina_melt.gpu_canvas, "cleanupGL"), \
                patch.object(wm.vis_mod.gpu_canvas, "cleanupGL"):
            wm.tray_icon.exit_requested.emit()
        assert wm._is_shutting_down
        assert wm._retina_restore_equalizer is False
        panel_show.assert_not_called()
        assert not panel.isVisible()
    finally:
        wm.deleteLater()
        app.processEvents()
