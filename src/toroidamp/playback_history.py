"""Transient history of tracks that successfully entered playback."""

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class PlaybackHistoryEntry:
    """A snapshot of the track identity shown for a successful play start."""

    title: str
    filepath: str


class PlaybackHistory:
    """Most recent successful starts, newest first, retained for this process only."""

    MAX_ENTRIES = 50

    def __init__(self) -> None:
        self._entries: deque[PlaybackHistoryEntry] = deque(maxlen=self.MAX_ENTRIES)

    @property
    def entries(self) -> tuple[PlaybackHistoryEntry, ...]:
        return tuple(self._entries)

    def record(self, filepath: str, title: str) -> None:
        self._entries.appendleft(PlaybackHistoryEntry(title=title, filepath=filepath))
