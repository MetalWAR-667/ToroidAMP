"""Numerical and smoothing probes for the isolated DSP-002A equalizer."""

import math

import numpy as np
import pytest

from toroidamp.audio.equalizer import (
    BAND_FREQUENCIES_HZ,
    EqualizerProcessor,
    EqualizerSettings,
)


def _tone(frequency_hz, sample_rate, frames, start=0, amplitude=0.25):
    t = (np.arange(start, start + frames, dtype=np.float64) / sample_rate)
    wave = (amplitude * np.sin(2.0 * math.pi * frequency_hz * t)).astype(np.float32)
    return np.column_stack((wave, wave))


def _run_tone(processor, frequency_hz, sample_rate, duration_seconds=0.65, block_size=1024):
    total = int(sample_rate * duration_seconds)
    output = []
    for start in range(0, total, block_size):
        frames = min(block_size, total - start)
        output.append(processor.process(_tone(frequency_hz, sample_rate, frames, start)))
    return np.concatenate(output, axis=0)


def _rms(data):
    return float(np.sqrt(np.mean(np.square(data.astype(np.float64)))))


def _frequency_response(coefficients, frequency_hz, sample_rate):
    omega = 2.0 * math.pi * frequency_hz / sample_rate
    z1 = complex(math.cos(omega), -math.sin(omega))
    z2 = z1 * z1
    response = 1.0 + 0.0j
    for b0, b1, b2, a1, a2 in coefficients:
        response *= (b0 + b1 * z1 + b2 * z2) / (1.0 + a1 * z1 + a2 * z2)
    return abs(response)


def test_flat_and_bypass_are_bit_exact_and_bypass_keeps_configuration():
    processor = EqualizerProcessor(48000)
    pcm = np.random.default_rng(42).uniform(-1, 1, (257, 2)).astype(np.float32)
    original = pcm.copy()

    assert processor.process(pcm) is pcm
    processor.set_settings(band_gains_db=[3.0] + [0.0] * 9, preamp_db=-2.0, bypass=True)
    assert processor.process(pcm) is pcm
    assert np.array_equal(pcm, original)
    assert processor.settings == EqualizerSettings((3.0,) + (0.0,) * 9, -2.0, True)


def test_live_bypass_smooths_to_dry_and_retains_band_and_preamp_values():
    sample_rate = 48000
    processor = EqualizerProcessor(sample_rate)
    gains = (0.0, 0.0, 6.0) + (0.0,) * 7
    processor.set_settings(band_gains_db=gains, preamp_db=-2.0, bypass=False)
    _run_tone(processor, 1000.0, sample_rate, duration_seconds=0.1)

    processor.set_settings(bypass=True)
    transition_frames = int(sample_rate * processor.smoothing_seconds) + 32
    processor.process(_tone(1000.0, sample_rate, transition_frames, start=5000))
    assert processor.transition_active is False
    dry = _tone(1000.0, sample_rate, 64, start=transition_frames + 5000)
    assert processor.process(dry) is dry
    assert processor.settings.band_gains_db == gains
    assert processor.settings.preamp_db == -2.0
    assert processor.settings.bypass is True


@pytest.mark.parametrize("frequency_hz", BAND_FREQUENCIES_HZ)
def test_each_positive_band_reaches_its_requested_center_gain(frequency_hz):
    sample_rate = 96000
    processor = EqualizerProcessor(sample_rate)
    gains = [0.0] * len(BAND_FREQUENCIES_HZ)
    gains[BAND_FREQUENCIES_HZ.index(frequency_hz)] = 6.0
    processor.set_settings(band_gains_db=gains, bypass=False)

    output = _run_tone(processor, frequency_hz, sample_rate)
    measured = _rms(output[-sample_rate // 4:]) / _rms(
        _tone(frequency_hz, sample_rate, len(output))[-sample_rate // 4:]
    )
    measured_db = 20.0 * math.log10(measured)
    assert measured_db == pytest.approx(6.0, abs=0.20)


def test_negative_band_gain_and_combined_cascade_match_theoretical_response():
    sample_rate = 96000
    processor = EqualizerProcessor(sample_rate)
    gains = (3.0, -2.0, 1.5, 0.0, -1.0, 2.0, 0.0, 0.0, 1.0, -3.0)
    processor.set_settings(band_gains_db=gains, preamp_db=-1.5, bypass=False)
    frequency_hz = 1000.0
    output = _run_tone(processor, frequency_hz, sample_rate, duration_seconds=0.8)

    input_rms = _rms(_tone(frequency_hz, sample_rate, len(output))[-sample_rate // 4:])
    measured = _rms(output[-sample_rate // 4:]) / input_rms
    expected = _frequency_response(processor._published.coefficients, frequency_hz, sample_rate)
    expected *= 10.0 ** (-1.5 / 20.0)
    assert measured == pytest.approx(expected, rel=0.015)

    negative = EqualizerProcessor(sample_rate)
    negative.set_settings(band_gains_db=(0.0, 0.0, -6.0) + (0.0,) * 7, bypass=False)
    output = _run_tone(negative, 125.0, sample_rate)
    measured_db = 20.0 * math.log10(_rms(output[-sample_rate // 4:]) / _rms(
        _tone(125.0, sample_rate, len(output))[-sample_rate // 4:]
    ))
    assert measured_db == pytest.approx(-6.0, abs=0.20)


@pytest.mark.parametrize("gain_db", (12.0, -12.0))
def test_preamp_is_independent_of_band_gains_and_reaches_requested_gain(gain_db):
    sample_rate = 48000
    processor = EqualizerProcessor(sample_rate)
    processor.set_settings(preamp_db=gain_db, bypass=False)
    output = _run_tone(processor, 1000.0, sample_rate)
    input_rms = _rms(_tone(1000.0, sample_rate, len(output))[-sample_rate // 4:])
    measured_db = 20.0 * math.log10(_rms(output[-sample_rate // 4:]) / input_rms)
    assert measured_db == pytest.approx(gain_db, abs=0.02)
    assert processor.settings.band_gains_db == (0.0,) * 10


def test_preamp_does_not_add_a_second_clipper_or_claim_headroom():
    processor = EqualizerProcessor(48000)
    processor.set_settings(preamp_db=12.0, bypass=False)
    pcm = np.full((256, 2), 0.9, dtype=np.float32)
    output = processor.process(pcm)
    assert np.isfinite(output).all()
    assert float(np.max(output)) > 1.0
    assert np.all(pcm == 0.9)


def test_state_is_continuous_across_blocks_and_channels_are_independent():
    sample_rate = 48000
    gains = (0.0, 0.0, 6.0) + (0.0,) * 7
    whole = EqualizerProcessor(sample_rate)
    split = EqualizerProcessor(sample_rate)
    whole.set_settings(band_gains_db=gains, bypass=False)
    split.set_settings(band_gains_db=gains, bypass=False)
    signal = np.random.default_rng(7).normal(0, 0.2, (4097, 2)).astype(np.float32)

    expected = whole.process(signal)
    pieces = [split.process(signal[a:b]) for a, b in ((0, 17), (17, 211), (211, 1024), (1024, 4097))]
    actual = np.concatenate(pieces, axis=0)
    np.testing.assert_allclose(actual, expected, rtol=0.0, atol=1e-7)

    mono_left = np.column_stack((
        0.25 * np.sin(2 * math.pi * 1000 * np.arange(2048) / sample_rate),
        np.zeros(2048),
    )).astype(np.float32)
    isolated = EqualizerProcessor(sample_rate)
    isolated.set_settings(band_gains_db=(0.0, 0.0, 6.0) + (0.0,) * 7, bypass=False)
    channel_output = isolated.process(mono_left)
    assert np.max(np.abs(channel_output[:, 1])) == 0.0
    assert np.max(np.abs(channel_output[:, 0])) > 0.0


@pytest.mark.parametrize("sample_rate", (22050, 32000, 44100, 48000, 96000))
def test_impulse_and_tone_remain_finite_at_supported_sample_rates(sample_rate):
    processor = EqualizerProcessor(sample_rate)
    gains = (12.0, -12.0, 9.0, -9.0, 6.0, -6.0, 4.0, -4.0, 2.0, -2.0)
    processor.set_settings(band_gains_db=gains, preamp_db=3.0, bypass=False)
    pcm = np.zeros((8192, 2), dtype=np.float32)
    pcm[0, 0] = 0.5
    pcm[:, 1] = 0.1 * np.sin(2 * math.pi * 1000 * np.arange(len(pcm)) / sample_rate)

    output = processor.process(pcm)
    assert output.dtype == np.float32
    assert output.shape == pcm.shape
    assert np.isfinite(output).all()
    assert float(np.max(np.abs(output))) < 20.0
    for coefficients in processor._published.coefficients:
        poles = np.roots((1.0, coefficients[3], coefficients[4]))
        assert np.max(np.abs(poles)) < 1.0


@pytest.mark.parametrize(
    "sample_rate, expected_active_count",
    ((22050, 9), (32000, 9), (44100, 10), (48000, 10), (96000, 10)),
)
def test_bands_above_nyquist_margin_are_omitted_but_settings_are_retained(
    sample_rate, expected_active_count
):
    processor = EqualizerProcessor(sample_rate)
    gains = (0.0,) * 9 + (12.0,)
    processor.set_settings(band_gains_db=gains, bypass=False)
    assert len(processor.active_frequencies_hz) == expected_active_count
    assert processor.settings.band_gains_db == gains

    if 16000.0 not in processor.active_frequencies_hz:
        pcm = np.random.default_rng(5).uniform(-1, 1, (128, 2)).astype(np.float32)
        assert processor.process(pcm) is pcm


def test_parameter_changes_are_smoothed_and_latest_change_is_not_lost():
    sample_rate = 48000
    processor = EqualizerProcessor(sample_rate)
    source = _tone(1000.0, sample_rate, 4096)
    chunks = [processor.process(source[i:i + 64]) for i in range(0, 256, 64)]
    processor.set_settings(band_gains_db=(0.0, 0.0, 12.0) + (0.0,) * 7, bypass=False)
    first_transition = processor.process(source[256:320])
    chunks.append(first_transition)

    # A second control update arrives while the first crossfade is underway.
    processor.set_settings(band_gains_db=(0.0, 0.0, -12.0) + (0.0,) * 7, bypass=False)
    cursor = 320
    while cursor < len(source):
        end = min(cursor + 64, len(source))
        chunks.append(processor.process(source[cursor:end]))
        cursor = end
    output = np.concatenate(chunks, axis=0)

    # The first sample after the change remains continuous with the old path;
    # no coefficient interpolation or abrupt output switch is used.
    jump = abs(float(output[256, 0] - output[255, 0]))
    assert jump < 0.04
    assert float(np.max(np.abs(np.diff(output[:, 0])))) < 0.04
    assert np.isfinite(output).all()
    assert processor.settings.band_gains_db[2] == -12.0
    assert processor.transition_active is False


def test_variable_block_sizes_preserve_float32_stereo_contract():
    processor = EqualizerProcessor(44100)
    processor.set_settings(band_gains_db=(2.0,) * 10, preamp_db=-2.0, bypass=False)
    rng = np.random.default_rng(99)
    for frames in (1, 17, 32, 64, 127, 256, 512, 1024, 79):
        output = processor.process(rng.normal(0, 0.05, (frames, 2)).astype(np.float32))
        assert output.shape == (frames, 2)
        assert output.dtype == np.float32
        assert np.isfinite(output).all()


@pytest.mark.parametrize("kwargs", (
    {"band_gains_db": (0.0,) * 9},
    {"band_gains_db": (13.0,) + (0.0,) * 9},
    {"preamp_db": -13.0},
    {"preamp_db": float("nan")},
))
def test_invalid_settings_are_rejected(kwargs):
    processor = EqualizerProcessor(44100)
    with pytest.raises(ValueError):
        processor.set_settings(**kwargs)


def test_invalid_pcm_contract_is_rejected():
    processor = EqualizerProcessor(44100)
    with pytest.raises(ValueError):
        processor.process(np.zeros((32, 2), dtype=np.float64))
    with pytest.raises(ValueError):
        processor.process(np.zeros((32, 1), dtype=np.float32))
