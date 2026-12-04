"""Small reusable dialog for user preferences."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QVBoxLayout

from .theme import ThemeDefinition, ThemeManager, disconnect_theme_listener


class PreferencesDialog(QDialog):
    """Preferences surface containing only settings that are currently available."""

    def __init__(self, play_welcome_announcement: bool = True, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setWindowModality(Qt.NonModal)
        self.setMinimumWidth(330)

        self.play_welcome_checkbox = QCheckBox("Play welcome announcement")
        self.play_welcome_checkbox.setObjectName("playWelcomeAnnouncement")

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.play_welcome_checkbox)
        layout.addWidget(buttons)
        self.set_play_welcome_announcement(play_welcome_announcement)

        theme_manager = ThemeManager.get_instance()
        apply_theme_slot = self.apply_theme
        theme_manager.theme_changed.connect(apply_theme_slot)
        self.destroyed.connect(
            lambda: disconnect_theme_listener(theme_manager.theme_changed, apply_theme_slot)
        )
        self.apply_theme(theme_manager.current_theme)

    @property
    def play_welcome_announcement(self) -> bool:
        return self.play_welcome_checkbox.isChecked()

    def set_play_welcome_announcement(self, enabled: bool) -> None:
        self.play_welcome_checkbox.setChecked(bool(enabled))

    def apply_theme(self, theme: ThemeDefinition) -> None:
        palette = theme.palette
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {palette.bg_surface};
                color: {palette.text_primary};
                border: 1px solid {palette.primary};
            }}
            QCheckBox {{ color: {palette.text_primary}; spacing: 8px; padding: 8px; }}
            QCheckBox::indicator {{
                width: 16px; height: 16px;
                border: 1px solid {palette.border_control};
                background-color: {palette.bg_control};
            }}
            QCheckBox::indicator:checked {{
                background-color: {palette.primary};
                border-color: {palette.primary};
            }}
            QPushButton {{
                color: {palette.text_primary};
                background-color: {palette.bg_control};
                border: 1px solid {palette.border_control};
                padding: 5px 14px;
            }}
            QPushButton:hover {{
                color: {palette.primary};
                border-color: {palette.primary};
            }}
        """)
