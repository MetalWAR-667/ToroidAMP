"""Focused tests for the transient, queue-first Play Next behavior."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QApplication

from toroidamp.audio.player import PlaybackState
from toroidamp.audio.playlist import PlaylistManager
from toroidamp.playback_history import PlaybackHistory
from toroidamp.session import SessionManager
from toroidamp.ui.modules import playlist_module
from toroidamp.ui.modules.playlist_module import PlaylistModule
from toroidamp.ui.window_manager import WindowManager


def make_playlist(count=4):
    manager = PlaylistManager()
    for index in range(count):
        manager.add_file(f"C:/music/track_{index}.ogg", title=f"Track {index}")
    return manager


def make_window_manager(manager, player_state=PlaybackState.STOPPED):
    wm = WindowManager.__new__(WindowManager)
    wm.playlist = manager
    wm.player_engine = MagicMock()
    wm.player_engine.state = player_state
    wm.player_engine.crossfade_duration = 0.0
    wm.pl_mod = MagicMock()
    wm.retina_melt = MagicMock()
    wm.retina_melt.isVisible.return_value = True
    wm.osd = MagicMock()
    wm.chassis = MagicMock()
    wm.playback_history = PlaybackHistory()
    wm._history_dialog = None
    wm._equalizer_dialog = None
    wm.played_files = []
    wm.load_and_play = lambda filepath, use_crossfade=True: wm.played_files.append(filepath)
    return wm


class TestPlayNextQueue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_single_request_is_fifo_and_does_not_change_canonical_order(self):
        manager = make_playlist()
        order_before = [item.filepath for item in manager.items]
        current_before = manager.current_index

        self.assertTrue(manager.queue_play_next(2))
        self.assertEqual(manager.play_next_queue_count, 1)
        self.assertEqual([item.filepath for item in manager.items], order_before)
        self.assertEqual(manager.current_index, current_before)
        self.assertEqual(manager.get_next_playback_index(), (2, True))
        self.assertEqual(manager.play_next_queue_count, 0)
        self.assertEqual(manager.get_next_playback_index(), (1, False))

    def test_multiple_requests_are_fifo_even_with_shuffle_and_repeat(self):
        manager = make_playlist(3)
        with patch("toroidamp.audio.playlist.random.shuffle", side_effect=lambda order: order.reverse()):
            manager.shuffle = True
        manager.repeat = True
        manager.current_index = 0
        manager.queue_play_next(2)
        manager.queue_play_next(1)

        self.assertEqual(manager.get_next_playback_index(), (2, True))
        self.assertEqual(manager.get_next_playback_index(), (1, True))
        self.assertEqual(manager.get_next_playback_index(), (2, False))

    def test_queue_precedes_shuffle_and_repeat_then_ordinary_rules_resume(self):
        for shuffle in (False, True):
            for repeat in (False, True):
                manager = make_playlist(3)
                with patch("toroidamp.audio.playlist.random.shuffle", side_effect=lambda order: order.reverse()):
                    manager.shuffle = shuffle
                manager.repeat = repeat
                manager.current_index = 2 if not shuffle else 0  # Last entry in each active order.
                manager.queue_play_next(1)

                self.assertEqual(manager.get_next_playback_index(), (1, True))
                expected = (0 if not shuffle else 2, False) if repeat else (None, False)
                self.assertEqual(manager.get_next_playback_index(), expected)

    def test_reorder_keeps_queued_entry_identity_and_resolves_its_new_index(self):
        manager = make_playlist(4)
        target = manager.items[1]
        manager.queue_play_next(1)
        manager.move_item(1, 3)

        index, queued = manager.get_next_playback_index()
        self.assertTrue(queued)
        self.assertEqual(index, 3)
        self.assertIs(manager.items[index], target)

    def test_remove_invalidates_only_requests_for_removed_entry_and_handles_duplicates(self):
        manager = PlaylistManager()
        manager.add_file("C:/music/same.ogg", title="Duplicate A")
        manager.add_file("C:/music/same.ogg", title="Duplicate B")
        manager.queue_play_next(0)
        manager.queue_play_next(1)
        manager.remove_at(0)

        self.assertEqual(manager.play_next_queue_count, 1)
        index, queued = manager.get_next_playback_index()
        self.assertTrue(queued)
        self.assertEqual(index, 0)
        self.assertEqual(manager.items[index].title, "Duplicate B")

    def test_clear_and_sanitize_discard_requests_for_removed_entries(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "temporary.ogg"
            path.write_bytes(b"mock")
            manager = PlaylistManager()
            manager.add_file(str(path))
            manager.queue_play_next(0)
            path.unlink()
            manager.sanitize()
            self.assertEqual(manager.play_next_queue_count, 0)

        manager = make_playlist(2)
        manager.queue_play_next(0)
        manager.clear()
        self.assertEqual(manager.play_next_queue_count, 0)
        self.assertEqual(manager.get_next_playback_index(), (None, False))

    def test_adding_while_stopped_does_not_autoplay_and_initial_play_stays_shuffle_aware(self):
        manager = make_playlist(3)
        with patch("toroidamp.audio.playlist.random.shuffle", side_effect=lambda order: order.reverse()):
            manager.shuffle = True
        wm = make_window_manager(manager)
        wm._queue_play_next(1)

        self.assertEqual(manager.current_index, 0)
        self.assertEqual(wm.played_files, [])
        self.assertEqual(manager.get_initial_playback_index(), 2)
        self.assertEqual(manager.play_next_queue_count, 1)

    def test_manual_next_consumes_queue_and_crossfade_receives_that_same_target(self):
        manager = make_playlist(3)
        manager.current_index = 0
        manager.queue_play_next(2)
        wm = make_window_manager(manager, PlaybackState.PLAYING)
        wm.player_engine.crossfade_duration = 1.0
        wm.player_engine.load_and_crossfade = MagicMock()
        wm.load_and_play = WindowManager.load_and_play.__get__(wm)

        wm._play_next()

        self.assertEqual(manager.current_index, 2)
        wm.player_engine.load_and_crossfade.assert_called_once_with(manager.items[2].filepath)
        self.assertEqual(manager.play_next_queue_count, 0)

    def test_request_added_during_active_crossfade_waits_for_next_advance(self):
        manager = make_playlist(4)
        manager.current_index = 0
        wm = make_window_manager(manager, PlaybackState.PLAYING)
        wm.player_engine.crossfade_duration = 1.0
        active_decoder = object()
        outgoing_decoder = object()
        next_decoder = object()
        wm.player_engine._active_decoder = active_decoder
        wm.player_engine._outgoing_decoder = None
        wm.player_engine._current_filepath = manager.items[0].filepath
        crossfade_targets = []

        def begin_crossfade(filepath):
            crossfade_targets.append(filepath)
            wm.player_engine._outgoing_decoder = wm.player_engine._active_decoder
            wm.player_engine._active_decoder = next_decoder
            wm.player_engine._current_filepath = filepath
            return True

        wm.player_engine.load_and_crossfade.side_effect = begin_crossfade
        wm.load_and_play = WindowManager.load_and_play.__get__(wm)

        # A normal manual Next starts the in-flight transition to track 1.
        wm._play_next()
        self.assertEqual(manager.current_index, 1)
        self.assertEqual(crossfade_targets, [manager.items[1].filepath])
        self.assertIs(wm.player_engine._active_decoder, next_decoder)
        self.assertIs(wm.player_engine._outgoing_decoder, active_decoder)

        # Queueing during that transition must not replace either decoder/target.
        wm._queue_play_next(3)
        self.assertEqual(manager.play_next_queue_count, 1)
        self.assertEqual(manager.current_index, 1)
        self.assertEqual(crossfade_targets, [manager.items[1].filepath])
        self.assertIs(wm.player_engine._active_decoder, next_decoder)
        self.assertIs(wm.player_engine._outgoing_decoder, active_decoder)
        self.assertEqual(wm.player_engine._current_filepath, manager.items[1].filepath)

        # Once the transition and track finish, the next natural advance loads
        # the pending queue item, consuming it exactly once.
        wm.player_engine._outgoing_decoder = None
        wm.player_engine.state = PlaybackState.STOPPED
        wm.player_engine.load = MagicMock()
        wm.player_engine.play = MagicMock()
        wm.player_engine.check_and_clear_error.return_value = (False, "", "")
        wm.player_engine.consume_natural_eof.return_value = True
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

        wm._tick()

        self.assertEqual(manager.current_index, 3)
        wm.player_engine.load.assert_called_once_with(manager.items[3].filepath)
        wm.player_engine.play.assert_called_once_with()
        self.assertEqual(manager.play_next_queue_count, 0)
        self.assertEqual(manager.get_next_playback_index(), (None, False))

    def test_decoder_errors_consume_fifo_then_resume_normal_navigation(self):
        manager = make_playlist(5)
        manager.current_index = 0
        manager.queue_play_next(2)
        manager.queue_play_next(3)
        wm = make_window_manager(manager, PlaybackState.STOPPED)
        wm.player_engine.position = 0.0
        wm.player_engine.duration = 0.0
        wm.player_engine.check_and_clear_error.side_effect = [
            (True, manager.items[0].filepath, "decoder error"),
            (True, manager.items[2].filepath, "decoder error"),
            (True, manager.items[3].filepath, "decoder error"),
        ]
        wm.player_engine.consume_natural_eof.return_value = False
        wm._update_preferences_output_status = MagicMock()
        wm.chassis.mode = "mini"
        wm.handoff = MagicMock()
        wm.neon_controller = MagicMock()
        wm.vis_mod = MagicMock()
        wm.tray_icon = MagicMock()
        wm.vis_mod.isVisible.return_value = False
        wm.pl_mod.isVisible.return_value = False

        wm._tick()
        self.assertEqual(manager.current_index, 2)
        self.assertEqual(wm.played_files, [manager.items[2].filepath])
        self.assertEqual(manager.play_next_queue_count, 1)

        wm._tick()
        self.assertEqual(manager.current_index, 3)
        self.assertEqual(wm.played_files, [manager.items[2].filepath, manager.items[3].filepath])
        self.assertEqual(manager.play_next_queue_count, 0)

        # With no requests left, the same decoder-error path falls back to
        # existing sequential playlist navigation.
        wm._tick()
        self.assertEqual(manager.current_index, 4)
        self.assertEqual(
            wm.played_files,
            [manager.items[2].filepath, manager.items[3].filepath, manager.items[4].filepath],
        )
        self.assertEqual(manager.play_next_queue_count, 0)

    def test_natural_eof_consumes_queue_including_explicit_repeat_of_current_entry(self):
        manager = make_playlist(3)
        manager.current_index = 1
        manager.queue_play_next(1)
        wm = make_window_manager(manager, PlaybackState.STOPPED)

        self.assertTrue(wm._play_resolved_next(skip_current=True))
        self.assertEqual(manager.current_index, 1)
        self.assertEqual(wm.played_files, [manager.items[1].filepath])
        self.assertEqual(manager.play_next_queue_count, 0)

    def test_tick_natural_eof_uses_the_same_queue_first_resolver(self):
        manager = make_playlist(3)
        manager.current_index = 0
        manager.queue_play_next(2)
        wm = make_window_manager(manager, PlaybackState.STOPPED)
        wm.player_engine.position = 0.0
        wm.player_engine.duration = 0.0
        wm.player_engine.check_and_clear_error.return_value = (False, "", "")
        wm.player_engine.consume_natural_eof.return_value = True
        wm._update_preferences_output_status = MagicMock()
        wm.chassis.mode = "mini"
        wm.handoff = MagicMock()
        wm.neon_controller = MagicMock()
        wm.vis_mod = MagicMock()
        wm.tray_icon = MagicMock()
        wm.vis_mod.isVisible.return_value = False
        wm.pl_mod.isVisible.return_value = False

        wm._tick()

        self.assertEqual(manager.current_index, 2)
        self.assertEqual(wm.played_files, [manager.items[2].filepath])
        self.assertEqual(manager.play_next_queue_count, 0)

    def test_previous_keeps_existing_navigation_and_does_not_consume_queue(self):
        manager = make_playlist(4)
        manager.current_index = 3
        manager.queue_play_next(0)
        wm = make_window_manager(manager)

        wm._play_previous()

        self.assertEqual(manager.current_index, 2)
        self.assertEqual(manager.play_next_queue_count, 1)
        self.assertEqual(wm.played_files, [manager.items[2].filepath])

    def test_queue_is_not_serialized_and_new_manager_restores_empty(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session.json"
            session = SessionManager(custom_path=str(session_path))
            session.load()
            manager = make_playlist(2)
            manager.queue_play_next(1)
            session.state.playlist_files = [
                {"filepath": item.filepath, "title": item.title, "duration": item.duration}
                for item in manager.items
            ]
            session.save()
            saved = json.loads(session_path.read_text(encoding="utf-8"))

            restored_session = SessionManager(custom_path=str(session_path)).load()
            restored_playlist = PlaylistManager()
            for item in restored_session.playlist_files:
                restored_playlist.add_file(item["filepath"], item["title"], item["duration"])

            self.assertNotIn("play_next_queue", saved)
            self.assertEqual(restored_playlist.play_next_queue_count, 0)

    def test_quick_search_context_action_emits_canonical_row_without_mutating_current_track(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = [
                Path(temp_dir) / "00-current.ogg",
                Path(temp_dir) / "01 Café theme.mp3",
                Path(temp_dir) / "02 Café outro 東京.ogg",
            ]
            for path in paths:
                path.write_bytes(b"mock")
            manager = PlaylistManager()
            for index, path in enumerate(paths):
                manager.add_file(str(path), title=f"Track {index}")
            manager.current_index = 0
            module = PlaylistModule(manager)
            module.show()
            module.refresh()
            self.app.processEvents()
            try:
                module.search_edit.setText("café")
                self.assertEqual(module._filtered_indices, [1, 2])
                module.list_widget.item(0).setSelected(True)
                requested = []
                module.play_next_requested.connect(requested.append)
                actions = {}
                with patch("toroidamp.ui.modules.playlist_module.QMenu") as menu_factory:
                    menu = menu_factory.return_value
                    def add_action(label):
                        action = MagicMock()
                        actions[label] = action
                        return action
                    menu.addAction.side_effect = add_action
                    position = module.list_widget.visualItemRect(module.list_widget.item(1)).center()
                    event = QContextMenuEvent(
                        QContextMenuEvent.Reason.Mouse,
                        position,
                        module.list_widget.viewport().mapToGlobal(position),
                    )
                    QApplication.sendEvent(module.list_widget.viewport(), event)
                    callbacks = {
                        label: action.triggered.connect.call_args.args[0]
                        for label, action in actions.items()
                    }
                    callbacks["Play Next"](False)
                self.assertEqual(requested, [2])
                self.assertEqual(manager.current_index, 0)
                self.assertEqual(
                    [item.data(Qt.UserRole) for item in module.list_widget.selectedItems()], [1]
                )
            finally:
                module.close()
                module.deleteLater()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
