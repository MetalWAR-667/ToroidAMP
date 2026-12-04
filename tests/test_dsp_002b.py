"""Focused PlayerEngine integration tests for DSP-002B."""

import threading

import numpy as np
import pytest
from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.equalizer import EqualizerProcessor
from toroidamp.audio.player import FadeState, PlaybackState, PlayerEngine


class DummyDecoder:
    def __init__(self, value=0.1, sample_rate=48000):
        self.value = value
        self.sample_rate = sample_rate
        self.seek_calls = []

    def read_frames(self, frames):
        return np.full((frames, 2), self.value, dtype=np.float32)

    def load(self, _filepath):
        pass

    def seek(self, seconds):
        self.seek_calls.append(seconds)

    def get_sample_rate(self):
        return self.sample_rate

    def get_duration(self):
        return 20.0

    def get_title(self):
        return "DSP-002B fixture"

    def close(self):
        self.closed = True


class ProbeEqualizer:
    sample_rate = 48000

    def __init__(self, multiplier=2.0, fail=False):
        self.multiplier = multiplier
        self.fail = fail
        self.inputs = []
        self.reset_calls = 0
        self._settings = None

    @property
    def settings(self):
        return self._settings

    def set_settings(self, **kwargs):
        self._settings = kwargs
        return kwargs

    def reset_state(self):
        self.reset_calls += 1

    def process(self, pcm):
        self.inputs.append(pcm.copy())
        if self.fail:
            raise RuntimeError("synthetic EQ failure")
        return pcm * self.multiplier


def _playing_engine(decoder=None):
    handoff = AnalysisHandoff(buffer_frames=2048)
    captured = []
    handoff.push_audio = lambda pcm: captured.append(pcm.copy())
    engine = PlayerEngine(handoff)
    engine._active_decoder = decoder or DummyDecoder()
    engine._state = PlaybackState.PLAYING
    engine._fade_state = FadeState.PLAYING
    engine._fade_envelope = 1.0
    engine._sample_rate = 48000
    engine._volume = 0.5
    return engine, captured


def test_eq_is_after_track_gain_and_crossfade_and_before_analysis_volume_and_limiter():
    engine, analysis = _playing_engine(DummyDecoder(value=0.1))
    engine._active_decoder.value = 0.1
    engine._current_track_gain = 2.0
    engine._outgoing_decoder = DummyDecoder(value=0.2)
    engine._outgoing_track_gain = 3.0
    engine._crossfade_total_frames = 8
    engine._crossfade_remaining_frames = 8
    probe = ProbeEqualizer(multiplier=2.0)
    engine._equalizer = probe

    out = np.zeros((8, 2), dtype=np.float32)
    engine._audio_callback(out, 8, None, None)

    progress = np.linspace(0.0, 1.0, 8, dtype=np.float32)[:, None]
    expected_mix = (0.2 * np.sin(progress * (np.pi / 2.0))) + (
        0.6 * np.cos(progress * (np.pi / 2.0))
    )
    np.testing.assert_allclose(probe.inputs[0], np.repeat(expected_mix, 2, axis=1), atol=1e-6)
    np.testing.assert_allclose(analysis[0], np.repeat(expected_mix * 2.0, 2, axis=1), atol=1e-6)
    np.testing.assert_allclose(out, np.repeat(expected_mix, 2, axis=1), atol=1e-6)


def test_engine_settings_default_bypass_flat_and_live_publish():
    engine = PlayerEngine(AnalysisHandoff())
    assert engine.equalizer_settings.bypass is True
    assert engine.equalizer_settings.band_gains_db == (0.0,) * 10
    assert engine.equalizer_settings.preamp_db == 0.0

    gains = (3.0,) + (0.0,) * 9
    updated = engine.set_equalizer_settings(band_gains_db=gains, preamp_db=-2.0, bypass=False)
    assert updated.band_gains_db == gains
    assert updated.preamp_db == -2.0
    assert updated.bypass is False

    flat = engine.reset_equalizer()
    assert flat.band_gains_db == (0.0,) * 10
    assert flat.preamp_db == 0.0
    assert flat.bypass is True


def test_live_setting_update_does_not_change_transport_or_stream_and_smooths_on_callback():
    engine, _ = _playing_engine()
    engine._equalizer = EqualizerProcessor(48000)
    stream = object()
    engine._stream = stream
    engine_lock = engine._lock
    class ForbiddenLock:
        def __enter__(self):
            raise AssertionError("EQ publication must not acquire PlayerEngine's playback lock")

        def __exit__(self, *_):
            pass

    engine._lock = ForbiddenLock()
    try:
        engine.set_equalizer_settings(band_gains_db=(0.0, 0.0, 6.0) + (0.0,) * 7, bypass=False)
    finally:
        engine._lock = engine_lock

    assert engine.state is PlaybackState.PLAYING
    assert engine._stream is stream
    out = np.zeros((512, 2), dtype=np.float32)
    engine._audio_callback(out, 512, None, None)
    assert engine._equalizer.transition_active


def test_sample_rate_change_recreates_processor_without_losing_settings(monkeypatch, tmp_path):
    engine = PlayerEngine(AnalysisHandoff())
    original_equalizer = engine._equalizer
    gains = (0.0, 0.0, 4.0) + (0.0,) * 7
    engine.set_equalizer_settings(band_gains_db=gains, preamp_db=-1.0, bypass=False)
    monkeypatch.setattr("toroidamp.audio.player.os.path.exists", lambda _: True)
    monkeypatch.setattr(engine, "_create_decoder_for_file", lambda _: DummyDecoder(sample_rate=96000))

    engine.load(str(tmp_path / "sample.wav"))

    assert engine._equalizer is not original_equalizer
    assert engine.equalizer_sample_rate == 96000
    assert engine.equalizer_settings.band_gains_db == gains
    assert engine.equalizer_settings.preamp_db == -1.0
    assert engine.equalizer_settings.bypass is False


@pytest.mark.parametrize("extension", (".wav", ".mod"))
def test_conventional_and_tracker_decoder_routes_share_post_decode_eq(monkeypatch, tmp_path, extension):
    engine = PlayerEngine(AnalysisHandoff())
    decoder = DummyDecoder(value=0.1, sample_rate=48000)
    monkeypatch.setattr("toroidamp.audio.player.os.path.exists", lambda _: True)
    monkeypatch.setattr("toroidamp.audio.player.ConventionalDecoder", lambda: decoder)
    monkeypatch.setattr("toroidamp.audio.player.TrackerDecoder", lambda _path: decoder)
    filepath = str(tmp_path / f"fixture{extension}")

    engine.load(filepath)
    engine._state = PlaybackState.PLAYING
    engine._fade_state = FadeState.PLAYING
    engine._fade_envelope = 1.0
    probe = ProbeEqualizer(multiplier=2.0)
    engine._equalizer = probe
    engine._audio_callback(np.zeros((32, 2), dtype=np.float32), 32, None, None)

    assert len(probe.inputs) == 1
    np.testing.assert_allclose(probe.inputs[0], 0.1)


def test_different_rate_crossfade_uses_existing_normal_load_fallback_outside_lock(monkeypatch):
    engine = PlayerEngine(AnalysisHandoff())
    engine._active_decoder = DummyDecoder(sample_rate=44100)
    engine._sample_rate = 44100
    engine._state = PlaybackState.PLAYING
    engine._crossfade_duration = 1.0
    candidate = DummyDecoder(sample_rate=96000)
    monkeypatch.setattr("toroidamp.audio.player.os.path.exists", lambda _: True)
    monkeypatch.setattr(engine, "_create_decoder_for_file", lambda _: candidate)

    class ObservedRLock:
        def __init__(self):
            self.inner = threading.RLock()

        def __enter__(self):
            self.inner.acquire()

        def __exit__(self, *_):
            self.inner.release()

        def held_by_current_thread(self):
            return self.inner._is_owned()

    observed_lock = ObservedRLock()
    engine._lock = observed_lock
    load_calls = []
    play_calls = []

    def normal_load(path):
        assert not observed_lock.held_by_current_thread()
        load_calls.append(path)

    monkeypatch.setattr(engine, "load", normal_load)
    monkeypatch.setattr(engine, "play", lambda: play_calls.append(True))

    assert engine.load_and_crossfade("next.wav") is True
    assert load_calls == ["next.wav"]
    assert play_calls == [True]
    assert candidate.closed is True


def test_seek_resets_filter_state_at_callback_boundary_and_pause_does_not_process():
    engine, _ = _playing_engine()
    probe = ProbeEqualizer()
    engine._equalizer = probe

    assert engine.seek(4.0)
    assert engine._active_decoder.seek_calls == []
    engine._audio_callback(np.zeros((16, 2), dtype=np.float32), 16, None, None)
    assert engine._active_decoder.seek_calls == [4.0]
    assert probe.reset_calls == 1
    assert len(probe.inputs) == 1

    engine._state = PlaybackState.PAUSED
    engine._audio_callback(np.ones((16, 2), dtype=np.float32), 16, None, None)
    assert len(probe.inputs) == 1
    engine._state = PlaybackState.STOPPED
    engine._audio_callback(np.ones((16, 2), dtype=np.float32), 16, None, None)
    assert len(probe.inputs) == 1


def test_same_rate_crossfade_keeps_the_equalizer_instance_and_its_continuity(monkeypatch):
    engine, _ = _playing_engine(DummyDecoder(value=0.1))
    engine._crossfade_duration = 0.1
    original_equalizer = engine._equalizer
    candidate = DummyDecoder(value=0.2, sample_rate=48000)
    monkeypatch.setattr("toroidamp.audio.player.os.path.exists", lambda _: True)
    monkeypatch.setattr(engine, "_create_decoder_for_file", lambda _: candidate)

    assert engine.load_and_crossfade("next.wav") is True
    assert engine._active_decoder is candidate
    assert engine._equalizer is original_equalizer
    assert engine._outgoing_decoder is not None


def test_stop_resets_filter_state_after_releasing_stream_and_keeps_settings():
    engine = PlayerEngine(AnalysisHandoff())
    equalizer = EqualizerProcessor(48000)
    gains = (0.0, 0.0, 4.0) + (0.0,) * 7
    equalizer.set_settings(band_gains_db=gains, preamp_db=-1.0, bypass=False)
    equalizer.process(np.full((32, 2), 0.1, dtype=np.float32))
    engine._equalizer = equalizer
    engine._active_decoder = DummyDecoder()

    class Stream:
        def __init__(self):
            self.stopped = False
            self.closed = False

        def stop(self):
            self.stopped = True

        def close(self):
            self.closed = True

    stream = Stream()
    engine._stream = stream
    engine.stop_immediate()

    assert stream.stopped and stream.closed
    assert equalizer.settings.band_gains_db == gains
    assert equalizer.settings.preamp_db == -1.0
    assert equalizer.settings.bypass is False
    assert equalizer._banks[0].z1 == [[0.0, 0.0] for _ in range(10)]
    assert equalizer._banks[1].z1 == [[0.0, 0.0] for _ in range(10)]
    assert engine.state is PlaybackState.STOPPED


def test_failed_native_close_keeps_eq_state_owned_and_blocks_reset():
    engine = PlayerEngine(AnalysisHandoff())
    probe = ProbeEqualizer()
    engine._equalizer = probe

    class FailedCloseStream:
        def stop(self):
            pass

        def close(self):
            raise RuntimeError("synthetic native close failure")

    stream = FailedCloseStream()
    engine._stream = stream

    with pytest.raises(RuntimeError, match="could not be released"):
        engine.stop_immediate()

    assert engine._stream is stream
    assert probe.reset_calls == 0


def test_eq_failure_fails_open_latches_until_safe_reset_and_reports_once():
    engine, _ = _playing_engine()
    probe = ProbeEqualizer(fail=True)
    engine._equalizer = probe
    out = np.zeros((32, 2), dtype=np.float32)

    engine._audio_callback(out, 32, None, None)
    assert np.allclose(out, 0.05)  # raw 0.1 signal * existing master volume 0.5
    assert engine.consume_equalizer_error() == "RuntimeError"
    assert engine.consume_equalizer_error() is None

    engine._audio_callback(np.zeros((32, 2), dtype=np.float32), 32, None, None)
    assert len(probe.inputs) == 1


def test_processor_reset_clears_state_but_preserves_transition_and_configuration():
    processor = EqualizerProcessor(48000)
    gains = (0.0, 0.0, 6.0) + (0.0,) * 7
    processor.set_settings(band_gains_db=gains, bypass=False)
    signal = np.full((64, 2), 0.1, dtype=np.float32)
    processor.process(signal)
    assert processor.transition_active

    processor.reset_state()
    assert processor.transition_active
    assert processor.settings.band_gains_db == gains
    assert processor.settings.bypass is False
    assert processor._banks[0].z1 == [[0.0, 0.0] for _ in range(10)]
    assert processor._banks[1].z1 == [[0.0, 0.0] for _ in range(10)]
