"""
ToroidAMP - Branding Asset Resolution

Single resolution point for the official application icon (the red/white
checkerboard toroid). Never depends on the current working directory.

Missing branding must never prevent startup: every accessor here returns a
safe fallback (None) and logs a warning rather than raising. Callers decide
what to do without an icon — the application always keeps running.
"""

import ctypes
import logging
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtGui import QIcon

from .resources import resolve_package_asset

logger = logging.getLogger("toroidamp.branding")

_ICON_RELATIVE = Path("assets") / "branding" / "toroidamp_icon.png"
_ICO_RELATIVE = Path("assets") / "branding" / "toroidamp.ico"


def resolve_branding_icon_path() -> Optional[Path]:
    """
    Resolves the official branding master PNG, packaging-safe:

    1. Inside the `toroidamp` package itself (`assets/branding/toroidamp_icon.png`
       relative to the package) via the shared `resolve_package_asset()`
       resolver (RC-069-002) — works identically for an editable dev
       install and a real installed wheel/sdist that ships the asset as
       package data (see pyproject.toml `[tool.setuptools.package-data]`) —
       no filesystem layout assumptions either way.
    2. Falls back to the repo-root checkout location — deliberately a
       SEPARATE concept from `resolve_package_asset()`'s own internal
       fallback: this is the human-facing, full-resolution "authoritative
       master" mirror that lives outside the package entirely
       (`<repo_root>/assets/branding/`, regenerated into the package copy
       by `tools/generate_ico.py`), for a development tree where the
       package-internal copy hasn't been synced yet.

    Returns None (never raises) if neither resolves.
    """
    candidate = resolve_package_asset(_ICON_RELATIVE)
    if candidate is not None:
        return candidate

    try:
        checkout_root = Path(__file__).resolve().parents[2]
        candidate = checkout_root / _ICON_RELATIVE
        if candidate.is_file():
            return candidate
    except Exception:
        pass

    return None


def resolve_branding_ico_path() -> Optional[Path]:
    """Resolves the multi-resolution Windows .ico branding file (packaging-safe)."""
    candidate = resolve_package_asset(_ICO_RELATIVE)
    if candidate is not None:
        return candidate

    try:
        checkout_root = Path(__file__).resolve().parents[2]
        candidate = checkout_root / _ICO_RELATIVE
        if candidate.is_file():
            return candidate
    except Exception:
        pass

    return None


_CACHED_HICONS: tuple[int, int] | None = None


def apply_windows_app_user_model_id(app_id: str = "ToroidAMP.Player.1") -> bool:
    """Sets an explicit Windows AppUserModelID when running from python.exe (unfrozen)."""
    if sys.platform != "win32":
        return False
    # Frozen ToroidAMP.exe already carries its own PE executable identity & RT_GROUP_ICON;
    # overriding AppUserModelID without a registered Start Menu shortcut can confuse Windows 11's taskbar.
    if getattr(sys, "frozen", False):
        return False
    try:
        shell32 = ctypes.windll.shell32
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = (ctypes.c_wchar_p,)
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
        return shell32.SetCurrentProcessExplicitAppUserModelID(app_id) == 0
    except Exception:
        return False


def _load_windows_hicons() -> tuple[int, int]:
    """Loads and caches (hicon_big, hicon_small) from toroidamp.ico or frozen exe PE resources."""
    global _CACHED_HICONS
    if _CACHED_HICONS is not None:
        return _CACHED_HICONS

    from ctypes import wintypes

    user32 = ctypes.windll.user32
    IMAGE_ICON = 1
    LR_LOADFROMFILE = 0x0010
    SM_CXICON = 11
    SM_CYICON = 12
    SM_CXSMICON = 49
    SM_CYSMICON = 50

    user32.LoadImageW.argtypes = (
        wintypes.HINSTANCE,
        wintypes.LPCWSTR,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    )
    user32.LoadImageW.restype = wintypes.HANDLE

    h_big = 0
    h_small = 0
    ico_path = resolve_branding_ico_path()
    if ico_path is not None:
        big_w = user32.GetSystemMetrics(SM_CXICON) or 32
        big_h = user32.GetSystemMetrics(SM_CYICON) or 32
        small_w = user32.GetSystemMetrics(SM_CXSMICON) or 16
        small_h = user32.GetSystemMetrics(SM_CYSMICON) or 16
        h_big = int(user32.LoadImageW(None, str(ico_path), IMAGE_ICON, big_w, big_h, LR_LOADFROMFILE) or 0)
        h_small = int(user32.LoadImageW(None, str(ico_path), IMAGE_ICON, small_w, small_h, LR_LOADFROMFILE) or 0)

    # Fallback: extract directly from the frozen ToroidAMP.exe PE RT_GROUP_ICON resource
    if (not h_big or not h_small) and getattr(sys, "frozen", False):
        shell32 = ctypes.windll.shell32
        shell32.ExtractIconExW.argtypes = (
            wintypes.LPCWSTR,
            ctypes.c_int,
            ctypes.POINTER(wintypes.HICON),
            ctypes.POINTER(wintypes.HICON),
            wintypes.UINT,
        )
        shell32.ExtractIconExW.restype = wintypes.UINT
        pe_big = wintypes.HICON()
        pe_small = wintypes.HICON()
        if shell32.ExtractIconExW(sys.executable, 0, ctypes.byref(pe_big), ctypes.byref(pe_small), 1):
            if not h_big and pe_big.value:
                h_big = int(pe_big.value)
            if not h_small and pe_small.value:
                h_small = int(pe_small.value)

    if h_big or h_small:
        _CACHED_HICONS = (h_big, h_small)
    return (h_big, h_small)


def apply_windows_taskbar_icon(hwnd: int) -> bool:
    """
    Applies toroidamp.ico directly to a Win32 HWND via 64-bit-safe WM_SETICON & SetClassLongPtrW.
    Safe to call again whenever Qt recreates a window's native HWND (e.g. after setWindowFlag).
    """
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        from ctypes import wintypes

        hicon_big, hicon_small = _load_windows_hicons()
        if not hicon_big and not hicon_small:
            return False

        user32 = ctypes.windll.user32
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1
        GCLP_HICON = -14
        GCLP_HICONSM = -34

        user32.SendMessageW.argtypes = (
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )
        user32.SendMessageW.restype = ctypes.c_ssize_t

        set_class_long = getattr(user32, "SetClassLongPtrW", user32.SetClassLongW)
        set_class_long.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
        set_class_long.restype = ctypes.c_ssize_t

        applied = False
        if hicon_big:
            user32.SendMessageW(int(hwnd), WM_SETICON, ICON_BIG, hicon_big)
            set_class_long(int(hwnd), GCLP_HICON, hicon_big)
            applied = True
        if hicon_small:
            user32.SendMessageW(int(hwnd), WM_SETICON, ICON_SMALL, hicon_small)
            set_class_long(int(hwnd), GCLP_HICONSM, hicon_small)
            applied = True
        return applied
    except Exception as exc:
        logger.warning("Failed to apply native Windows taskbar icon: %s", exc)
        return False


def resolve_branding_icon() -> Optional[QIcon]:
    """Returns the official QIcon, or None (with a logged warning) if unavailable."""
    path = resolve_branding_icon_path()
    if path is None:
        logger.warning(
            "ToroidAMP branding icon not found (expected 'assets/branding/toroidamp_icon.png' "
            "inside the installed package or the repo checkout). Continuing without an "
            "official application icon."
        )
        return None

    icon = QIcon()
    if sys.platform == "win32":
        ico_path = resolve_branding_ico_path()
        if ico_path is not None:
            icon.addFile(str(ico_path))
    icon.addFile(str(path))
    if icon.isNull():
        logger.warning(f"ToroidAMP branding icon at '{path}' could not be loaded as a valid image.")
        return None

    return icon
