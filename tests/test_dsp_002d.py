"""Focused live EQ-to-PCM validation for the DSP-002D Windows gate."""

import os
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication

from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.equalizer import BAND_FREQUENCIES_HZ, EqualizerProcessor, EqualizerSettings
from toroidamp.audio.equalizer_presets import EQUALIZER_PRESETS
from toroidamp.audio.player import FadeState, PlaybackState, PlayerEngine
from toroidamp.audio.playlist import PlaylistManager
from toroidamp.session import SessionManager
from toroidamp.ui import window_manager as window_manager_module
from toroidamp.ui.window_manager import WindowManager


class RepeatingDecoder:
    def __init__(self, value: float):
        self.value = np.float32(value)

    def read_frames(self, frames: int) -> np.ndarray:
        return np.full((frames, 2), self.value, dtype=np.float32)

    def close(self) -> None:
        pass

    def seek(self, _seconds: float) -> None:
        pass

    def get_duration(self) -> float:
        return 3600.0


class SineDecoder:
    def __init__(self, frequency_hz: float = 1000.0, sample_rate: int = 48000, amplitude: float = 0.02):
        self.frequency_hz = frequency_hz
        self.sample_rate = sample_rate
        self.amplitude = amplitude
        self.position = 0

    def read_frames(self, frames: int) -> np.ndarray:
        indexes = np.arange(self.position, self.position + frames, dtype=np.float64)
        self.position += frames
        signal = self.amplitude * np.sin(2.0 * np.pi * self.frequency_hz * indexes / self.sample_rate)
        stereo = np.column_stack((signal, signal)).astype(np.float32)
        return stereo

    def close(self) -> None:
        pass

    def seek(self, _seconds: float) -> None:
        self.position = 0

    def get_duration(self) -> float:
        return 3600.0


def _playing_engine(value: float = 0.1) -> PlayerEngine:
    engine = PlayerEngine(AnalysisHandoff(buffer_frames=2048))
    engine._sample_rate = 48000
    engine._equalizer = EqualizerProcessor(48000)
    engine._active_decoder = RepeatingDecoder(value)
    engine._state = PlaybackState.PLAYING
    engine._fade_state = FadeState.PLAYING
    engine._fade_envelope = 1.0
    engine._fade_enabled = False
    engine._volume = 1.0
    return engine


def _callback(engine: PlayerEngine, frames: int) -> np.ndarray:
    output = np.empty((frames, 2), dtype=np.float32)
    engine._audio_callback(output, frames, None, None)
    assert engine.state is PlaybackState.PLAYING
    return output


def _settled_callback_rms(engine: PlayerEngine, frames: int = 512, blocks: int = 6) -> float:
    chunks = [_callback(engine, frames) for _ in range(blocks)]
    return float(np.sqrt(np.mean(np.square(np.concatenate(chunks[-2:]).astype(np.float64)))))


def _drag_slider_to(slider, value: int) -> None:
    """Use Qt mouse events to move a real slider handle to a requested value."""
    from PySide6.QtWidgets import QStyle, QStyleOptionSlider

    slider.show()
    slider.window().show()
    slider.window().activateWindow()
    QApplication.processEvents()

    option = QStyleOptionSlider()
    slider.initStyleOption(option)
    style = slider.style()
    groove = style.subControlRect(
        QStyle.ComplexControl.CC_Slider,
        option,
        QStyle.SubControl.SC_SliderGroove,
        slider,
    )
    handle = style.subControlRect(
        QStyle.ComplexControl.CC_Slider,
        option,
        QStyle.SubControl.SC_SliderHandle,
        slider,
    )
    start = handle.center()
    span = (groove.height() - handle.height()) if slider.orientation() == Qt.Vertical else (groove.width() - handle.width())
    position = QStyle.sliderPositionFromValue(
        slider.minimum(), slider.maximum(), value, max(0, span), option.upsideDown
    )
    if slider.orientation() == Qt.Vertical:
        target = QPoint(start.x(), groove.top() + handle.height() // 2 + position)
    else:
        target = QPoint(groove.left() + handle.width() // 2 + position, start.y())

    QTest.mousePress(slider, Qt.MouseButton.LeftButton, pos=start)
    for step in range(1, 11):
        intermediate = QPoint(
            start.x() + round((target.x() - start.x()) * step / 10),
            start.y() + round((target.y() - start.y()) * step / 10),
        )
        QTest.mouseMove(slider, intermediate, delay=2)
    QTest.mouseRelease(slider, Qt.MouseButton.LeftButton, pos=target)
    QApplication.processEvents()


def _create_live_eq_rig(monkeypatch, tmp_path, sample_rate: int, frequency_hz: float):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(window_manager_module, "enumerate_output_devices", lambda: ([], None))
    engine = PlayerEngine(AnalysisHandoff(buffer_frames=2048))
    engine._sample_rate = sample_rate
    engine._equalizer = EqualizerProcessor(sample_rate)
    decoder = SineDecoder(frequency_hz, sample_rate, amplitude=0.02)
    engine._active_decoder = decoder
    engine._state = PlaybackState.PLAYING
    engine._fade_state = FadeState.PLAYING
    engine._fade_envelope = 1.0
    engine._fade_enabled = False
    engine._volume = 1.0

    class ActiveStreamProbe:
        def __init__(self):
            self.stop_calls = 0
            self.close_calls = 0

        def stop(self):
            self.stop_calls += 1

        def close(self):
            self.close_calls += 1

    stream = ActiveStreamProbe()
    engine._stream = stream
    manager = WindowManager(
        engine,
        engine.handoff,
        PlaylistManager(),
        SessionManager(str(tmp_path / "session.json")),
    )
    # WindowManager restores the persisted master volume (0.8 by default).
    # Set the public engine API after restoration so PCM assertions share a
    # deliberate unity-gain reference without bypassing the session contract.
    engine.volume = 1.0
    manager._toggle_equalizer(True)
    assert manager._equalizer_dialog is not None
    return app, manager, engine, decoder, stream, manager._equalizer_dialog


def _finish_live_eq_rig(app, manager) -> None:
    manager.shutdown()
    manager.deleteLater()
    app.processEvents()


def _settle_eq_smoothing(engine: PlayerEngine) -> None:
    # Seven 512-frame callbacks exceed the 30 ms transition at 96 kHz.
    for _ in range(7):
        output = _callback(engine, 512)
        assert np.isfinite(output).all()
    assert engine._equalizer.transition_active is False


def _measure_sine_gain(engine: PlayerEngine, decoder: SineDecoder, frames: int = 8192) -> float:
    start = decoder.position
    output = _callback(engine, frames)[:, 0].astype(np.float64)
    indexes = np.arange(start, start + frames, dtype=np.float64)
    phase = (2.0 * np.pi * decoder.frequency_hz * indexes) / decoder.sample_rate
    basis = np.column_stack((np.sin(phase), np.cos(phase)))
    coefficients, *_ = np.linalg.lstsq(basis, output, rcond=None)
    return float(np.linalg.norm(coefficients) / decoder.amplitude)


@pytest.mark.parametrize(
    ("band_index", "frequency_hz"),
    tuple(enumerate(BAND_FREQUENCIES_HZ)),
    ids=tuple(f"band-{int(frequency)}Hz" for frequency in BAND_FREQUENCIES_HZ),
)
@pytest.mark.parametrize("gain_tenths_db", (60, -60), ids=("positive", "negative"))
def test_each_qt_band_drag_applies_positive_and_negative_gain_to_callback_pcm(
    monkeypatch, tmp_path, band_index, frequency_hz, gain_tenths_db
):
    sample_rate = 96000  # all band centers, including 16 kHz, are safely below Nyquist
    app, manager, engine, decoder, stream, dialog = _create_live_eq_rig(
        monkeypatch, tmp_path, sample_rate, frequency_hz
    )
    try:
        assert dialog.bypass_checkbox.isChecked() is True
        baseline_gain = _measure_sine_gain(engine, decoder)
        slider = dialog.band_sliders[band_index]
        movement_spy = QSignalSpy(slider.sliderMoved)
        settings_spy = QSignalSpy(dialog.settings_changed)

        _drag_slider_to(slider, gain_tenths_db)

        assert movement_spy.count() > 0
        assert settings_spy.count() > 0
        expected_db = slider.value() / 10.0
        assert expected_db == pytest.approx(gain_tenths_db / 10.0, abs=0.2)
        assert engine.equalizer_settings.band_gains_db[band_index] == pytest.approx(expected_db)
        assert dialog.bypass_checkbox.isChecked() is False
        assert engine.equalizer_settings.bypass is False
        _settle_eq_smoothing(engine)

        measured_gain = _measure_sine_gain(engine, decoder)
        expected_gain = 10.0 ** (expected_db / 20.0)
        assert measured_gain == pytest.approx(expected_gain, rel=0.04)
        assert abs(measured_gain - baseline_gain) > 0.2
        assert engine._equalizer_failed is False
        assert engine.state is PlaybackState.PLAYING
        assert engine._active_decoder is decoder
        assert engine._stream is stream
        assert stream.stop_calls == 0
        assert stream.close_calls == 0
    finally:
        _finish_live_eq_rig(app, manager)


@pytest.mark.parametrize("preamp_tenths_db", (60, -60), ids=("positive", "negative"))
def test_preamp_mouse_drag_updates_pcm_repeatedly_without_stream_restart(
    monkeypatch, tmp_path, preamp_tenths_db
):
    app, manager, engine, decoder, stream, dialog = _create_live_eq_rig(
        monkeypatch, tmp_path, 96000, 1000.0
    )
    try:
        baseline_gain = _measure_sine_gain(engine, decoder)
        spy = QSignalSpy(dialog.settings_changed)
        _drag_slider_to(dialog.preamp_slider, preamp_tenths_db)

        assert spy.count() > 0
        expected_db = dialog.preamp_slider.value() / 10.0
        assert expected_db == pytest.approx(preamp_tenths_db / 10.0, abs=0.2)
        assert engine.equalizer_settings.preamp_db == pytest.approx(expected_db)
        assert dialog.bypass_checkbox.isChecked() is False
        assert engine.equalizer_settings.bypass is False
        _settle_eq_smoothing(engine)
        measured = _measure_sine_gain(engine, decoder)
        assert measured == pytest.approx(10.0 ** (expected_db / 20.0), rel=0.02)

        opposite_tenths_db = -preamp_tenths_db
        _drag_slider_to(dialog.preamp_slider, opposite_tenths_db)
        assert engine.equalizer_settings.preamp_db == pytest.approx(
            dialog.preamp_slider.value() / 10.0
        )
        _settle_eq_smoothing(engine)
        repeated = _measure_sine_gain(engine, decoder)
        expected_repeated = 10.0 ** ((dialog.preamp_slider.value() / 10.0) / 20.0)
        assert repeated == pytest.approx(expected_repeated, rel=0.02)
        assert abs(repeated - baseline_gain) > 0.2
        assert np.isfinite(repeated)
        assert engine._equalizer_failed is False
        assert engine.state is PlaybackState.PLAYING
        assert engine._active_decoder is decoder
        assert engine._stream is stream
        assert stream.stop_calls == 0
        assert stream.close_calls == 0
    finally:
        _finish_live_eq_rig(app, manager)


def _select_preset_by_qt(combo, preset_id: str) -> None:
    row = combo.findData(preset_id)
    assert row >= 0
    assert combo.itemData(row) == preset_id
    old_index = combo.currentIndex()
    activated_spy = QSignalSpy(combo.activated)
    combo.window().show()
    combo.window().activateWindow()
    combo.hidePopup()
    QApplication.processEvents()
    combo.showPopup()
    QApplication.processEvents()
    view = combo.view()
    assert view.isVisible()
    # Position the popup highlight (not the combo selection), then activate
    # with a real Qt key event as a user would. This exercises the popup's
    # activated path even on offscreen platforms that cannot route popup mouse.
    view.setCurrentIndex(combo.model().index(row, 0))
    assert combo.currentIndex() == old_index
    QTest.keyClick(view, Qt.Key.Key_Enter)
    QApplication.processEvents()
    assert combo.currentIndex() == row, (old_index, combo.currentIndex(), row)
    assert combo.currentData() == preset_id
    assert activated_spy.count() > 0


@pytest.mark.parametrize(
    "preset_id",
    tuple(EQUALIZER_PRESETS),
    ids=tuple(EQUALIZER_PRESETS),
)
def test_all_presets_publish_expected_curve_and_apply_to_pcm_live(monkeypatch, tmp_path, preset_id):
    app, manager, engine, decoder, stream, dialog = _create_live_eq_rig(
        monkeypatch, tmp_path, 96000, 500.0
    )
    try:
        baseline = _measure_sine_gain(engine, decoder)
        settings_spy = QSignalSpy(dialog.settings_changed)
        preset_row = dialog.preset_combo.findData(preset_id)
        previous_row = dialog.preset_combo.currentIndex()
        dialog.preset_combo.setCurrentIndex(preset_row)
        assert settings_spy.count() == 0  # index assignment alone is not activation
        assert engine.equalizer_settings.band_gains_db == (0.0,) * 10
        dialog.preset_combo.setCurrentIndex(previous_row)
        _select_preset_by_qt(dialog.preset_combo, preset_id)
        preset = EQUALIZER_PRESETS[preset_id]

        assert settings_spy.count() > 0

        assert engine.equalizer_settings.band_gains_db == preset.band_gains_db
        assert engine.equalizer_settings.preamp_db == preset.preamp_db
        assert dialog.settings.band_gains_db == preset.band_gains_db
        assert dialog.settings.preamp_db == preset.preamp_db
        if preset_id != "flat":
            assert dialog.bypass_checkbox.isChecked() is False
            assert engine.equalizer_settings.bypass is False
        _settle_eq_smoothing(engine)
        measured = _measure_sine_gain(engine, decoder)
        assert np.isfinite(measured)
        assert measured > 0.0
        assert np.max(np.abs(_callback(engine, 512))) < 1.0
        if preset_id == "flat":
            assert measured == pytest.approx(baseline, rel=0.005)
        else:
            assert abs(measured - baseline) > 0.05

        if preset_id != "flat":
            edited = dialog.band_sliders[4].value() + 10
            _drag_slider_to(dialog.band_sliders[4], edited)
            assert dialog.preset_combo.currentData() == "custom"
            assert engine.equalizer_settings.band_gains_db[4] == pytest.approx(
                dialog.band_sliders[4].value() / 10.0
            )
            _settle_eq_smoothing(engine)
            custom_pcm_gain = _measure_sine_gain(engine, decoder)
            assert np.isfinite(custom_pcm_gain)

        assert engine._equalizer_failed is False
        assert engine.state is PlaybackState.PLAYING
        assert engine._active_decoder is decoder
        assert engine._stream is stream
        assert stream.stop_calls == 0
        assert stream.close_calls == 0
    finally:
        _finish_live_eq_rig(app, manager)


@pytest.mark.parametrize("initial_bypass", (True, False), ids=("bypassed", "active"))
def test_flat_preset_preserves_bypass_through_qt_selection_and_callback(
    monkeypatch, tmp_path, initial_bypass
):
    app, manager, engine, decoder, stream, dialog = _create_live_eq_rig(
        monkeypatch, tmp_path, 96000, 500.0
    )
    try:
        custom = EqualizerSettings((6.0,) * 10, 3.0, initial_bypass)
        engine.set_equalizer_settings(
            band_gains_db=custom.band_gains_db,
            preamp_db=custom.preamp_db,
            bypass=custom.bypass,
        )
        dialog.set_settings(custom, "custom")
        _settle_eq_smoothing(engine)

        settings_spy = QSignalSpy(dialog.settings_changed)
        _select_preset_by_qt(dialog.preset_combo, "flat")

        assert settings_spy.count() > 0
        assert dialog.settings.band_gains_db == (0.0,) * 10
        assert dialog.settings.preamp_db == 0.0
        assert dialog.settings.bypass is initial_bypass
        assert engine.equalizer_settings == dialog.settings
        assert manager._equalizer_preset_id == "flat"
        assert dialog.bypass_checkbox.isChecked() is initial_bypass

        _settle_eq_smoothing(engine)
        assert _measure_sine_gain(engine, decoder) == pytest.approx(1.0, rel=0.005)
        assert engine.state is PlaybackState.PLAYING
        assert engine._active_decoder is decoder
        assert engine._stream is stream
        assert stream.stop_calls == 0
        assert stream.close_calls == 0
    finally:
        _finish_live_eq_rig(app, manager)


def test_bypass_and_reset_cycles_preserve_stored_curve_and_neutral_pcm(monkeypatch, tmp_path):
    app, manager, engine, decoder, stream, dialog = _create_live_eq_rig(
        monkeypatch, tmp_path, 96000, 1000.0
    )
    try:
        baseline = _measure_sine_gain(engine, decoder)
        for _ in range(3):
            _drag_slider_to(dialog.band_sliders[5], 80)
            assert dialog.bypass_checkbox.isChecked() is False
            _settle_eq_smoothing(engine)
            enabled = _measure_sine_gain(engine, decoder)
            assert enabled == pytest.approx(10.0 ** ((dialog.band_sliders[5].value() / 10) / 20), rel=0.04)

            QTest.mouseClick(dialog.bypass_checkbox, Qt.MouseButton.LeftButton)
            assert dialog.bypass_checkbox.isChecked() is True
            assert engine.equalizer_settings.band_gains_db[5] == pytest.approx(8.0, abs=0.2)
            _settle_eq_smoothing(engine)
            bypassed = _measure_sine_gain(engine, decoder)
            assert bypassed == pytest.approx(baseline, rel=0.005)

            QTest.mouseClick(dialog.bypass_checkbox, Qt.MouseButton.LeftButton)
            assert dialog.bypass_checkbox.isChecked() is False
            _settle_eq_smoothing(engine)
            restored = _measure_sine_gain(engine, decoder)
            assert restored == pytest.approx(enabled, rel=0.02)

        QTest.mouseClick(dialog.reset_button, Qt.MouseButton.LeftButton)
        assert dialog.bypass_checkbox.isChecked() is True
        assert engine.equalizer_settings.band_gains_db == (0.0,) * 10
        assert engine.equalizer_settings.preamp_db == 0.0
        _settle_eq_smoothing(engine)
        assert _measure_sine_gain(engine, decoder) == pytest.approx(baseline, rel=0.005)
        assert engine._equalizer_failed is False
        assert engine.state is PlaybackState.PLAYING
        assert engine._active_decoder is decoder
        assert engine._stream is stream
        assert stream.stop_calls == 0
        assert stream.close_calls == 0
    finally:
        _finish_live_eq_rig(app, manager)


@pytest.mark.parametrize(
    "settings",
    (
        EqualizerSettings((0.0,) * 10, 0.0, False),
        EqualizerSettings((12.0,) * 10, -12.0, True),
    ),
    ids=("flat", "bypass-retains-nonflat-settings"),
)
def test_full_callback_flat_and_bypass_are_transparent_with_replaygain(settings):
    engine = _playing_engine(0.1)
    engine._current_track_gain = 1.5  # deterministic positive ReplayGain path
    engine.set_equalizer_settings(
        band_gains_db=settings.band_gains_db,
        preamp_db=settings.preamp_db,
        bypass=settings.bypass,
    )

    output = _callback(engine, 256)

    np.testing.assert_array_equal(output, np.full((256, 2), 0.15, dtype=np.float32))
    assert engine._equalizer_failed is False


def test_full_callback_combined_eq_preamp_replaygain_is_finite_and_limited():
    engine = _playing_engine(0.35)
    engine._current_track_gain = 10.0 ** (6.0 / 20.0)  # ReplayGain upper clamp
    engine.set_equalizer_settings(
        band_gains_db=(12.0,) * 10,
        preamp_db=12.0,
        bypass=False,
    )

    output = np.concatenate([_callback(engine, 1024) for _ in range(5)])

    assert np.isfinite(output).all()
    assert np.max(np.abs(output)) <= 1.0
    assert np.max(np.abs(output[-1024:])) > 0.95  # the existing soft limiter engaged
    assert engine._equalizer_failed is False


def test_eq_dialog_changes_live_callback_pcm_without_restarting_playback(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(window_manager_module, "enumerate_output_devices", lambda: ([], None))

    engine = _playing_engine()
    engine._sample_rate = 48000
    decoder = SineDecoder()
    engine._active_decoder = decoder

    class ActiveStreamProbe:
        def __init__(self):
            self.stop_calls = 0
            self.close_calls = 0

        def stop(self):
            self.stop_calls += 1

        def close(self):
            self.close_calls += 1

    stream = ActiveStreamProbe()
    engine._stream = stream
    manager = WindowManager(
        engine,
        engine.handoff,
        PlaylistManager(),
        SessionManager(str(tmp_path / "session.json")),
    )
    try:
        manager._toggle_equalizer(True)
        dialog = manager._equalizer_dialog
        assert dialog is not None
        assert dialog.bypass_checkbox.isChecked()  # new sessions start neutral/bypassed

        baseline_rms = _settled_callback_rms(engine)

        # Editing the EQ activates it automatically when it was bypassed.
        dialog.band_sliders[5].setValue(120)  # 1 kHz band, +12 dB
        assert engine.equalizer_settings.band_gains_db[5] == 12.0
        assert engine.equalizer_settings.bypass is False
        assert dialog.bypass_checkbox.isChecked() is False
        enabled_band_rms = _settled_callback_rms(engine)
        assert enabled_band_rms > baseline_rms * 3.0
        assert enabled_band_rms == pytest.approx(baseline_rms * (10.0 ** (12.0 / 20.0)), rel=0.08)

        dialog.preamp_slider.setValue(-120)  # -12 dB, smoothed on the callback
        attenuated_rms = _settled_callback_rms(engine)
        assert attenuated_rms == pytest.approx(enabled_band_rms * (10.0 ** (-12.0 / 20.0)), rel=0.03)

        dialog.reset_button.click()
        reset_rms = _settled_callback_rms(engine)
        assert reset_rms == pytest.approx(baseline_rms, rel=0.005)
        assert engine.equalizer_settings.bypass is True
        assert engine.equalizer_settings.band_gains_db == (0.0,) * 10
        assert engine.equalizer_settings.preamp_db == 0.0

        preset_row = dialog.preset_combo.findData("rock")
        dialog.preset_combo.setCurrentIndex(preset_row)
        dialog.preset_combo.activated.emit(preset_row)
        assert engine.equalizer_settings.bypass is False
        assert dialog.bypass_checkbox.isChecked() is False
        assert engine.equalizer_settings.band_gains_db == dialog.settings.band_gains_db

        dialog.reset_button.click()
        flat_active_rms = _settled_callback_rms(engine)
        dialog.preamp_slider.setValue(-120)
        assert engine.equalizer_settings.bypass is False
        preamp_only_rms = _settled_callback_rms(engine)
        assert preamp_only_rms == pytest.approx(
            flat_active_rms * (10.0 ** (-12.0 / 20.0)), rel=0.03
        )
        dialog.reset_button.click()
        assert _settled_callback_rms(engine) == pytest.approx(baseline_rms, rel=0.005)

        for value in (20, -40, 90, -100, 120, 0, 60, -20, 110, 30):
            dialog.band_sliders[5].setValue(value)
            dialog.preamp_slider.setValue(-value)
            output = _callback(engine, 64)
            assert np.isfinite(output).all()

        _settled_callback_rms(engine, blocks=8)
        assert engine._equalizer_failed is False
        assert engine.state is PlaybackState.PLAYING
        assert engine._active_decoder is decoder
        assert engine._stream is stream
        assert stream.stop_calls == 0
        assert stream.close_calls == 0
    finally:
        manager.shutdown()
        manager.deleteLater()
        app.processEvents()


def test_real_qt_slider_drag_publishes_band_and_preamp_without_bypass_toggle(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(window_manager_module, "enumerate_output_devices", lambda: ([], None))

    engine = _playing_engine()
    decoder = SineDecoder()
    engine._active_decoder = decoder

    class ActiveStreamProbe:
        def __init__(self):
            self.stop_calls = 0
            self.close_calls = 0

        def stop(self):
            self.stop_calls += 1

        def close(self):
            self.close_calls += 1

    stream = ActiveStreamProbe()
    engine._stream = stream

    session = SessionManager(str(tmp_path / "session.json"))
    manager = WindowManager(engine, engine.handoff, PlaylistManager(), session)
    try:
        manager._toggle_equalizer(True)
        dialog = manager._equalizer_dialog
        assert dialog is not None
        assert dialog.bypass_checkbox.isChecked() is True

        baseline_rms = _settled_callback_rms(engine)
        stop_audio = threading.Event()
        phase = ["idle"]
        captured_rms = {"band": [], "preamp": []}
        callback_errors = []

        def audio_callback_worker():
            while not stop_audio.is_set():
                output = np.empty((128, 2), dtype=np.float32)
                try:
                    engine._audio_callback(output, 128, None, None)
                    if not np.isfinite(output).all():
                        raise AssertionError("live slider update produced non-finite PCM")
                    stage = phase[0]
                    if stage in captured_rms:
                        captured_rms[stage].append(
                            float(np.sqrt(np.mean(np.square(output.astype(np.float64)))))
                        )
                except BaseException as exc:
                    callback_errors.append(exc)
                    return
                time.sleep(0.001)

        audio_thread = threading.Thread(target=audio_callback_worker, daemon=True)
        audio_thread.start()
        band_slider = dialog.band_sliders[5]  # 1 kHz center, matching SineDecoder
        band_moves = QSignalSpy(band_slider.sliderMoved)
        band_settings = QSignalSpy(dialog.settings_changed)
        _drag_slider_to(band_slider, 120)
        assert band_moves.count() > 0
        assert band_settings.count() > 0
        assert engine.equalizer_settings.band_gains_db[5] == pytest.approx(
            band_slider.value() / 10.0
        )
        assert not engine.equalizer_settings.bypass
        assert dialog.bypass_checkbox.isChecked() is False
        phase[0] = "band"
        time.sleep(0.1)
        boosted_rms = float(np.mean(captured_rms["band"][-10:]))
        assert boosted_rms > baseline_rms * 3.0

        preamp_slider = dialog.preamp_slider
        preamp_moves = QSignalSpy(preamp_slider.sliderMoved)
        preamp_settings = QSignalSpy(dialog.settings_changed)
        _drag_slider_to(preamp_slider, -120)
        assert preamp_moves.count() > 0
        assert preamp_settings.count() > 0
        preamp_db = preamp_slider.value() / 10.0
        assert engine.equalizer_settings.preamp_db == pytest.approx(preamp_db)
        assert not engine.equalizer_settings.bypass

        phase[0] = "preamp"
        time.sleep(0.1)
        attenuated_rms = float(np.mean(captured_rms["preamp"][-10:]))
        assert attenuated_rms == pytest.approx(
            boosted_rms * (10.0 ** (preamp_db / 20.0)), rel=0.08
        )
        assert np.isfinite(attenuated_rms)
        stop_audio.set()
        audio_thread.join(timeout=3)
        assert not audio_thread.is_alive()
        assert callback_errors == []
        assert engine._equalizer_failed is False
        assert engine.state is PlaybackState.PLAYING
        assert engine._active_decoder is decoder
        assert engine._stream is stream
        assert stream.stop_calls == 0
        assert stream.close_calls == 0
    finally:
        if "stop_audio" in locals():
            stop_audio.set()
        if "audio_thread" in locals():
            audio_thread.join(timeout=3)
        manager.shutdown()
        manager.deleteLater()
        app.processEvents()
