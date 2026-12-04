"""Read-only PortAudio output inventory and logical identity resolution.

This module deliberately does not open streams or change sounddevice defaults.
PortAudio device indices are runtime-only values and must not be persisted.
"""

from collections import Counter
from dataclasses import dataclass
import logging
from typing import Callable

import sounddevice as sd

logger = logging.getLogger("toroidamp.output_devices")


@dataclass(frozen=True)
class OutputDevice:
    """One output-capable PortAudio device; ``index`` is valid only this run."""

    index: int
    name: str
    host_api: str

    @property
    def identity(self) -> dict[str, str]:
        return {"name": self.name, "host_api": self.host_api}


def enumerate_output_devices(
    query_devices: Callable | None = None,
    query_hostapis: Callable | None = None,
) -> tuple[list[OutputDevice], str | None]:
    """Return output-capable devices and a non-fatal enumeration error, if any."""
    query_devices = query_devices or sd.query_devices
    query_hostapis = query_hostapis or sd.query_hostapis
    try:
        raw_devices = query_devices()
        host_apis = query_hostapis()
    except Exception as exc:
        logger.warning("Could not enumerate audio output devices: %s", exc)
        return [], str(exc)

    devices: list[OutputDevice] = []
    for index, raw in enumerate(raw_devices):
        try:
            if int(raw.get("max_output_channels", 0)) <= 0:
                continue
            name = str(raw.get("name", "")).strip()
            host_api_index = int(raw.get("hostapi", -1))
            host_api = "Unknown Host API"
            if 0 <= host_api_index < len(host_apis):
                host_api = str(host_apis[host_api_index].get("name", host_api)).strip() or host_api
            if not name:
                name = "Unnamed output device"
            devices.append(OutputDevice(index=index, name=name, host_api=host_api))
        except (AttributeError, TypeError, ValueError):
            logger.debug("Skipping malformed PortAudio device record at runtime index %s", index)

    return devices, None


def resolve_output_device(
    identity: dict[str, str] | None,
    devices: list[OutputDevice],
) -> tuple[OutputDevice | None, str | None]:
    """Resolve a saved name+Host API identity, rejecting missing or ambiguous matches."""
    if identity is None:
        return None, None
    if not isinstance(identity, dict):
        return None, "invalid"
    name = identity.get("name")
    host_api = identity.get("host_api")
    if not isinstance(name, str) or not isinstance(host_api, str):
        return None, "invalid"

    matches = [device for device in devices if device.name == name and device.host_api == host_api]
    if not matches:
        return None, "missing"
    if len(matches) > 1:
        return None, "ambiguous"
    return matches[0], None


def output_device_labels(devices: list[OutputDevice]) -> list[str]:
    """Build readable labels and visibly number duplicate logical identities."""
    totals = Counter((device.name, device.host_api) for device in devices)
    seen: Counter[tuple[str, str]] = Counter()
    labels: list[str] = []
    for device in devices:
        identity = (device.name, device.host_api)
        seen[identity] += 1
        label = f"{device.name} — {device.host_api}"
        if totals[identity] > 1:
            label += f" (duplicate {seen[identity]})"
        labels.append(label)
    return labels
