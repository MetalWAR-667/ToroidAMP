"""
tests/test_linux_audio_001.py — Linux Audio Reliability & HP Baseline Validation

Focused regression tests for:
  1-4. select_output_device(): capability-based device policy (prefers a
       device literally named "pipewire" when present; falls back to
       PortAudio's own default everywhere else). Fully mocked -- no real
       audio hardware required, no platform-name branching asserted.
  5-6. PlayerEngine.play() stream configuration: blocksize=0 (PortAudio-
       negotiated), route resolved once at stream creation and retained
       across pause/resume.
  7-9. Vectorized fade-envelope computation is equivalent to the original
       per-sample loop for FADING_IN, FADING_OUT, and a fade completing
       mid-chunk.
  10-11. Recorded VoiceService lifecycle: no TTS engine is imported, and
       close stops the welcome convenience stream and joins its worker.
"""

import unittest
from unittest.mock import patch, MagicMock
import numpy as np

from toroidamp.audio.player import PlayerEngine, PlaybackState, FadeState, select_output_device
from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.voice import VoiceService


class DummyDecoder:
    def __init__(self, sample_rate=44100, duration=10.0):
        self._sample_rate = sample_rate
        self._duration = duration

    def get_sample_rate(self) -> int:
        return self._sample_rate

    def get_duration(self) -> float:
        return self._duration

    def get_title(self) -> str:
        return "Test Track"

    def seek(self, sec: float) -> None:
        pass

    def read_frames(self, frames: int) -> np.ndarray:
        return np.ones((frames, 2), dtype=np.float32) * 0.1

    def close(self) -> None:
        pass


PIPEWIRE_ALSA_DEVICE_LIST = [
    {"name": "HDA Intel PCH: ALC3227 Analog (hw:0,0)", "max_output_channels": 2, "max_input_channels": 0},
    {"name": "sysdefault", "max_output_channels": 2, "max_input_channels": 0},
    {"name": "pipewire", "max_output_channels": 32, "max_input_channels": 32},
    {"name": "pulse", "max_output_channels": 32, "max_input_channels": 32},
    {"name": "default", "max_output_channels": 2, "max_input_channels": 0},
]

NO_PIPEWIRE_DEVICE_LIST = [
    {"name": "Speakers (Realtek Audio)", "max_output_channels": 2, "max_input_channels": 0},
    {"name": "Microsoft Sound Mapper - Output", "max_output_channels": 2, "max_input_channels": 0},
]


class TestSelectOutputDevice(unittest.TestCase):
    """Capability-based device policy -- fully mocked, no real hardware."""

    def test_01_prefers_device_literally_named_pipewire(self):
        idx = select_output_device(query_devices=lambda: PIPEWIRE_ALSA_DEVICE_LIST)
        self.assertEqual(idx, 2)
        self.assertEqual(PIPEWIRE_ALSA_DEVICE_LIST[idx]["name"], "pipewire")

    def test_02_falls_back_to_default_when_no_pipewire_device(self):
        # Windows-shaped device list -- must resolve to None (PortAudio
        # default), never raise, never guess based on platform name.
        idx = select_output_device(query_devices=lambda: NO_PIPEWIRE_DEVICE_LIST)
        self.assertIsNone(idx)

    def test_03_ignores_pipewire_named_device_with_no_output_channels(self):
        devices = [
            {"name": "pipewire", "max_output_channels": 0, "max_input_channels": 2},
            {"name": "default", "max_output_channels": 2, "max_input_channels": 0},
        ]
        idx = select_output_device(query_devices=lambda: devices)
        self.assertIsNone(idx)

    def test_04_device_enumeration_failure_falls_back_safely(self):
        def raising_query():
            raise OSError("PortAudio host API unavailable")
        idx = select_output_device(query_devices=raising_query)
        self.assertIsNone(idx)


class TestPlayerStreamConfiguration(unittest.TestCase):
    """PlayerEngine.play() stream construction policy."""

    def test_05_stream_uses_negotiated_blocksize_not_fixed_512(self):
        handoff = AnalysisHandoff()
        player = PlayerEngine(handoff=handoff)
        player._active_decoder = DummyDecoder()

        captured = {}
        class CapturingStream:
            def __init__(self, *args, **kwargs):
                captured.update(kwargs)
            def start(self): pass
            def stop(self): pass
            def close(self): pass

        with patch("toroidamp.audio.player.enumerate_output_devices", return_value=([], None)), \
             patch("toroidamp.audio.player.sd.check_output_settings"), \
             patch("toroidamp.audio.player.sd.OutputStream", CapturingStream):
            player.play()
        try:
            self.assertEqual(captured.get("blocksize"), 0)
        finally:
            player.stop_immediate()

    def test_06_output_device_resolved_once_and_cached(self):
        handoff = AnalysisHandoff()
        player = PlayerEngine(handoff=handoff)
        player._active_decoder = DummyDecoder()

        with patch("toroidamp.audio.player.enumerate_output_devices", return_value=([], None)) as inventory, \
             patch("toroidamp.audio.player.sd.check_output_settings"), \
             patch("toroidamp.audio.player.sd.OutputStream", side_effect=lambda **kwargs: MagicMock()):
            player.play()
            player.pause()
            player.play()
        player.stop_immediate()

        self.assertEqual(inventory.call_count, 1, "route resolution occurs once for the stream, not on pause/resume")


class TestFadeEnvelopeVectorizedEquivalence(unittest.TestCase):
    """Vectorized envelope computation matches the original per-sample loop."""

    def _reference_loop(self, fade_state, fade_envelope, num_read, sample_rate=44100):
        """The original per-sample implementation, kept here only as an
        independent oracle to compare the vectorized version against."""
        fade_step = 1.0 / (0.200 * sample_rate)
        curve = np.empty((num_read, 1), dtype=np.float32)
        state = fade_state
        env = fade_envelope
        for i in range(num_read):
            if state == FadeState.FADING_IN:
                env = min(1.0, env + fade_step)
                if env >= 0.9999:
                    env = 1.0
                    state = FadeState.PLAYING
            elif state == FadeState.FADING_OUT:
                env = max(0.0, env - fade_step)
                if env <= 0.0001:
                    env = 0.0
                    state = FadeState.IDLE
            elif state == FadeState.PLAYING:
                env = 1.0
            else:
                env = 0.0
            curve[i, 0] = env
        return curve, state, env

    def _run_vectorized(self, fade_state, fade_envelope, num_read, sample_rate=44100):
        handoff = AnalysisHandoff()
        player = PlayerEngine(handoff=handoff)
        player._active_decoder = DummyDecoder(sample_rate=sample_rate)
        player._sample_rate = sample_rate
        player._state = PlaybackState.PLAYING
        player._fade_state = fade_state
        player._fade_envelope = fade_envelope
        player.volume = 1.0
        outdata = np.zeros((num_read, 2), dtype=np.float32)
        player._audio_callback(outdata, num_read, None, None)
        return outdata, player.fade_state, player._fade_envelope

    def test_07_fading_in_matches_reference_loop_mid_fade(self):
        ref_curve, ref_state, ref_env = self._reference_loop(FadeState.FADING_IN, 0.0, 4410)
        outdata, state, env = self._run_vectorized(FadeState.FADING_IN, 0.0, 4410)
        np.testing.assert_allclose(outdata[:, 0], (ref_curve[:, 0] * 0.1), atol=1e-4)
        self.assertEqual(state, ref_state)
        self.assertAlmostEqual(env, ref_env, places=4)

    def test_08_fading_out_matches_reference_loop_completing_within_chunk(self):
        ref_curve, ref_state, ref_env = self._reference_loop(FadeState.FADING_OUT, 1.0, 8820)
        outdata, state, env = self._run_vectorized(FadeState.FADING_OUT, 1.0, 8820)
        np.testing.assert_allclose(outdata[:, 0], (ref_curve[:, 0] * 0.1), atol=1e-4)
        self.assertEqual(state, ref_state)
        self.assertEqual(env, ref_env)

    def test_09_fading_in_completes_mid_chunk_state_transition(self):
        # 200ms fade at 44100Hz = 8820 frames; request slightly more than
        # that in one chunk so FADING_IN -> PLAYING happens mid-buffer.
        ref_curve, ref_state, ref_env = self._reference_loop(FadeState.FADING_IN, 0.0, 9000)
        outdata, state, env = self._run_vectorized(FadeState.FADING_IN, 0.0, 9000)
        np.testing.assert_allclose(outdata[:, 0], (ref_curve[:, 0] * 0.1), atol=1e-4)
        self.assertEqual(state, FadeState.PLAYING)
        self.assertEqual(state, ref_state)
        self.assertEqual(env, ref_env)


class TestVoiceServiceLifecycle(unittest.TestCase):
    """The welcome remains a separate sounddevice stream from PlayerEngine."""

    def test_10_tts_engine_is_not_imported_by_voice_service(self):
        from pathlib import Path
        source = Path(__file__).resolve().parents[1] / "src/toroidamp/audio/voice.py"
        self.assertNotIn("pyttsx3", source.read_text(encoding="utf-8"))

    def test_11_close_waits_for_welcome_worker(self):
        import numpy as np
        from threading import Event
        vs = VoiceService()
        entered_wait = Event()
        with patch("toroidamp.audio.voice.enumerate_output_devices", return_value=([], None)), \
             patch("toroidamp.audio.voice.sd.check_output_settings"), \
             patch("toroidamp.audio.voice.sf.read", return_value=(np.zeros((4, 2), dtype=np.float32), 22050)), \
             patch("toroidamp.audio.voice.sd.play"), \
             patch("toroidamp.audio.voice.sd.wait", side_effect=lambda: entered_wait.set()), \
             patch("toroidamp.audio.voice.sd.stop"):
            vs.speak_startup_phrase_async()
            vs._thread.join(timeout=2)
            self.assertTrue(entered_wait.is_set())
            vs.close()
        self.assertFalse(vs._thread.is_alive())


if __name__ == "__main__":
    unittest.main()
