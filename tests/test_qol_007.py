"""Focused tests for the transient Playback History feature."""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QAbstractItemView, QApplication

from toroidamp.audio.player import PlaybackState
from toroidamp.audio.playlist import PlaylistManager
from toroidamp.playback_history import PlaybackHistory
from toroidamp.session import SessionManager
from toroidamp.ui.history_dialog import PlaybackHistoryDialog
from toroidamp.ui.theme import ThemeManager
from toroidamp.ui.tray import ToroidTrayIcon
from toroidamp.ui.window_manager import WindowManager


def make_playlist(count=4):
    manager = PlaylistManager()
    for index in range(count):
        manager.add_file(f"C:/music/track_{index}.ogg", title=f"Track {index}")
    return manager


def make_window_manager(manager, state=PlaybackState.STOPPED):
    wm = WindowManager.__new__(WindowManager)
    wm.playlist = manager
    wm.player_engine = MagicMock()
    wm.player_engine.state = state
    wm.player_engine.crossfade_duration = 0.0
    wm.player_engine.has_loaded_track = False
    wm.player_engine.load.side_effect = lambda _path: setattr(
        wm.player_engine, "state", PlaybackState.STOPPED
    )
    wm.player_engine.play.side_effect = lambda: setattr(
        wm.player_engine, "state", PlaybackState.PLAYING
    )
    wm.player_engine.load_and_crossfade.return_value = True
    wm.playback_history = PlaybackHistory()
    wm._history_dialog = None
    wm.pl_mod = MagicMock()
    wm.retina_melt = MagicMock()
    wm.retina_melt.isVisible.return_value = True
    wm.osd = MagicMock()
    wm.chassis = MagicMock()
    wm._equalizer_dialog = None
    wm.played_files = []
    wm.load_and_play = WindowManager.load_and_play.__get__(wm)
    return wm


def prepare_tick(wm, *, errors=None, eof_values=None):
    wm.player_engine.check_and_clear_error.side_effect = errors or [(False, "", "")]
    wm.player_engine.consume_natural_eof.side_effect = eof_values or [False]
    wm.player_engine.position = 0.0
    wm.player_engine.duration = 0.0
    wm._update_preferences_output_status = MagicMock()
    wm.chassis.mode = "mini"
    wm.handoff = MagicMock()
    wm.neon_controller = MagicMock()
    wm.vis_mod = MagicMock()
    wm.tray_icon = MagicMock()
    wm.vis_mod.isVisible.return_value = False
    wm.pl_mod.isVisible.return_value = False


def test_history_is_newest_first_keeps_repeats_and_caps_at_fifty():
    history = PlaybackHistory()
    history.record("C:/music/repeat.ogg", "Repeat")
    history.record("C:/music/repeat.ogg", "Repeat")
    for index in range(50):
        history.record(f"C:/music/{index}.ogg", f"Track {index}")

    assert len(history.entries) == 50
    assert history.entries[0].title == "Track 49"
    assert history.entries[-1].title == "Track 0"
    assert sum(entry.filepath.endswith("repeat.ogg") for entry in history.entries) == 0

    duplicate_history = PlaybackHistory()
    duplicate_history.record("C:/music/repeat.ogg", "Repeat")
    duplicate_history.record("C:/music/repeat.ogg", "Repeat")
    assert [entry.filepath for entry in duplicate_history.entries] == [
        "C:/music/repeat.ogg",
        "C:/music/repeat.ogg",
    ]


def test_effective_initial_play_next_and_eof_starts_are_recorded_including_shuffle_repeat():
    manager = make_playlist()
    with patch("toroidamp.audio.playlist.random.shuffle", side_effect=lambda order: order.reverse()):
        manager.shuffle = True
    manager.repeat = True
    wm = make_window_manager(manager)
    wm.player_engine.has_loaded_track = False

    # QoL-001 initial playback records the active shuffle start.
    wm._toggle_play()
    assert manager.current_index == 3
    assert [entry.title for entry in wm.playback_history.entries] == ["Track 3"]

    # Enqueueing is not a play event; manual Next starts the queued item once.
    wm._queue_play_next(1)
    assert [entry.title for entry in wm.playback_history.entries] == ["Track 3"]
    wm._play_next()
    assert manager.current_index == 1
    assert [entry.title for entry in wm.playback_history.entries] == ["Track 1", "Track 3"]

    # Natural EOF consumes the next queue entry; after that, ordinary shuffle
    # and repeat progression continue and also record the actual target.
    wm._queue_play_next(2)
    prepare_tick(
        wm,
        errors=[(False, "", "") for _ in range(4)],
        eof_values=[True, True, True, True],
    )
    wm._tick()
    assert manager.current_index == 2
    wm._tick()
    assert manager.current_index == 1  # Next in reversed shuffle order after 2.
    wm._tick()
    assert manager.current_index == 0
    wm._tick()
    assert manager.current_index == 3  # Repeat wraps from the end of the active shuffle order.
    assert [entry.title for entry in wm.playback_history.entries[:4]] == [
        "Track 3", "Track 0", "Track 1", "Track 2"
    ]
    assert wm.playback_history.entries[0].filepath == manager.items[3].filepath


def test_pause_and_resume_do_not_create_new_history_entries():
    manager = make_playlist(2)
    wm = make_window_manager(manager)
    wm._play_index(1)
    assert len(wm.playback_history.entries) == 1

    wm.player_engine.pause = MagicMock()
    wm._toggle_play()
    wm.player_engine.pause.assert_called_once_with()
    wm.player_engine.state = PlaybackState.PAUSED
    play_call_count = wm.player_engine.play.call_count
    wm._toggle_play()
    assert wm.player_engine.play.call_count == play_call_count + 1
    assert len(wm.playback_history.entries) == 1


def test_failed_load_or_audio_start_is_not_recorded():
    manager = make_playlist(2)
    wm = make_window_manager(manager)
    wm.player_engine.load.side_effect = RuntimeError("decoder load failed")

    wm._play_index(1)
    assert wm.playback_history.entries == ()

    wm.player_engine.load.side_effect = None
    wm.player_engine.play.side_effect = None
    wm.player_engine.state = PlaybackState.STOPPED
    wm._play_index(0)
    assert wm.playback_history.entries == ()


def test_crossfade_start_records_destination_once_and_resume_path_is_not_used():
    manager = make_playlist(3)
    wm = make_window_manager(manager, PlaybackState.PLAYING)
    wm.player_engine.crossfade_duration = 1.0
    wm._play_index(2)

    wm.player_engine.load_and_crossfade.assert_called_once_with(manager.items[2].filepath)
    assert [(entry.title, entry.filepath) for entry in wm.playback_history.entries] == [
        ("Track 2", manager.items[2].filepath)
    ]


def test_history_is_not_persisted_or_restored_between_sessions():
    history = PlaybackHistory()
    history.record("C:/music/track.ogg", "Track")
    with tempfile.TemporaryDirectory() as temp_dir:
        session_path = Path(temp_dir) / "session.json"
        session = SessionManager(custom_path=str(session_path))
        session.load()
        session.save()
        saved = json.loads(session_path.read_text(encoding="utf-8"))
        restored = SessionManager(custom_path=str(session_path)).load()

    assert "playback_history" not in saved
    assert not hasattr(restored, "playback_history")
    assert PlaybackHistory().entries == ()


def test_history_dialog_is_read_only_theme_aware_and_disambiguates_rows():
    app = QApplication.instance() or QApplication([])
    theme_manager = ThemeManager.get_instance()
    original_theme = theme_manager.active_theme_id
    dialog = PlaybackHistoryDialog()
    try:
        history = PlaybackHistory()
        history.record("C:/music/other/duplicate.ogg", "Duplicate")
        history.record("C:/music/one/duplicate.ogg", "Duplicate")
        dialog.set_entries(history.entries)

        assert dialog.list_widget.count() == 2
        assert "C:/music/one/duplicate.ogg" in dialog.list_widget.item(0).text()
        assert dialog.list_widget.item(0).text().startswith("01.")
        assert dialog.list_widget.item(1).text().startswith("02.")
        assert dialog.list_widget.selectionMode() == QAbstractItemView.NoSelection

        for theme_id in ("default", "cyber_yellow"):
            theme = theme_manager.get_theme(theme_id)
            dialog.apply_theme(theme)
            assert theme.palette.bg_surface in dialog.styleSheet()
            assert theme.palette.primary in dialog.styleSheet()

        dialog.set_entries(())
        assert not dialog.empty_label.isHidden()
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()
        theme_manager.set_theme(original_theme)


def test_history_opens_from_tray_and_reuses_dialog_without_changing_playback_or_playlist():
    app = QApplication.instance() or QApplication([])
    manager = make_playlist(2)
    original_order = [item.filepath for item in manager.items]
    wm = make_window_manager(manager)
    wm.playback_history.record(manager.items[1].filepath, manager.items[1].title)
    tray = ToroidTrayIcon()
    actions = {action.text(): action for action in tray._menu.actions() if not action.isSeparator()}
    try:
        assert "History" in actions
        tray.history_requested.connect(wm._open_playback_history)
        with patch("toroidamp.ui.window_manager.PlaybackHistoryDialog") as dialog_class:
            dialog = dialog_class.return_value
            actions["History"].trigger()
            first_dialog = wm._history_dialog
            assert first_dialog is dialog
            assert dialog.set_entries.call_args.args[0] == wm.playback_history.entries
            actions["History"].trigger()
            dialog_class.assert_called_once_with(parent=wm)
            assert wm._history_dialog is first_dialog
            assert dialog.set_entries.call_count == 2
        assert [item.filepath for item in manager.items] == original_order
        wm.player_engine.load.assert_not_called()
        wm.player_engine.play.assert_not_called()
    finally:
        tray.hide()
        if wm._history_dialog is not None:
            wm._history_dialog.close()
            wm._history_dialog.deleteLater()
        app.processEvents()
