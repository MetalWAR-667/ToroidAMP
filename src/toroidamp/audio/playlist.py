"""
ToroidAMP - Playlist Data Model and Management Subsystem
Supports track queuing, reordering, progression, shuffle, repeat, and M3U/M3U8 load/save.
"""

from collections import deque
from dataclasses import dataclass
import os
import random
from typing import Optional


@dataclass
class PlaylistItem:
    """Represents a single track entry in the current playlist queue."""
    filepath: str
    title: str
    duration: float = 0.0 # seconds (0.0 if unknown)

    @property
    def display_duration(self) -> str:
        if self.duration <= 0.0:
            return "--:--"
        mins = int(self.duration // 60)
        secs = int(self.duration % 60)
        return f"{mins:02d}:{secs:02d}"


SUPPORTED_AUDIO_EXTENSIONS = {".mp3", ".ogg", ".wav", ".flac", ".mod", ".xm", ".it", ".s3m"}


def collect_audio_files(paths: list[str], supported_extensions: set[str] | None = None) -> list[str]:
    """
    Deterministically resolves a list of file and directory paths into a flat list
    of supported audio file paths. Directories are traversed recursively in sorted order.
    Unsupported extensions or unreadable paths are ignored safely.
    """
    if supported_extensions is None:
        supported_extensions = SUPPORTED_AUDIO_EXTENSIONS

    collected: list[str] = []
    for raw_path in paths:
        if not raw_path:
            continue
        norm_path = os.path.normpath(raw_path)
        if not os.path.exists(norm_path):
            continue
        if os.path.isdir(norm_path):
            for root, dirs, files in os.walk(norm_path, topdown=True):
                dirs.sort()
                files.sort()
                for f in files:
                    ext = os.path.splitext(f)[1].lower()
                    if ext in supported_extensions:
                        collected.append(os.path.normpath(os.path.join(root, f)))
        elif os.path.isfile(norm_path):
            ext = os.path.splitext(norm_path)[1].lower()
            if ext in supported_extensions:
                collected.append(norm_path)
    return collected



class PlaylistManager:
    """
    Manages the current session playlist queue independent of decoders or playback state.
    """

    def __init__(self):
        self._items: list[PlaylistItem] = []
        self._current_index: int = -1
        self._shuffle: bool = False
        self._repeat: bool = False # Repeat all
        self._shuffle_order: list[int] = []
        # Runtime-only requests hold entry references so reorder and duplicate
        # file paths cannot redirect a request to a different playlist row.
        self._play_next_queue: deque[PlaylistItem] = deque()

    @property
    def items(self) -> list[PlaylistItem]:
        return list(self._items)

    @property
    def current_index(self) -> int:
        return self._current_index

    @current_index.setter
    def current_index(self, index: int) -> None:
        if 0 <= index < len(self._items):
            self._current_index = index
        elif index == -1 or len(self._items) == 0:
            self._current_index = -1


    @property
    def current_item(self) -> Optional[PlaylistItem]:
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index]
        return None

    @property
    def shuffle(self) -> bool:
        return self._shuffle

    @shuffle.setter
    def shuffle(self, enabled: bool) -> None:
        self._shuffle = enabled
        self._rebuild_shuffle_order()

    @property
    def repeat(self) -> bool:
        return self._repeat

    @repeat.setter
    def repeat(self, enabled: bool) -> None:
        self._repeat = enabled

    def __len__(self) -> int:
        return len(self._items)

    def _rebuild_shuffle_order(self) -> None:
        self._shuffle_order = list(range(len(self._items)))
        if self._shuffle:
            random.shuffle(self._shuffle_order)

    @property
    def play_next_queue_count(self) -> int:
        """Number of still-valid, pending Play Next requests."""
        return len(self._play_next_queue)

    def queue_play_next(self, canonical_index: int) -> bool:
        """Append a runtime-only request for the entry at a canonical index."""
        if not 0 <= canonical_index < len(self._items):
            return False
        self._play_next_queue.append(self._items[canonical_index])
        return True

    def get_next_playback_index(self) -> tuple[Optional[int], bool]:
        """Consume the FIFO Play Next head, then fall back to normal navigation.

        The boolean reports whether the returned target came from the queue;
        EOF handling uses it to distinguish an explicit repeat of the current
        entry from ordinary repeat/navigation behavior.
        """
        while self._play_next_queue:
            requested_item = self._play_next_queue.popleft()
            for index, item in enumerate(self._items):
                if item is requested_item:
                    return index, True
        return self.get_next_index(), False

    def _discard_removed_play_next_items(self) -> None:
        current_ids = {id(item) for item in self._items}
        self._play_next_queue = deque(
            item for item in self._play_next_queue if id(item) in current_ids
        )

    def get_initial_playback_index(self) -> Optional[int]:
        """
        Resolves the index that initial playback should start from.

        Shuffle OFF: the first canonical playlist item.
        Shuffle ON: the first item in the active shuffle order.

        Returns None for an empty playlist. This is a read-only query:
        it never rebuilds the shuffle order, so resolving the start of
        playback cannot reshuffle a sequence the user is already
        navigating.
        """
        if not self._items:
            return None
        if self._shuffle and len(self._shuffle_order) == len(self._items):
            return self._shuffle_order[0]
        return 0

    def sanitize(self) -> list[str]:
        """
        Validates all current entries in the playlist.
        Removes any files that no longer exist on disk.
        Returns the list of removed dead filepaths.
        """
        valid_items = []
        removed_paths = []
        for item in self._items:
            if os.path.isfile(item.filepath):
                valid_items.append(item)
            else:
                removed_paths.append(item.filepath)

        self._items = valid_items
        self._discard_removed_play_next_items()
        if len(self._items) == 0:
            self._current_index = -1
        elif self._current_index >= len(self._items):
            self._current_index = 0

        self._rebuild_shuffle_order()
        return removed_paths

    def add_file(self, filepath: str, title: str | None = None, duration: float = 0.0) -> PlaylistItem:

        """Adds a single track to the playlist."""
        norm_path = os.path.abspath(filepath)
        if not title:
            title = os.path.splitext(os.path.basename(filepath))[0]
        item = PlaylistItem(filepath=norm_path, title=title, duration=duration)
        self._items.append(item)
        self._rebuild_shuffle_order()
        if self._current_index == -1:
            self._current_index = 0
        return item

    def add_files(self, filepaths: list[str]) -> list[PlaylistItem]:
        """Adds multiple tracks to the playlist."""
        added = []
        for fp in filepaths:
            if os.path.isfile(fp):
                added.append(self.add_file(fp))
        return added

    def remove_at(self, index: int) -> None:
        """Removes an item at the specified index."""
        if 0 <= index < len(self._items):
            del self._items[index]
            self._discard_removed_play_next_items()
            if len(self._items) == 0:
                self._current_index = -1
            elif self._current_index >= len(self._items):
                self._current_index = len(self._items) - 1
            elif index < self._current_index:
                self._current_index -= 1
            self._rebuild_shuffle_order()

    def clear(self) -> None:
        """Clears all entries from the playlist."""
        self._items.clear()
        self._current_index = -1
        self._shuffle_order.clear()
        self._play_next_queue.clear()

    def move_item(self, from_index: int, to_index: int) -> None:
        """Reorders an item from from_index to to_index."""
        if 0 <= from_index < len(self._items) and 0 <= to_index < len(self._items):
            item = self._items.pop(from_index)
            self._items.insert(to_index, item)
            if self._current_index == from_index:
                self._current_index = to_index
            elif from_index < self._current_index <= to_index:
                self._current_index -= 1
            elif to_index <= self._current_index < from_index:
                self._current_index += 1
            self._rebuild_shuffle_order()

    def get_next_index(self) -> Optional[int]:
        """Calculates the next track index taking into account shuffle and repeat."""
        if len(self._items) == 0:
            return None

        # No track selected yet (startup / fresh queue): Next begins at the
        # same place initial Play does, honoring shuffle.
        if self._current_index == -1:
            return self.get_initial_playback_index()

        if self._shuffle and len(self._shuffle_order) == len(self._items):
            try:
                curr_pos = self._shuffle_order.index(self._current_index)
                if curr_pos + 1 < len(self._shuffle_order):
                    return self._shuffle_order[curr_pos + 1]
                elif self._repeat:
                    return self._shuffle_order[0]
                else:
                    return None
            except ValueError:
                return 0

        # Normal sequential progression
        next_idx = self._current_index + 1
        if next_idx < len(self._items):
            return next_idx
        elif self._repeat:
            return 0
        return None

    def get_previous_index(self) -> Optional[int]:
        """Calculates the previous track index."""
        if len(self._items) == 0:
            return None

        # No track selected yet (startup / fresh queue): Previous begins at
        # the same place initial Play does, honoring shuffle.
        if self._current_index == -1:
            return self.get_initial_playback_index()

        if self._shuffle and len(self._shuffle_order) == len(self._items):
            try:
                curr_pos = self._shuffle_order.index(self._current_index)
                if curr_pos > 0:
                    return self._shuffle_order[curr_pos - 1]
                elif self._repeat:
                    return self._shuffle_order[-1]
                else:
                    return self._shuffle_order[0]
            except ValueError:
                return 0

        prev_idx = self._current_index - 1
        if prev_idx >= 0:
            return prev_idx
        elif self._repeat:
            return len(self._items) - 1
        return 0

    def load_m3u(self, m3u_path: str) -> list[PlaylistItem]:
        """Parses an M3U or M3U8 playlist file and appends items."""
        if not os.path.exists(m3u_path):
            raise FileNotFoundError(f"Playlist file not found: {m3u_path}")

        base_dir = os.path.dirname(os.path.abspath(m3u_path))
        loaded_items = []

        with open(m3u_path, "r", encoding="utf-8", errors="ignore") as f:
            pending_title = None
            pending_duration = 0.0

            for line in f:
                line = line.strip()
                if not line:
                    continue

                if line.startswith("#EXTINF:"):
                    # Format: #EXTINF:seconds,Title
                    info = line[8:]
                    parts = info.split(",", 1)
                    try:
                        pending_duration = float(parts[0].strip())
                    except ValueError:
                        pending_duration = 0.0
                    if len(parts) > 1:
                        pending_title = parts[1].strip()
                elif not line.startswith("#"):
                    # File path (relative or absolute)
                    resolved_path = line if os.path.isabs(line) else os.path.normpath(os.path.join(base_dir, line))
                    if os.path.exists(resolved_path):
                        item = self.add_file(resolved_path, title=pending_title, duration=pending_duration)
                        loaded_items.append(item)
                    pending_title = None
                    pending_duration = 0.0

        return loaded_items

    def save_m3u(self, m3u_path: str) -> None:
        """Saves current playlist items as standard extended M3U8 format."""
        with open(m3u_path, "w", encoding="utf-8") as f:
            f.write("#EXTM3U\n")
            for item in self._items:
                dur_int = int(item.duration)
                f.write(f"#EXTINF:{dur_int},{item.title}\n")
                f.write(f"{item.filepath}\n")
