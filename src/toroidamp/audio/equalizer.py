"""Standalone stateful 10-band stereo peaking equalizer processor.

This module deliberately has no PlayerEngine, Qt, device, persistence, or UI
dependencies. Configuration is prepared by the caller/control thread and
published as an immutable snapshot. ``process`` owns all filter state and is
intended to be called by one audio-processing thread.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

import numpy as np


BAND_FREQUENCIES_HZ = (31.0, 62.0, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0)
MAX_BAND_GAIN_DB = 12.0
MAX_PREAMP_DB = 12.0
DEFAULT_SMOOTHING_SECONDS = 0.030
NYQUIST_MARGIN = 0.90

# Normalized (b0, b1, b2, a1, a2) coefficients for transposed direct form II.
_IDENTITY = (1.0, 0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True, slots=True)
class EqualizerSettings:
    """Immutable user parameters; gains are retained even if a band is inactive."""

    band_gains_db: tuple[float, ...] = (0.0,) * len(BAND_FREQUENCIES_HZ)
    preamp_db: float = 0.0
    bypass: bool = True


@dataclass(frozen=True, slots=True)
class _PreparedSettings:
    generation: int
    settings: EqualizerSettings
    coefficients: tuple[tuple[float, float, float, float, float], ...]
    preamp_linear: float
    active_frequencies_hz: tuple[float, ...]
    neutral: bool


@dataclass(slots=True)
class _Transition:
    target_bank: int
    prepared: _PreparedSettings
    total_frames: int
    elapsed_frames: int = 0


def _validate_db(value: float, limit: float, label: str) -> float:
    value = float(value)
    if not math.isfinite(value) or not -limit <= value <= limit:
        raise ValueError(f"{label} must be finite and within [-{limit:g}, {limit:g}] dB")
    return value


def _peaking_coefficients(
    frequency_hz: float,
    gain_db: float,
    sample_rate: int,
    q: float,
) -> tuple[float, float, float, float, float]:
    """Design one RBJ peaking biquad; a zero-dB band is exact identity."""
    if gain_db == 0.0:
        return _IDENTITY

    omega = 2.0 * math.pi * frequency_hz / sample_rate
    sine = math.sin(omega)
    cosine = math.cos(omega)
    alpha = sine / (2.0 * q)
    amplitude = 10.0 ** (gain_db / 40.0)
    a0 = 1.0 + alpha / amplitude
    return (
        (1.0 + alpha * amplitude) / a0,
        (-2.0 * cosine) / a0,
        (1.0 - alpha * amplitude) / a0,
        (-2.0 * cosine) / a0,
        (1.0 - alpha / amplitude) / a0,
    )


class _FilterBank:
    """One cascade and its callback-owned per-band/per-channel delay state."""

    def __init__(self, prepared: _PreparedSettings):
        self.prepared = prepared
        self.z1 = [[0.0, 0.0] for _ in BAND_FREQUENCIES_HZ]
        self.z2 = [[0.0, 0.0] for _ in BAND_FREQUENCIES_HZ]

    def configure_from(self, prepared: _PreparedSettings, source: _FilterBank) -> None:
        # A parameter change is a time-varying filter. Seed the replacement
        # bank with the current delay state, then crossfade outputs; do not
        # reset the signal history or interpolate denominator coefficients.
        self.prepared = prepared
        self.z1 = [state.copy() for state in source.z1]
        self.z2 = [state.copy() for state in source.z2]

    def reset_state(self) -> None:
        """Clear the fixed stereo delay state without rebuilding coefficients."""
        for band_index in range(len(BAND_FREQUENCIES_HZ)):
            self.z1[band_index][0] = 0.0
            self.z1[band_index][1] = 0.0
            self.z2[band_index][0] = 0.0
            self.z2[band_index][1] = 0.0

    def process(self, pcm: np.ndarray) -> np.ndarray:
        if self.prepared.neutral:
            return pcm.astype(np.float64, copy=True)

        # ndarray scalar indexing from Python dominates short callback blocks.
        # Convert once to nested native lists, recurse with Python floats, then
        # return to NumPy in one bulk conversion. This remains an allocation in
        # the isolated processor and must be measured again in engine context.
        working = pcm.tolist()
        for band_index, (b0, b1, b2, a1, a2) in enumerate(self.prepared.coefficients):
            if (b0, b1, b2, a1, a2) == _IDENTITY:
                continue

            z10, z11 = self.z1[band_index]
            z20, z21 = self.z2[band_index]
            for frame in working:
                input_left, input_right = frame
                output_left = b0 * input_left + z10
                output_right = b0 * input_right + z11
                next_z10 = b1 * input_left - a1 * output_left + z20
                next_z11 = b1 * input_right - a1 * output_right + z21
                z20 = b2 * input_left - a2 * output_left
                z21 = b2 * input_right - a2 * output_right
                z10, z11 = next_z10, next_z11
                frame[0] = output_left
                frame[1] = output_right
            self.z1[band_index] = [z10, z11]
            self.z2[band_index] = [z20, z21]

        working = np.asarray(working, dtype=np.float64)
        working *= self.prepared.preamp_linear
        return working

    @property
    def preamp_linear(self) -> float:
        return self.prepared.preamp_linear


class EqualizerProcessor:
    """10-band stereo EQ with block-continuous state and smoothed updates.

    Settings must be published by one control thread. ``process`` must have a
    single owner thread, normally the audio callback. Coefficients are built
    in ``set_settings`` (outside ``process``). Updates crossfade between two
    state-seeded filter banks over ``smoothing_seconds``; coefficients are
    never linearly interpolated. The second bank runs only during transitions.
    """

    def __init__(
        self,
        sample_rate: int,
        *,
        smoothing_seconds: float = DEFAULT_SMOOTHING_SECONDS,
        q: float = math.sqrt(2.0),
    ):
        if isinstance(sample_rate, bool) or int(sample_rate) != sample_rate or sample_rate <= 0:
            raise ValueError("sample_rate must be a positive integer")
        if not math.isfinite(smoothing_seconds) or smoothing_seconds <= 0.0:
            raise ValueError("smoothing_seconds must be finite and positive")
        if not math.isfinite(q) or q <= 0.0:
            raise ValueError("q must be finite and positive")

        self.sample_rate = int(sample_rate)
        self.smoothing_seconds = float(smoothing_seconds)
        self.q = float(q)
        self._generation = 0
        initial = self._prepare(EqualizerSettings(), self._generation)
        self._published = initial
        self._active_generation = initial.generation
        self._active_bank = 0
        self._banks = [_FilterBank(initial), _FilterBank(initial)]
        self._transition: _Transition | None = None

    @property
    def settings(self) -> EqualizerSettings:
        """Latest requested settings, which may still be smoothing in."""
        return self._published.settings

    @property
    def active_frequencies_hz(self) -> tuple[float, ...]:
        """Band centers below the configured Nyquist safety margin."""
        return self._published.active_frequencies_hz

    @property
    def transition_active(self) -> bool:
        return self._transition is not None

    def set_settings(
        self,
        *,
        band_gains_db: Iterable[float] | None = None,
        preamp_db: float | None = None,
        bypass: bool | None = None,
    ) -> EqualizerSettings:
        """Prepare and atomically publish a complete immutable config snapshot."""
        previous = self._published.settings
        if band_gains_db is None:
            gains = previous.band_gains_db
        else:
            values = tuple(band_gains_db)
            if len(values) != len(BAND_FREQUENCIES_HZ):
                raise ValueError(f"Exactly {len(BAND_FREQUENCIES_HZ)} band gains are required")
            gains = tuple(_validate_db(value, MAX_BAND_GAIN_DB, "band gain") for value in values)

        new_settings = EqualizerSettings(
            band_gains_db=gains,
            preamp_db=(
                previous.preamp_db
                if preamp_db is None
                else _validate_db(preamp_db, MAX_PREAMP_DB, "preamp")
            ),
            bypass=previous.bypass if bypass is None else bool(bypass),
        )
        if new_settings == previous:
            return previous

        self._generation += 1
        prepared = self._prepare(new_settings, self._generation)
        # A single immutable reference publication avoids taking a UI-owned
        # mutex in the audio processing path. Caller is the sole writer.
        self._published = prepared
        return new_settings

    def reset_state(self) -> None:
        """Clear filter history while preserving the active/published settings.

        Intended for the processing owner at a seek boundary, or for the
        control thread only after the output stream has been fully released.
        An in-progress parameter transition restarts from zero state.
        """
        for bank in self._banks:
            bank.reset_state()
        if self._transition is not None:
            self._transition.elapsed_frames = 0

    def _prepare(self, settings: EqualizerSettings, generation: int) -> _PreparedSettings:
        limit_hz = self.sample_rate * 0.5 * NYQUIST_MARGIN
        active = tuple(f for f in BAND_FREQUENCIES_HZ if f < limit_hz)
        coefficients: list[tuple[float, float, float, float, float]] = []
        for frequency, gain in zip(BAND_FREQUENCIES_HZ, settings.band_gains_db):
            if settings.bypass or frequency >= limit_hz:
                coefficients.append(_IDENTITY)
            else:
                coefficients.append(_peaking_coefficients(frequency, gain, self.sample_rate, self.q))

        preamp_linear = 1.0 if settings.bypass else 10.0 ** (settings.preamp_db / 20.0)
        neutral = preamp_linear == 1.0 and all(coefficient == _IDENTITY for coefficient in coefficients)
        return _PreparedSettings(
            generation=generation,
            settings=settings,
            coefficients=tuple(coefficients),
            preamp_linear=preamp_linear,
            active_frequencies_hz=active,
            neutral=neutral,
        )

    def process(self, pcm: np.ndarray) -> np.ndarray:
        """Process a float32 ``(frames, 2)`` block without mutating its input."""
        if not isinstance(pcm, np.ndarray) or pcm.dtype != np.float32 or pcm.ndim != 2 or pcm.shape[1] != 2:
            raise ValueError("pcm must be a NumPy float32 array with shape (frames, 2)")
        if len(pcm) == 0:
            return pcm

        latest = self._published
        if self._transition is None and latest.generation != self._active_generation:
            active_bank = self._banks[self._active_bank]
            if latest.neutral and active_bank.prepared.neutral:
                # Changing stored gains while bypassed (or Flat) does not
                # change the audible transfer function and needs no fade.
                active_bank.prepared = latest
                self._active_generation = latest.generation
            else:
                target_bank = 1 - self._active_bank
                self._banks[target_bank].configure_from(latest, active_bank)
                self._transition = _Transition(
                    target_bank=target_bank,
                    prepared=latest,
                    total_frames=max(2, int(round(self.sample_rate * self.smoothing_seconds))),
                )

        transition = self._transition
        if transition is None:
            prepared = latest
            bank = self._banks[self._active_bank]
            if prepared.neutral:
                # Exact transparent path for Flat and bypass; preserve both
                # the user's values and the original float32 samples.
                return pcm
            return bank.process(pcm).astype(np.float32)

        old_pcm = self._banks[self._active_bank].process(pcm)
        new_pcm = self._banks[transition.target_bank].process(pcm)
        positions = transition.elapsed_frames + np.arange(len(pcm), dtype=np.float64)
        alpha = np.clip(positions / float(transition.total_frames - 1), 0.0, 1.0)[:, None]
        result = old_pcm + (new_pcm - old_pcm) * alpha
        transition.elapsed_frames += len(pcm)

        if transition.elapsed_frames >= transition.total_frames:
            self._active_bank = transition.target_bank
            self._active_generation = transition.prepared.generation
            self._transition = None

        return result.astype(np.float32)
