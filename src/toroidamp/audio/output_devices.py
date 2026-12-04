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
    max_output_channels: int = 2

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
            devices.append(OutputDevice(
                index=index,
                name=name,
                host_api=host_api,
                max_output_channels=int(raw.get("max_output_channels", 0)),
            ))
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


@dataclass(frozen=True)
class OutputRoute:
    """Effective runtime route for the fixed PlayerEngine output format."""

    device_index: int | None
    device_identity: dict[str, str] | None
    fallback_reason: str | None = None
    error: str | None = None


def resolve_output_route(
    identity: dict[str, str] | None,
    devices: list[OutputDevice],
    check_output_settings: Callable | None = None,
    *,
    channels: int = 2,
    dtype: str = "float32",
    samplerate: int = 44100,
) -> OutputRoute:
    """Resolve and validate a requested route; use System Default on any mismatch."""
    if check_output_settings is None:
        check_output_settings = sd.check_output_settings

    def compatible(device_index: int | None) -> tuple[bool, str | None]:
        if device_index is not None:
            device = next((entry for entry in devices if entry.index == device_index), None)
            if device is None or device.max_output_channels < channels:
                return False, f"requires at least {channels} output channels"
        try:
            check_output_settings(
                device=device_index,
                channels=channels,
                dtype=dtype,
                samplerate=samplerate,
            )
            return True, None
        except Exception as exc:
            return False, str(exc)

    requested, resolution_issue = resolve_output_device(identity, devices)
    if identity is None:
        # Preserve the existing Linux PipeWire preference when that endpoint
        # is present; Windows and other backends continue using PortAudio's
        # true System Default (`None`).
        pipewire = [device for device in devices if device.name.casefold() == "pipewire"]
        requested = pipewire[0] if len(pipewire) == 1 else None
        resolution_issue = None

    if requested is not None:
        ok, reason = compatible(requested.index)
        if ok:
            return OutputRoute(requested.index, requested.identity)
        fallback_reason = (
            f"saved device is incompatible: {reason}" if identity is not None
            else f"PipeWire endpoint is incompatible: {reason}"
        )
    elif identity is not None:
        fallback_reason = f"saved device could not be resolved: {resolution_issue}"
    else:
        fallback_reason = None

    ok, reason = compatible(None)
    if not ok:
        detail = f"System Default is incompatible: {reason}"
        if fallback_reason:
            detail = f"{fallback_reason}; {detail}"
        return OutputRoute(None, None, fallback_reason, detail)
    return OutputRoute(None, None, fallback_reason)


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
