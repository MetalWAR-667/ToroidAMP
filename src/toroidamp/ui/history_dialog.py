"""Read-only view of the current session's recent playback history."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QListWidget, QListWidgetItem, QVBoxLayout

from ..playback_history import PlaybackHistoryEntry
from .theme import ThemeDefinition, ThemeManager, disconnect_theme_listener


class PlaybackHistoryDialog(QDialog):
    """Non-modal, read-only snapshot of recent tracks played this session."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Playback History")
        self.setWindowModality(Qt.NonModal)
        self.resize(720, 380)
        self.setMinimumSize(420, 240)

        self.summary_label = QLabel("Recent tracks, newest first (up to 50).")
        self.list_widget = QListWidget()
        self.list_widget.setSelectionMode(QListWidget.NoSelection)
        self.empty_label = QLabel("No tracks played this session.")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.hide()

        layout = QVBoxLayout(self)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.list_widget, 1)
        layout.addWidget(self.empty_label, 1)

        theme_manager = ThemeManager.get_instance()
        apply_theme_slot = self.apply_theme
        theme_manager.theme_changed.connect(apply_theme_slot)
        self.destroyed.connect(
            lambda: disconnect_theme_listener(theme_manager.theme_changed, apply_theme_slot)
        )
        self.apply_theme(theme_manager.current_theme)

    def set_entries(self, entries: tuple[PlaybackHistoryEntry, ...]) -> None:
        self.list_widget.clear()
        for index, entry in enumerate(entries, start=1):
            # The ordinal keeps repeated plays distinct; full paths disambiguate
            # files whose displayed song titles are the same.
            item = QListWidgetItem(f"{index:02d}. {entry.title} — {entry.filepath}")
            item.setToolTip(entry.filepath)
            self.list_widget.addItem(item)
        has_entries = bool(entries)
        self.list_widget.setVisible(has_entries)
        self.empty_label.setVisible(not has_entries)

    def apply_theme(self, theme: ThemeDefinition) -> None:
        palette = theme.palette
        mono_font = f"'{theme.typography.monospace_family}', monospace"
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {palette.bg_surface};
                color: {palette.text_primary};
                border: 1px solid {palette.primary};
            }}
            QLabel {{ color: {palette.text_secondary}; }}
            QListWidget {{
                background-color: {palette.bg_control};
                color: {palette.text_primary};
                border: 1px solid {palette.border_control};
                font-family: {mono_font};
                padding: 4px;
            }}
            QListWidget::item {{ padding: 6px; }}
        """)
