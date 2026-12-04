"""Logical identity and conservative resolution for RETINA MELT displays."""

from __future__ import annotations

from typing import Any, Iterable


IDENTITY_FIELDS = ("name", "manufacturer", "model", "serial_number")


def _read_screen_text(screen: Any, attribute: str) -> str:
    value = getattr(screen, attribute, "")
    try:
        value = value() if callable(value) else value
    except Exception:
        return ""
    return str(value or "").strip()


def screen_identity(screen: Any) -> dict[str, str] | None:
    """Return display metadata only; never use a transient Qt screen index."""
    identity = {
        "name": _read_screen_text(screen, "name"),
        "manufacturer": _read_screen_text(screen, "manufacturer"),
        "model": _read_screen_text(screen, "model"),
        "serial_number": _read_screen_text(screen, "serialNumber"),
    }
    return identity if any(identity.values()) else None


def screen_label(screen: Any) -> str:
    identity = screen_identity(screen) or {}
    name = identity.get("name") or "Display"
    details = [
        value
        for value in (identity.get("manufacturer"), identity.get("model"))
        if value and value.casefold() != name.casefold()
    ]
    if identity.get("serial_number"):
        details.append(f"S/N {identity['serial_number']}")
    return f"{name} — {' · '.join(details)}" if details else name


def _normalized(value: Any) -> str:
    return value.strip().casefold() if isinstance(value, str) else ""


def _matches_saved_identity(saved: dict[str, str], candidate: dict[str, str]) -> bool:
    saved_serial = _normalized(saved.get("serial_number"))
    if saved_serial:
        if _normalized(candidate.get("serial_number")) != saved_serial:
            return False
        # A serial number is the strongest available logical key. Retain the
        # make/model checks when saved so recycled or malformed serials fail safe.
        return all(
            not _normalized(saved.get(field))
            or _normalized(saved.get(field)) == _normalized(candidate.get(field))
            for field in ("manufacturer", "model")
        )

    # Without a serial number, require the full descriptive tuple. This is a
    # best-effort identity; duplicates deliberately resolve as ambiguous.
    return all(
        _normalized(saved.get(field)) == _normalized(candidate.get(field))
        for field in ("name", "manufacturer", "model")
    )


def resolve_retina_display(
    identity: dict[str, str] | None,
    screens: Iterable[Any],
    primary_screen: Any | None,
) -> tuple[Any | None, str | None]:
    """Resolve a saved display or return the valid primary fallback and reason."""
    screens = list(screens)
    fallback = primary_screen if any(primary_screen is screen for screen in screens) else None
    if fallback is None and screens:
        fallback = screens[0]

    if identity is None:
        return fallback, None

    matches = []
    for screen in screens:
        candidate = screen_identity(screen)
        if candidate is not None and _matches_saved_identity(identity, candidate):
            matches.append(screen)

    if len(matches) == 1:
        return matches[0], None
    return fallback, "ambiguous" if matches else "missing"
