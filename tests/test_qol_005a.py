"""Focused tests for the QoL-005A read-only output inventory and preference."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.output_devices import (
    OutputDevice,
    enumerate_output_devices,
    output_device_labels,
    resolve_output_device,
)
from toroidamp.audio.player import PlayerEngine, PlaybackState
from toroidamp.audio.playlist import PlaylistManager
from toroidamp.session import SessionManager
from toroidamp.ui.preferences_dialog import PreferencesDialog
from toroidamp.ui.theme import ThemeManager
from toroidamp.ui.window_manager import WindowManager


class TestQol005A(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.themes = ThemeManager.get_instance()
        self.themes.set_theme("default")

    def tearDown(self):
        self.themes.set_theme("default")

    @staticmethod
    def _inventory():
        return [
            OutputDevice(4, "Studio Speakers", "Windows WASAPI"),
            OutputDevice(8, "Studio Speakers", "Windows DirectSound"),
        ]

    def test_inventory_filters_input_only_devices_and_keeps_runtime_indices(self):
        records = [
            {"name": "Mic", "hostapi": 0, "max_output_channels": 0},
            {"name": "Studio Speakers", "hostapi": 1, "max_output_channels": 2},
            {"name": "Headphones", "hostapi": 0, "max_output_channels": 2},
        ]
        host_apis = [{"name": "MME"}, {"name": "Windows WASAPI"}]
        devices, error = enumerate_output_devices(lambda: records, lambda: host_apis)
        self.assertIsNone(error)
        self.assertEqual(
            devices,
            [
                OutputDevice(1, "Studio Speakers", "Windows WASAPI"),
                OutputDevice(2, "Headphones", "MME"),
            ],
        )

    def test_name_and_host_api_labels_distinguish_same_name_on_different_apis(self):
        labels = output_device_labels(self._inventory())
        self.assertEqual(
            labels,
            ["Studio Speakers — Windows WASAPI", "Studio Speakers — Windows DirectSound"],
        )
        duplicate_labels = output_device_labels(
            [
                OutputDevice(2, "Twin Endpoint", "WASAPI"),
                OutputDevice(9, "Twin Endpoint", "WASAPI"),
            ]
        )
        self.assertEqual(duplicate_labels, [
            "Twin Endpoint — WASAPI (duplicate 1)",
            "Twin Endpoint — WASAPI (duplicate 2)",
        ])

    def test_inventory_failure_degrades_to_system_default_and_preserves_saved_choice(self):
        devices, error = enumerate_output_devices(
            lambda: (_ for _ in ()).throw(RuntimeError("PortAudio unavailable")),
            lambda: [],
        )
        self.assertEqual(devices, [])
        self.assertIn("PortAudio unavailable", error)

        saved = {"name": "Saved endpoint", "host_api": "WASAPI"}
        dialog = PreferencesDialog(
            audio_output_device=saved,
            output_devices=devices,
            inventory_error=error,
        )
        self.assertEqual(dialog.output_device_combo.currentIndex(), 0)
        self.assertIn("could not be enumerated", dialog.output_device_warning.text())
        self.assertEqual(dialog.audio_output_device_preference, saved)
        dialog.deleteLater()
        self.app.processEvents()

    def test_identity_resolves_after_portaudio_indices_change(self):
        saved = {"name": "Studio Speakers", "host_api": "Windows WASAPI"}
        current = [
            OutputDevice(1, "Other Device", "MME"),
            OutputDevice(19, "Studio Speakers", "Windows WASAPI"),
        ]
        resolved, issue = resolve_output_device(saved, current)
        self.assertIsNone(issue)
        self.assertEqual(resolved.index, 19)
        self.assertEqual(resolved.identity, saved)

    def test_missing_and_ambiguous_preferences_show_default_without_erasing_saved_identity(self):
        missing = {"name": "Disconnected Speakers", "host_api": "Windows WASAPI"}
        devices = self._inventory()
        resolved, issue = resolve_output_device(missing, devices)
        self.assertIsNone(resolved)
        self.assertEqual(issue, "missing")

        dialog = PreferencesDialog(audio_output_device=missing, output_devices=devices)
        self.assertEqual(dialog.output_device_combo.currentIndex(), 0)
        self.assertIn("not found", dialog.output_device_warning.text())
        self.assertEqual(dialog.audio_output_device_preference, missing)

        duplicate = [
            OutputDevice(2, "Twin Endpoint", "WASAPI"),
            OutputDevice(9, "Twin Endpoint", "WASAPI"),
        ]
        ambiguous = {"name": "Twin Endpoint", "host_api": "WASAPI"}
        resolved, issue = resolve_output_device(ambiguous, duplicate)
        self.assertIsNone(resolved)
        self.assertEqual(issue, "ambiguous")
        dialog.refresh_output_devices(ambiguous, duplicate)
        self.assertEqual(dialog.output_device_combo.currentIndex(), 0)
        self.assertIn("ambiguous", dialog.output_device_warning.text())
        self.assertEqual(dialog.audio_output_device_preference, ambiguous)
        self.assertFalse(dialog.output_device_combo.model().item(1).isEnabled())
        self.assertFalse(dialog.output_device_combo.model().item(2).isEnabled())
        dialog.deleteLater()
        self.app.processEvents()

    def test_session_persists_only_logical_identity_and_accepts_legacy_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.json"
            path.write_text(json.dumps({"version": 1, "volume": 0.6}), encoding="utf-8")
            manager = SessionManager(custom_path=str(path))
            self.assertIsNone(manager.load().audio_output_device)

            manager.state.audio_output_device = {
                "name": "Studio Speakers",
                "host_api": "Windows WASAPI",
            }
            manager.save()
            serialized = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(serialized["audio_output_device"], manager.state.audio_output_device)
            self.assertNotIn("index", serialized["audio_output_device"])
            self.assertEqual(
                SessionManager(custom_path=str(path)).load().audio_output_device,
                manager.state.audio_output_device,
            )

    def test_preferences_themes_pending_notice_and_explicit_system_default(self):
        devices = self._inventory()
        dialog = PreferencesDialog(output_devices=devices)
        self.assertEqual(dialog.output_device_combo.itemText(0), "System Default")
        self.assertIn("applied when an audio stream opens", dialog.output_device_note.text())
        self.assertIn("QComboBox", dialog.styleSheet())
        self.assertIn("#00f0ff", dialog.styleSheet())
        self.themes.set_theme("cyber_yellow")
        self.assertIn("#ffd700", dialog.styleSheet())

        dialog.refresh_output_devices(
            {"name": "Disconnected Speakers", "host_api": "Windows WASAPI"}, devices
        )
        dialog.output_device_combo.activated.emit(0)
        self.assertIsNone(dialog.audio_output_device_preference)
        dialog.deleteLater()
        self.app.processEvents()

    def test_saving_selection_does_not_open_or_change_any_audio_stream(self):
        device = OutputDevice(14, "Studio Speakers", "Windows WASAPI")
        with tempfile.TemporaryDirectory() as tmp, patch(
            "toroidamp.ui.window_manager.enumerate_output_devices",
            return_value=([device], None),
        ), patch(
            "toroidamp.audio.player.sd.OutputStream",
            side_effect=AssertionError("QoL-005A must not create output streams"),
        ), patch(
            "toroidamp.audio.voice.sd.play",
            side_effect=AssertionError("QoL-005A must not start convenience playback"),
        ):
            manager = SessionManager(custom_path=str(Path(tmp) / "session.json"))
            player = PlayerEngine(AnalysisHandoff(buffer_frames=64))
            playlist = PlaylistManager()
            wm = WindowManager(player, player.handoff, playlist, manager)
            try:
                before_state = player.state
                before_position = player.position
                wm.tray_icon.action_preferences.trigger()
                dialog = wm._preferences_dialog
                dialog.output_device_combo.setCurrentIndex(1)
                dialog.output_device_combo.activated.emit(1)
                dialog.accept()

                saved = SessionManager(custom_path=str(Path(tmp) / "session.json")).load()
                self.assertEqual(saved.audio_output_device, device.identity)
                self.assertEqual(player.output_device_preference, device.identity)
                self.assertEqual(player.state, before_state)
                self.assertEqual(before_state, PlaybackState.STOPPED)
                self.assertEqual(player.position, before_position)
                self.assertIsNone(player._stream)
            finally:
                wm.shutdown()
                wm.deleteLater()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
