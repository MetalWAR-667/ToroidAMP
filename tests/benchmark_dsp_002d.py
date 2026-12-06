"""Reproducible synthetic PlayerEngine callback benchmark for DSP-002D.

Run from the repository root:
    python tests/benchmark_dsp_002d.py

This calls the production callback directly without opening a PortAudio stream.
It measures callback wall time, not device scheduling or physical underruns.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.equalizer import EqualizerProcessor
from toroidamp.audio.player import FadeState, PlaybackState, PlayerEngine


BLOCK_SIZES = (32, 64, 128, 256, 512, 1024)
SAMPLE_RATES = (44100, 48000, 96000)


class SyntheticDecoder:
    def __init__(self, block_size: int):
        t = np.arange(block_size, dtype=np.float32)
        mono = (0.03 * np.sin(t * np.float32(0.017))).astype(np.float32)
        self._block = np.column_stack((mono, mono)).astype(np.float32, copy=False)

    def read_frames(self, frames: int) -> np.ndarray:
        return self._block[:frames]


def _new_engine(sample_rate: int, frames: int) -> PlayerEngine:
    engine = PlayerEngine(AnalysisHandoff(buffer_frames=2048))
    engine._sample_rate = sample_rate
    engine._equalizer = EqualizerProcessor(sample_rate)
    engine._active_decoder = SyntheticDecoder(frames)
    engine._state = PlaybackState.PLAYING
    engine._fade_state = FadeState.PLAYING
    engine._fade_envelope = 1.0
    engine._fade_enabled = False
    engine._volume = 1.0
    return engine


def _call(engine: PlayerEngine, frames: int) -> None:
    output = np.empty((frames, 2), dtype=np.float32)
    engine._audio_callback(output, frames, None, None)
    if engine.state is not PlaybackState.PLAYING:
        raise RuntimeError("synthetic callback left PLAYING")


def _settle(engine: PlayerEngine, frames: int) -> None:
    while engine._equalizer.transition_active:
        _call(engine, frames)


def _measure(engine: PlayerEngine, frames: int, samples: int, mode: str) -> list[int]:
    timings: list[int] = []
    if mode == "smoothing":
        for index in range(samples):
            gain = -3.0 if index % 2 == 0 else 3.0
            preamp = 3.0 if index % 2 == 0 else -3.0
            engine.set_equalizer_settings(
                band_gains_db=(gain,) * 10,
                preamp_db=preamp,
                bypass=False,
            )
            started = time.perf_counter_ns()
            _call(engine, frames)
            timings.append(time.perf_counter_ns() - started)
            _settle(engine, frames)
        return timings

    for _ in range(samples):
        started = time.perf_counter_ns()
        _call(engine, frames)
        timings.append(time.perf_counter_ns() - started)
    return timings


def _percentile_us(values_ns: list[int], percentile: float) -> float:
    return float(np.percentile(np.asarray(values_ns, dtype=np.float64), percentile) / 1000.0)


def run(normal_samples: int, smoothing_samples: int) -> None:
    print(f"python={sys.version.split()[0]}, numpy={np.__version__}")
    print("mode,sample_rate,frames,n,p50_us,p95_us,max_us,deadline_us,p95_pct,max_pct")

    for sample_rate in SAMPLE_RATES:
        for frames in BLOCK_SIZES:
            for mode in ("bypass", "steady", "smoothing"):
                engine = _new_engine(sample_rate, frames)
                if mode == "bypass":
                    engine.set_equalizer_settings(
                        band_gains_db=(6.0,) * 10,
                        preamp_db=-6.0,
                        bypass=True,
                    )
                else:
                    engine.set_equalizer_settings(
                        band_gains_db=(3.0,) * 10,
                        preamp_db=-3.0,
                        bypass=False,
                    )
                    _settle(engine, frames)

                for _ in range(10):
                    _call(engine, frames)

                count = smoothing_samples if mode == "smoothing" else normal_samples
                timings = _measure(engine, frames, count, mode)
                deadline_us = frames / sample_rate * 1_000_000.0
                p50_us = _percentile_us(timings, 50)
                p95_us = _percentile_us(timings, 95)
                max_us = max(timings) / 1000.0
                print(
                    f"{mode},{sample_rate},{frames},{count},"
                    f"{p50_us:.3f},{p95_us:.3f},{max_us:.3f},{deadline_us:.3f},"
                    f"{100.0 * p95_us / deadline_us:.3f},{100.0 * max_us / deadline_us:.3f}"
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=100, help="samples per bypass/steady configuration")
    parser.add_argument("--smoothing-samples", type=int, default=20, help="transition-start samples per configuration")
    args = parser.parse_args()
    if args.samples < 1 or args.smoothing_samples < 1:
        parser.error("sample counts must be positive")
    run(args.samples, args.smoothing_samples)
