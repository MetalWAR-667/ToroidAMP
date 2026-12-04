"""Monotonic, UI-thread sleep timer driven by a parent-owned Qt timer."""

import math
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal


class SleepTimer(QObject):
    """One replaceable, non-persistent sleep deadline for the current process."""

    DURATIONS_MINUTES = (15, 30, 60, 90)

    remaining_changed = Signal(int)
    expired = Signal()

    def __init__(
        self,
        parent=None,
        clock: Callable[[], float] | None = None,
        development_duration_override_seconds: int | None = None,
    ):
        super().__init__(parent)
        if development_duration_override_seconds not in (None, 10):
            raise ValueError("The development sleep timer override must be exactly 10 seconds")
        self._clock = clock or time.monotonic
        self._development_duration_override_seconds = development_duration_override_seconds
        self._deadline: float | None = None
        self._duration_minutes: int | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._check_deadline)

    @property
    def is_active(self) -> bool:
        return self._deadline is not None

    @property
    def duration_minutes(self) -> int | None:
        return self._duration_minutes

    @property
    def remaining_seconds(self) -> int:
        if self._deadline is None:
            return 0
        return max(0, math.ceil(self._deadline - self._clock()))

    def start(self, duration_minutes: int) -> None:
        if duration_minutes not in self.DURATIONS_MINUTES:
            raise ValueError(f"Unsupported sleep timer duration: {duration_minutes}")
        self._duration_minutes = duration_minutes
        duration_seconds = self._development_duration_override_seconds or duration_minutes * 60
        self._deadline = self._clock() + duration_seconds
        self._timer.start()
        self.remaining_changed.emit(self.remaining_seconds)

    def cancel(self) -> bool:
        was_active = self.is_active
        self._timer.stop()
        self._deadline = None
        self._duration_minutes = None
        if was_active:
            self.remaining_changed.emit(0)
        return was_active

    def _check_deadline(self) -> None:
        if self._deadline is None:
            return
        remaining = self.remaining_seconds
        if remaining <= 0:
            self._timer.stop()
            self._deadline = None
            self._duration_minutes = None
            self.remaining_changed.emit(0)
            self.expired.emit()
            return
        self.remaining_changed.emit(remaining)
