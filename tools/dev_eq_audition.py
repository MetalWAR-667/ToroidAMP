"""Development-only real-track audition through the production PlayerEngine.

This source-tree helper is not registered as a project script or included in
the PyInstaller entry-point graph. It opens one normal PlayerEngine output
stream and exits through PlayerEngine.close() on EOF or Ctrl+C.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from toroidamp.analysis.audio_frame import AnalysisHandoff  # noqa: E402
from toroidamp.audio.equalizer import BAND_FREQUENCIES_HZ  # noqa: E402
from toroidamp.audio.player import PlayerEngine, PlaybackState  # noqa: E402


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audition one track through PlayerEngine's DSP-002B EQ.")
    parser.add_argument("track", type=Path, help="Path to a supported music file")
    parser.add_argument(
        "--band",
        action="append",
        default=[],
        metavar="HZ=DB",
        help="Band gain, repeatable; for example --band 125=4 --band 4000=-2",
    )
    parser.add_argument("--preamp", type=float, default=0.0, help="Preamp gain in dB (-12..+12)")
    parser.add_argument("--dry", action="store_true", help="Audition Flat/bypass for comparison")
    return parser.parse_args()


def main() -> int:
    args = _arguments()
    if not args.track.is_file():
        print(f"Track not found: {args.track}", file=sys.stderr)
        return 2

    gains = [0.0] * len(BAND_FREQUENCIES_HZ)
    for spec in args.band:
        try:
            frequency_text, gain_text = spec.split("=", 1)
            frequency = float(frequency_text)
            gain = float(gain_text)
            index = BAND_FREQUENCIES_HZ.index(frequency)
        except (ValueError, TypeError):
            print(f"Invalid band {spec!r}; use one of {BAND_FREQUENCIES_HZ} as HZ=DB", file=sys.stderr)
            return 2
        gains[index] = gain

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    engine = PlayerEngine(AnalysisHandoff())
    try:
        engine.load(str(args.track.resolve()))
        if not args.dry:
            engine.set_equalizer_settings(
                band_gains_db=gains,
                preamp_db=args.preamp,
                bypass=False,
            )
        engine.play()
        print(
            f"Playing {args.track.name} at {engine.equalizer_sample_rate} Hz; "
            f"EQ {'bypassed' if args.dry else 'enabled'}. Press Ctrl+C to stop."
        )
        while engine.state == PlaybackState.PLAYING:
            time.sleep(0.1)
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"Audition failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.close()


if __name__ == "__main__":
    raise SystemExit(main())
