"""Focused sleep timer deadline, UI, and lifecycle tests."""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

from toroidamp.audio.player import PlaybackState
from toroidamp.session import SessionManager
from toroidamp.ui.preferences_dialog import PreferencesDialog
from toroidamp.ui.sleep_timer import SleepTimer
from toroidamp.ui.theme import ThemeManager
from toroidamp.ui.window_manager import WindowManager
from tools.validate_sleep_timer_10s import make_accelerated_window_manager


def ensure_app():
    return QApplication.instance() or QApplication([])


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def make_timer_window_manager(clock, state):
    ensure_app()
    wm = WindowManager.__new__(WindowManager)
    wm._is_shutting_down = False
    wm._sleep_timer_selected_minutes = 15
    wm._preferences_dialog = None
    wm.player_engine = MagicMock()
    wm.player_engine.state = state
    wm._stop_playback = MagicMock()
    wm.sleep_timer = SleepTimer(clock=clock)
    wm.sleep_timer.expired.connect(lambda: WindowManager._on_sleep_timer_expired(wm))
    return wm


def test_sleep_timer_expires_from_monotonic_deadline_not_callback_count():
    ensure_app()
    clock = FakeClock()
    timer = SleepTimer(clock=clock)
    expired = []
    remaining = []
    timer.expired.connect(lambda: expired.append(True))
    timer.remaining_changed.connect(remaining.append)
    try:
        timer.start(15)
        assert timer.remaining_seconds == 900
        assert timer._timer.isActive()

        clock.advance(899.5)
        timer._check_deadline()
        assert timer.remaining_seconds == 1
        assert not expired

        clock.advance(0.6)
        timer._check_deadline()
        assert expired == [True]
        assert remaining[-1] == 0
        assert not timer.is_active
        assert not timer._timer.isActive()
    finally:
        timer.cancel()
        timer.deleteLater()


def test_sleep_timer_cancel_prevents_expiry_and_replacement_resets_deadline():
    ensure_app()
    clock = FakeClock()
    timer = SleepTimer(clock=clock)
    expired = []
    timer.expired.connect(lambda: expired.append(True))
    try:
        timer.start(15)
        clock.advance(120)
        timer.start(30)
        assert timer.duration_minutes == 30
        assert timer.remaining_seconds == 1800

        clock.advance(1799)
        timer._check_deadline()
        assert not expired
        clock.advance(1)
        timer._check_deadline()
        assert expired == [True]

        timer.start(60)
        assert timer.cancel()
        assert not timer.cancel()
        clock.advance(3600)
        timer._check_deadline()
        assert expired == [True]
        assert not timer.is_active
    finally:
        timer.cancel()
        timer.deleteLater()


def test_sleep_timer_accepts_only_the_four_offered_durations():
    ensure_app()
    timer = SleepTimer(clock=FakeClock())
    try:
        for duration in (15, 30, 60, 90):
            timer.start(duration)
            assert timer.duration_minutes == duration
        try:
            timer.start(45)
        except ValueError:
            pass
        else:
            raise AssertionError("Unsupported durations must be rejected")
    finally:
        timer.cancel()
        timer.deleteLater()


def test_development_launcher_injects_10_seconds_and_uses_same_stop_route():
    class CaptureWindowManager:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    accelerated_class = make_accelerated_window_manager(CaptureWindowManager)
    captured = accelerated_class()
    assert captured.kwargs["sleep_timer_development_duration_override_seconds"] == 10

    clock = FakeClock()
    wm = make_timer_window_manager(clock, PlaybackState.PLAYING)
    wm.sleep_timer.deleteLater()
    wm.sleep_timer = SleepTimer(
        clock=clock,
        development_duration_override_seconds=(
            captured.kwargs["sleep_timer_development_duration_override_seconds"]
        ),
    )
    wm.sleep_timer.expired.connect(lambda: WindowManager._on_sleep_timer_expired(wm))
    wm.player_engine.stop = MagicMock()
    wm._stop_playback = WindowManager._stop_playback.__get__(wm)

    wm._on_sleep_timer_requested(True, 15)
    assert wm.sleep_timer.remaining_seconds == 10
    clock.advance(10)
    wm.sleep_timer._check_deadline()

    wm.player_engine.stop.assert_called_once_with()
    assert not wm.sleep_timer.is_active
    wm.sleep_timer.deleteLater()


def test_pyinstaller_entrypoint_does_not_reference_development_launcher():
    spec = Path("packaging/toroidamp.spec").read_text(encoding="utf-8")
    entrypoint = Path("packaging/run_toroidamp.py").read_text(encoding="utf-8")
    assert 'ENTRY_SCRIPT = os.path.join(REPO_ROOT, "packaging", "run_toroidamp.py")' in spec
    assert "validate_sleep_timer_10s" not in spec
    assert "validate_sleep_timer_10s" not in entrypoint


def test_development_override_rejects_any_duration_other_than_ten_seconds():
    try:
        SleepTimer(development_duration_override_seconds=15)
    except ValueError:
        pass
    else:
        raise AssertionError("Only the fixed 10-second development probe is permitted")


def test_expiry_requests_existing_stop_for_playing_and_paused_but_not_stopped():
    for state in (PlaybackState.PLAYING, PlaybackState.PAUSED):
        clock = FakeClock()
        wm = make_timer_window_manager(clock, state)
        wm._stop_playback = WindowManager._stop_playback.__get__(wm)
        wm.player_engine.stop = MagicMock()
        wm._on_sleep_timer_requested(True, 15)
        clock.advance(15 * 60)
        wm.sleep_timer._check_deadline()
        wm.player_engine.stop.assert_called_once_with()
        wm.sleep_timer.deleteLater()

    clock = FakeClock()
    stopped = make_timer_window_manager(clock, PlaybackState.STOPPED)
    stopped._stop_playback = WindowManager._stop_playback.__get__(stopped)
    stopped.player_engine.stop = MagicMock()
    stopped._on_sleep_timer_requested(True, 15)
    clock.advance(15 * 60)
    stopped.sleep_timer._check_deadline()
    stopped.player_engine.stop.assert_not_called()
    stopped.sleep_timer.deleteLater()


def test_preferences_timer_check_duration_and_remaining_status_are_session_only():
    app = QApplication.instance() or QApplication([])
    theme_manager = ThemeManager.get_instance()
    original_theme = theme_manager.active_theme_id
    dialog = PreferencesDialog(output_devices=[], inventory_error="mock inventory")
    requests = []
    dialog.sleep_timer_requested.connect(lambda active, minutes: requests.append((active, minutes)))
    try:
        assert [dialog.sleep_timer_duration_combo.itemData(i) for i in range(4)] == [
            15, 30, 60, 90
        ]
        dialog.sleep_timer_checkbox.setChecked(True)
        assert requests == [(True, 15)]
        dialog.sleep_timer_duration_combo.setCurrentIndex(2)
        assert requests[-1] == (True, 60)
        dialog.sleep_timer_checkbox.setChecked(False)
        assert requests[-1] == (False, 60)

        count_before_sync = len(requests)
        dialog.set_sleep_timer_status(True, 60, 3599)
        assert dialog.sleep_timer_checkbox.isChecked()
        assert dialog.sleep_timer_duration_combo.currentData() == 60
        assert dialog.sleep_timer_status.text() == "Stops in 59:59 remaining."
        assert len(requests) == count_before_sync

        for theme_id in ("default", "cyber_yellow"):
            theme = theme_manager.get_theme(theme_id)
            dialog.apply_theme(theme)
            assert theme.palette.primary in dialog.styleSheet()
            assert theme.palette.bg_surface in dialog.styleSheet()
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()
        theme_manager.set_theme(original_theme)


def test_sleep_timer_state_is_not_written_to_session():
    clock = FakeClock()
    wm = make_timer_window_manager(clock, PlaybackState.PLAYING)
    wm._on_sleep_timer_requested(True, 30)
    with tempfile.TemporaryDirectory() as temp_dir:
        session_path = Path(temp_dir) / "session.json"
        manager = SessionManager(custom_path=str(session_path))
        manager.load()
        manager.save()
        saved = json.loads(session_path.read_text(encoding="utf-8"))
    assert "sleep_timer" not in saved
    assert wm.sleep_timer.is_active
    wm.sleep_timer.cancel()
    wm.sleep_timer.deleteLater()


def test_window_manager_shutdown_cancels_timer_and_prevents_late_expiry():
    app = ensure_app()
    clock = FakeClock()
    wm = WindowManager.__new__(WindowManager)
    wm._is_shutting_down = False
    wm.sleep_timer = SleepTimer(clock=clock)
    wm.sleep_timer.expired.connect(lambda: WindowManager._on_sleep_timer_expired(wm))
    wm._preferences_dialog = None
    wm._equalizer_dialog = None
    wm._equalizer_save_timer = MagicMock()
    wm._retina_restore_equalizer = False
    wm._sleep_timer_selected_minutes = 15
    wm.save_current_session = MagicMock()
    wm.render_timer = MagicMock()
    wm.snap_timer = MagicMock()
    wm.player_engine = MagicMock()
    wm.osd = MagicMock()
    wm.global_media_keys = MagicMock()
    wm.shortcut_filter = QObject()
    wm.vis_mod = MagicMock()
    wm.retina_melt = MagicMock()
    wm.pl_mod = MagicMock()
    wm.chassis = MagicMock()
    wm.tray_icon = MagicMock()
    wm._stop_playback = MagicMock()
    timer_expirations = []
    wm.sleep_timer.expired.connect(lambda: timer_expirations.append(True))
    wm.sleep_timer.start(15)
    try:
        with patch("toroidamp.ui.window_manager.QApplication.quit"):
            WindowManager.shutdown(wm)
        assert wm._is_shutting_down
        assert not wm.sleep_timer.is_active
        assert not wm.sleep_timer._timer.isActive()

        clock.advance(3600)
        wm.sleep_timer._check_deadline()
        WindowManager._on_sleep_timer_expired(wm)
        assert not timer_expirations
        wm._stop_playback.assert_not_called()
        wm.player_engine.stop.assert_called_once_with()  # Normal shutdown only.
    finally:
        wm.sleep_timer.cancel()
        wm.sleep_timer.deleteLater()
