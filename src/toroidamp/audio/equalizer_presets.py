"""Conservative starter presets for the optional ten-band equalizer.

These are product starting points only. Their curves and recommended preamps
remain subject to listening evaluation; they are not mastering references.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

CUSTOM_PRESET_ID = "custom"
EQUALIZER_BAND_COUNT = 10


@dataclass(frozen=True, slots=True)
class EqualizerPreset:
    preset_id: str
    name: str
    band_gains_db: tuple[float, ...]
    preamp_db: float


EQUALIZER_PRESETS: dict[str, EqualizerPreset] = {
    preset.preset_id: preset
    for preset in (
        EqualizerPreset("flat", "Flat", (0.0,) * 10, 0.0),
        EqualizerPreset("rock", "Rock", (-2.0, -1.0, 2.0, 3.0, 1.0, -1.0, 1.0, 2.0, 3.0, 2.0), -3.0),
        EqualizerPreset("electronic", "Electronic", (3.0, 2.0, 0.0, -2.0, -1.0, 1.0, 2.0, 1.0, -1.0, 1.0), -2.0),
        EqualizerPreset("vocal", "Vocal", (-2.0, -1.0, 0.0, 2.0, 3.0, 2.0, 0.0, -1.0, 1.0, 2.0), -2.0),
        EqualizerPreset("bass_boost", "Bass Boost", (4.0, 3.0, 2.0, 0.0, -1.0, -1.0, 0.0, 0.0, 1.0, 0.0), -3.0),
    )
}

VALID_PRESET_IDS = frozenset((*EQUALIZER_PRESETS, CUSTOM_PRESET_ID))


def identify_preset(band_gains_db: Iterable[float], preamp_db: float) -> str:
    """Return a named preset only when its curve and preamp both match."""
    gains = tuple(float(value) for value in band_gains_db)
    preamp = float(preamp_db)
    if len(gains) != EQUALIZER_BAND_COUNT or not math.isfinite(preamp):
        return CUSTOM_PRESET_ID
    for preset in EQUALIZER_PRESETS.values():
        if (
            all(math.isclose(a, b, rel_tol=0.0, abs_tol=1e-6) for a, b in zip(gains, preset.band_gains_db))
            and math.isclose(preamp, preset.preamp_db, rel_tol=0.0, abs_tol=1e-6)
        ):
            return preset.preset_id
    return CUSTOM_PRESET_ID
