"""Run ToroidAMP from source with the existing sleep timer fixed at 10 seconds.

This developer launcher is intentionally outside the application package and
the PyInstaller entry-point dependency graph. It changes only the duration
injected into WindowManager; SleepTimer and its normal expiry/Stop path remain
the production implementations.
"""

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = REPO_ROOT / "src"
sys.path.insert(0, str(SOURCE_ROOT))

from toroidamp import __main__ as application


def make_accelerated_window_manager(base_class):
    """Return a source-run controller that injects the fixed 10-second test."""

    class AcceleratedWindowManager(base_class):
        def __init__(self, *args, **kwargs):
            kwargs["sleep_timer_development_duration_override_seconds"] = 10
            super().__init__(*args, **kwargs)

    return AcceleratedWindowManager


def main() -> None:
    application.WindowManager = make_accelerated_window_manager(
        application.WindowManager
    )
    application.main()


if __name__ == "__main__":
    main()
