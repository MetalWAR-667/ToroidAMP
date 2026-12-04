"""Focused mocked-device tests for deferred QoL-005B output routing."""

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.output_devices import OutputDevice, resolve_output_route
from toroidamp.audio.player import PlaybackState, PlayerEngine
from toroidamp.audio.voice import VoiceService
from toroidamp.session import SessionManager
from toroidamp.ui.preferences_dialog import PreferencesDialog


class DummyDecoder:
    def __init__(self):
        self.seek_positions = []

    def seek(self, value):
        self.seek_positions.append(value)

    def read_frames(self, frames):
        return np.full((frames, 2), 0.1, dtype=np.float32)

    def get_sample_rate(self): return 44100
    def get_duration(self): return 30.0
    def get_title(self): return "Mock track"
    def close(self): pass


class FakeStream:
    instances = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.started = False
        self.stopped = False
        self.closed = False
        self.instances.append(self)

    def start(self): self.started = True
    def stop(self): self.stopped = True
    def close(self): self.closed = True


class TestQol005B(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        FakeStream.instances = []
        self.devices = [
            OutputDevice(5, "Studio Speakers", "WASAPI", 2),
            OutputDevice(9, "USB Headphones", "WASAPI", 2),
        ]

    def _routing_patches(self):
        return (
            patch("toroidamp.audio.player.enumerate_output_devices", return_value=(self.devices, None)),
            patch("toroidamp.audio.player.sd.check_output_settings"),
            patch("toroidamp.audio.player.sd.OutputStream", FakeStream),
        )

    def _player(self, preference=None):
        player = PlayerEngine(AnalysisHandoff(buffer_frames=64))
        player._active_decoder = DummyDecoder()
        player.set_output_device_preference(preference)
        return player

    def test_01_stopped_selection_is_resolved_when_stream_opens(self):
        identity = self.devices[0].identity
        player = self._player(identity)
        with self._routing_patches()[0], self._routing_patches()[1], self._routing_patches()[2]:
            player.play()
            self.assertEqual(FakeStream.instances[-1].kwargs["device"], 5)
            player.stop_immediate()

    def test_01b_stream_format_validation_uses_the_loaded_track_sample_rate(self):
        player = self._player(self.devices[0].identity)
        player._sample_rate = 48000
        patches = self._routing_patches()
        with patches[0], patch("toroidamp.audio.player.sd.check_output_settings") as check, patches[2]:
            player.play()
            self.assertEqual(check.call_args.kwargs["samplerate"], 48000)
            player.stop_immediate()

    def test_02_playing_selection_changes_request_without_restarting_stream(self):
        player = self._player(self.devices[0].identity)
        patches = self._routing_patches()
        with patches[0], patches[1], patches[2]:
            player.play()
            active = player._stream
            player.set_output_device_preference(self.devices[1].identity)
            self.assertIs(player._stream, active)
            self.assertEqual(len(FakeStream.instances), 1)
            self.assertTrue(player.output_device_change_pending)
            player.stop_immediate()

    def test_03_paused_selection_waits_for_stop_and_resume_keeps_stream(self):
        player = self._player(self.devices[0].identity)
        patches = self._routing_patches()
        with patches[0], patches[1], patches[2]:
            player.play()
            player.pause()
            active = player._stream
            player.set_output_device_preference(self.devices[1].identity)
            player.play()
            self.assertIs(player._stream, active)
            self.assertEqual(len(FakeStream.instances), 1)
            player.stop_immediate()

    def test_04_completed_fade_stop_closes_stream_and_next_play_uses_latest_request(self):
        player = self._player(self.devices[0].identity)
        patches = self._routing_patches()
        with patches[0], patches[1], patches[2]:
            player.play()
            first = player._stream
            player.set_output_device_preference(self.devices[1].identity)
            player._fade_envelope = 1.0
            player.stop()
            self.assertFalse(first.closed)
            player._audio_callback(np.zeros((9000, 2), dtype=np.float32), 9000, None, None)
            self.assertEqual(player.state, PlaybackState.STOPPED)
            self.assertTrue(player.finalize_deferred_stop())
            self.assertTrue(first.stopped and first.closed)
            player.play()
            self.assertEqual(FakeStream.instances[-1].kwargs["device"], 9)
            player.stop_immediate()

    def test_05_last_selection_replaces_earlier_pending_selection(self):
        player = self._player(self.devices[0].identity)
        player.set_output_device_preference({"name": "Gone", "host_api": "WASAPI"})
        player.set_output_device_preference(self.devices[1].identity)
        self.assertEqual(player.output_device_preference, self.devices[1].identity)

    def test_06_route_resolves_identity_after_runtime_index_changes(self):
        saved = self.devices[0].identity
        changed = [OutputDevice(2, "Other", "WASAPI"), OutputDevice(23, "Studio Speakers", "WASAPI")]
        route = resolve_output_route(saved, changed, lambda **kwargs: None)
        self.assertEqual(route.device_index, 23)
        self.assertEqual(route.device_identity, saved)

    def test_07_missing_and_ambiguous_routes_fall_back_without_erasing_request(self):
        missing = {"name": "Disconnected", "host_api": "WASAPI"}
        calls = []
        route = resolve_output_route(missing, self.devices, lambda **kwargs: calls.append(kwargs))
        self.assertIsNone(route.device_index)
        self.assertIn("could not be resolved", route.fallback_reason)
        self.assertEqual(calls[-1]["device"], None)
        duplicates = [self.devices[0], OutputDevice(12, "Studio Speakers", "WASAPI")]
        ambiguous = resolve_output_route(self.devices[0].identity, duplicates, lambda **kwargs: None)
        self.assertIsNone(ambiguous.device_index)
        self.assertIn("ambiguous", ambiguous.fallback_reason)

    def test_08_incompatible_channels_or_rate_falls_back_to_system_default(self):
        one_channel = [OutputDevice(5, "Mono", "WASAPI", 1)]
        route = resolve_output_route(one_channel[0].identity, one_channel, lambda **kwargs: None)
        self.assertIsNone(route.device_index)
        self.assertIn("incompatible", route.fallback_reason)
        seen = []
        def check(**kwargs):
            seen.append(kwargs)
            if kwargs["device"] is not None:
                raise RuntimeError("sample rate unsupported")
        route = resolve_output_route(self.devices[0].identity, self.devices, check)
        self.assertIsNone(route.device_index)
        self.assertEqual(seen[-1]["device"], None)

    def test_09_failure_of_system_default_is_reported_without_false_playing(self):
        player = self._player({"name": "Gone", "host_api": "WASAPI"})
        patches = self._routing_patches()
        with patches[0], patch("toroidamp.audio.player.sd.check_output_settings", side_effect=RuntimeError("no default")), patches[2]:
            with self.assertRaises(RuntimeError):
                player.play()
        self.assertEqual(player.state, PlaybackState.STOPPED)
        self.assertIsNone(player._stream)
        self.assertIn("no default", player.output_route_error)

    def test_10_output_stream_open_failure_uses_default_and_default_failure_stays_stopped(self):
        player = self._player(self.devices[0].identity)
        class StartFailsForSelected(FakeStream):
            def start(self):
                if self.kwargs["device"] is not None:
                    raise RuntimeError("device unplugged during stream start")
                super().start()
        def stream_factory(**kwargs):
            return StartFailsForSelected(**kwargs)
        with patch("toroidamp.audio.player.enumerate_output_devices", return_value=(self.devices, None)), \
             patch("toroidamp.audio.player.sd.check_output_settings"), \
             patch("toroidamp.audio.player.sd.OutputStream", side_effect=stream_factory):
            player.play()
            self.assertEqual(player._stream.kwargs["device"], None)
            self.assertIn("failed to open", player.output_route_fallback_reason)
            self.assertTrue(FakeStream.instances[0].closed)
            player.stop_immediate()

        player = self._player(self.devices[0].identity)
        def fail_all(**kwargs): raise RuntimeError("endpoint unavailable")
        with patch("toroidamp.audio.player.enumerate_output_devices", return_value=(self.devices, None)), \
             patch("toroidamp.audio.player.sd.check_output_settings"), \
             patch("toroidamp.audio.player.sd.OutputStream", side_effect=fail_all):
            with self.assertRaises(RuntimeError): player.play()
        self.assertEqual(player.state, PlaybackState.STOPPED)

    def test_11_close_with_pending_selection_releases_stream_and_preserves_choice(self):
        player = self._player(self.devices[0].identity)
        patches = self._routing_patches()
        with patches[0], patches[1], patches[2]:
            player.play()
            stream = player._stream
            player.set_output_device_preference(self.devices[1].identity)
            player.close()
        self.assertTrue(stream.closed)
        self.assertEqual(player.output_device_preference, self.devices[1].identity)

    def test_12_logical_choice_survives_session_save_reload_and_legacy_session(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "session.json"
            manager = SessionManager(custom_path=str(path))
            manager.load()
            manager.state.audio_output_device = self.devices[0].identity
            manager.save()
            self.assertEqual(SessionManager(custom_path=str(path)).load().audio_output_device, self.devices[0].identity)
            path.write_text(json.dumps({"version": 1}), encoding="utf-8")
            self.assertIsNone(SessionManager(custom_path=str(path)).load().audio_output_device)

    def test_13_welcome_uses_same_saved_identity_without_touching_music_stream(self):
        player = self._player(self.devices[0].identity)
        patches = self._routing_patches()
        with patches[0], patches[1], patches[2]:
            player.play()
            music_stream = player._stream
            welcome = VoiceService(lambda: self.devices[1].identity)
            with patch("toroidamp.audio.voice.enumerate_output_devices", return_value=(self.devices, None)), \
                 patch("toroidamp.audio.voice.sd.check_output_settings"), \
                 patch("toroidamp.audio.voice.sf.read", return_value=(np.zeros((16, 2), dtype=np.float32), 22050)), \
                 patch("toroidamp.audio.voice.sd.play") as welcome_play, \
                 patch("toroidamp.audio.voice.sd.wait"):
                welcome._play_welcome_recording()
            self.assertEqual(welcome_play.call_args.kwargs["device"], 9)
            self.assertIs(player._stream, music_stream)
            self.assertFalse(music_stream.stopped)
            player.stop_immediate()

    def test_14_preferences_discloses_requested_active_and_pending_status(self):
        dialog = PreferencesDialog(audio_output_device=self.devices[1].identity, output_devices=self.devices)
        dialog.update_output_route_status(self.devices[0].identity, True, None, None, True)
        self.assertEqual(dialog.output_device_note.text(), "Output device will change when playback stops.")
        self.assertIn("Requested: USB Headphones", dialog.output_device_status.text())
        self.assertIn("Active: Studio Speakers", dialog.output_device_status.text())
        dialog.update_output_route_status(None, False, "device disconnected", None, False)
        self.assertIn("Effective route will be resolved", dialog.output_device_status.text())
        dialog.update_output_route_status(None, False, "device disconnected", None, True)
        self.assertIn("System Default", dialog.output_device_status.text())
        dialog.deleteLater()

    def test_15_voice_selection_is_snapshotted_and_does_not_stop_existing_welcome(self):
        preference = {"name": "Studio Speakers", "host_api": "WASAPI"}
        welcome = VoiceService(lambda: preference)
        data = np.zeros((16, 2), dtype=np.float32)
        with patch("toroidamp.audio.voice.enumerate_output_devices", return_value=(self.devices, None)), \
             patch("toroidamp.audio.voice.sd.check_output_settings"), \
             patch("toroidamp.audio.voice.sf.read", return_value=(data, 22050)), \
             patch("toroidamp.audio.voice.sd.play") as play, \
             patch("toroidamp.audio.voice.sd.wait"), \
             patch("toroidamp.audio.voice.sd.stop") as stop:
            welcome._play_welcome_recording()
            preference = self.devices[1].identity
            self.assertEqual(play.call_args.kwargs["device"], 5)
            stop.assert_not_called()

    def test_16_native_close_failure_blocks_replacement_and_keeps_stream_owned(self):
        class CloseFails(FakeStream):
            def close(self): raise RuntimeError("PortAudio close failed")
        player = self._player(self.devices[0].identity)
        with patch("toroidamp.audio.player.enumerate_output_devices", return_value=(self.devices, None)), \
             patch("toroidamp.audio.player.sd.check_output_settings"), \
             patch("toroidamp.audio.player.sd.OutputStream", CloseFails):
            player.play()
            stream = player._stream
            with self.assertRaisesRegex(RuntimeError, "PortAudio close failed"):
                player.stop_immediate()
            self.assertIs(player._stream, stream)
            self.assertTrue(player._stream_release_failed)
            with self.assertRaisesRegex(RuntimeError, "could not be released"):
                player.play()
            player.close()  # Retries native release and leaves decoder ownership intact on failure.
            self.assertIs(player._stream, stream)

    def test_17_concurrent_play_cannot_open_until_native_close_finishes(self):
        entered_close = threading.Event()
        release_close = threading.Event()
        class CloseBlocks(FakeStream):
            def close(self):
                entered_close.set()
                release_close.wait(timeout=2)
                self.closed = True
        player = self._player(self.devices[0].identity)
        patches = self._routing_patches()
        with patches[0], patches[1], patch("toroidamp.audio.player.sd.OutputStream", CloseBlocks):
            player.play()
            stop_thread = threading.Thread(target=player.stop_immediate)
            stop_thread.start()
            self.assertTrue(entered_close.wait(timeout=1))
            with self.assertRaisesRegex(RuntimeError, "still being released"):
                player.play()
            release_close.set()
            stop_thread.join(timeout=1)
            self.assertFalse(stop_thread.is_alive())
            player.play()
            self.assertEqual(len(FakeStream.instances), 2)
            player.stop_immediate()


if __name__ == "__main__":
    unittest.main()
