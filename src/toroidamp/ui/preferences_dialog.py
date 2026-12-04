"""Small reusable dialog for user preferences."""

from collections import Counter

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QLabel, QVBoxLayout

from ..audio.output_devices import (
    OutputDevice,
    enumerate_output_devices,
    output_device_labels,
    resolve_output_device,
)
from .theme import ThemeDefinition, ThemeManager, disconnect_theme_listener
from .retina_displays import resolve_retina_display, screen_identity, screen_label


class PreferencesDialog(QDialog):
    """Preferences surface containing only settings that are currently available."""

    sleep_timer_requested = Signal(bool, int)

    def __init__(
        self,
        play_welcome_announcement: bool = True,
        audio_output_device: dict[str, str] | None = None,
        parent=None,
        output_devices: list[OutputDevice] | None = None,
        inventory_error: str | None = None,
        retina_display: dict[str, str] | None = None,
        screens: list | None = None,
        display_inventory_error: str | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setWindowModality(Qt.NonModal)
        self.setMinimumWidth(330)

        self.play_welcome_checkbox = QCheckBox("Play welcome announcement")
        self.play_welcome_checkbox.setObjectName("playWelcomeAnnouncement")
        self.sleep_timer_checkbox = QCheckBox("Stop playback automatically")
        self.sleep_timer_checkbox.setObjectName("sleepTimerEnabled")
        self.sleep_timer_duration_combo = QComboBox()
        self.sleep_timer_duration_combo.setObjectName("sleepTimerDuration")
        for duration in (15, 30, 60, 90):
            self.sleep_timer_duration_combo.addItem(f"{duration} minutes", duration)
        self.sleep_timer_status = QLabel("No active sleep timer.")
        self.sleep_timer_status.setObjectName("sleepTimerStatus")
        self.sleep_timer_note = QLabel(
            "Session only. Changes apply immediately; choosing a new duration replaces the countdown."
        )
        self.sleep_timer_note.setObjectName("sleepTimerNote")
        self.sleep_timer_note.setWordWrap(True)
        self.sleep_timer_checkbox.toggled.connect(self._emit_sleep_timer_request)
        self.sleep_timer_duration_combo.currentIndexChanged.connect(
            self._on_sleep_timer_duration_changed
        )
        self.output_device_label = QLabel("Preferred output device")
        self.output_device_label.setObjectName("outputDeviceLabel")
        self.output_device_combo = QComboBox()
        self.output_device_combo.setObjectName("outputDeviceCombo")
        self.output_device_combo.activated.connect(self._on_output_device_activated)
        self.output_device_note = QLabel(
            "Output device will change when playback stops."
        )
        self.output_device_note.setObjectName("outputDevicePendingNote")
        self.output_device_note.setWordWrap(True)
        self.output_device_warning = QLabel()
        self.output_device_warning.setObjectName("outputDeviceWarning")
        self.output_device_warning.setWordWrap(True)
        self.output_device_status = QLabel()
        self.output_device_status.setObjectName("outputDeviceStatus")
        self.output_device_status.setWordWrap(True)
        self.retina_display_label = QLabel("RETINA MELT — Display")
        self.retina_display_label.setObjectName("retinaDisplayLabel")
        self.retina_display_combo = QComboBox()
        self.retina_display_combo.setObjectName("retinaDisplayCombo")
        self.retina_display_combo.activated.connect(self._on_retina_display_activated)
        self.retina_display_note = QLabel(
            "Applied on the next RETINA MELT entry. An active fullscreen window is not moved."
        )
        self.retina_display_note.setObjectName("retinaDisplayNote")
        self.retina_display_note.setWordWrap(True)
        self.retina_display_warning = QLabel()
        self.retina_display_warning.setObjectName("retinaDisplayWarning")
        self.retina_display_warning.setWordWrap(True)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.play_welcome_checkbox)
        layout.addWidget(self.sleep_timer_checkbox)
        layout.addWidget(self.sleep_timer_duration_combo)
        layout.addWidget(self.sleep_timer_status)
        layout.addWidget(self.sleep_timer_note)
        layout.addWidget(self.output_device_label)
        layout.addWidget(self.output_device_combo)
        layout.addWidget(self.output_device_note)
        layout.addWidget(self.output_device_status)
        layout.addWidget(self.output_device_warning)
        layout.addWidget(self.retina_display_label)
        layout.addWidget(self.retina_display_combo)
        layout.addWidget(self.retina_display_note)
        layout.addWidget(self.retina_display_warning)
        layout.addWidget(buttons)
        self.set_play_welcome_announcement(play_welcome_announcement)
        self._saved_output_device = dict(audio_output_device) if audio_output_device else None
        self._output_selection_activated = False
        self._inventory_error = inventory_error
        self.refresh_output_devices(audio_output_device, output_devices, inventory_error)
        self.update_output_route_status(None, False, None, None, False)
        self.refresh_retina_displays(retina_display, screens, display_inventory_error)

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

    def set_sleep_timer_status(
        self,
        active: bool,
        duration_minutes: int,
        remaining_seconds: int,
        expired: bool = False,
    ) -> None:
        """Reflect runtime timer state without issuing a new timer request."""
        check_blocker = QSignalBlocker(self.sleep_timer_checkbox)
        combo_blocker = QSignalBlocker(self.sleep_timer_duration_combo)
        self.sleep_timer_checkbox.setChecked(active)
        row = self.sleep_timer_duration_combo.findData(duration_minutes)
        self.sleep_timer_duration_combo.setCurrentIndex(max(0, row))
        del combo_blocker
        del check_blocker

        if expired:
            self.sleep_timer_status.setText("Timer expired.")
        elif active:
            minutes, seconds = divmod(max(0, remaining_seconds), 60)
            remaining = f"{minutes} min" if seconds == 0 else f"{minutes}:{seconds:02d} remaining"
            self.sleep_timer_status.setText(f"Stops in {remaining}.")
        else:
            self.sleep_timer_status.setText("No active sleep timer.")

    def _emit_sleep_timer_request(self, *_args) -> None:
        duration = self.sleep_timer_duration_combo.currentData()
        if duration is not None:
            self.sleep_timer_requested.emit(
                self.sleep_timer_checkbox.isChecked(), int(duration)
            )

    def _on_sleep_timer_duration_changed(self, _index: int) -> None:
        self._emit_sleep_timer_request()

    @property
    def audio_output_device_preference(self) -> dict[str, str] | None:
        """Return the deliberate choice, preserving unavailable saved identities until changed."""
        if self._output_selection_activated:
            identity = self.output_device_combo.currentData()
            return dict(identity) if isinstance(identity, dict) else None
        return dict(self._saved_output_device) if self._saved_output_device else None

    def refresh_output_devices(
        self,
        saved_identity: dict[str, str] | None = None,
        output_devices: list[OutputDevice] | None = None,
        inventory_error: str | None = None,
    ) -> None:
        """Refresh inventory when the dialog opens; this is a query only, not hotplug monitoring."""
        if output_devices is None and inventory_error is None:
            output_devices, inventory_error = enumerate_output_devices()
        output_devices = output_devices or []
        self._saved_output_device = dict(saved_identity) if saved_identity else None
        self._output_selection_activated = False
        self._inventory_error = inventory_error

        resolved, resolution_error = resolve_output_device(saved_identity, output_devices)
        self.output_device_combo.clear()
        self.output_device_combo.addItem("System Default", None)
        labels = output_device_labels(output_devices)
        for device, label in zip(output_devices, labels):
            self.output_device_combo.addItem(label, device.identity)

        if resolved is not None:
            for row, device in enumerate(output_devices, start=1):
                if device.index == resolved.index:
                    self.output_device_combo.setCurrentIndex(row)
                    break

        # Identical name+Host API rows cannot be persisted unambiguously.
        identity_totals = Counter((device.name, device.host_api) for device in output_devices)
        for row, (device, label) in enumerate(zip(output_devices, labels), start=1):
            if identity_totals[(device.name, device.host_api)] > 1:
                item = self.output_device_combo.model().item(row)
                if item is not None:
                    item.setEnabled(False)
                    item.setToolTip("Duplicate logical identity; cannot be resolved safely on startup.")

        if inventory_error:
            warning = f"Audio outputs could not be enumerated: {inventory_error}. Saved preference is preserved."
        elif resolution_error == "missing":
            warning = (
                f"Saved device not found: {saved_identity['name']} — {saved_identity['host_api']}. "
                "System Default is shown; the saved preference is preserved unless you choose another option."
            )
        elif resolution_error == "ambiguous":
            warning = (
                f"Saved device is ambiguous: {saved_identity['name']} — {saved_identity['host_api']}. "
                "System Default is shown; the saved preference is preserved unless you choose another option."
            )
        else:
            warning = ""
        self.output_device_warning.setText(warning)

    def _on_output_device_activated(self, _index: int) -> None:
        self._output_selection_activated = True
        if self._inventory_error is None:
            self.output_device_warning.clear()

    @property
    def retina_display_preference(self) -> dict[str, str] | None:
        """Preserve an unavailable saved target until the user chooses another row."""
        if self._retina_display_selection_activated:
            identity = self.retina_display_combo.currentData()
            return dict(identity) if isinstance(identity, dict) else None
        return dict(self._saved_retina_display) if self._saved_retina_display else None

    def refresh_retina_displays(
        self,
        saved_identity: dict[str, str] | None = None,
        screens: list | None = None,
        inventory_error: str | None = None,
    ) -> None:
        """Refresh monitor choices when Preferences opens; this is not hotplug polling."""
        if screens is None:
            screens = list(QGuiApplication.screens())
        else:
            screens = list(screens)
        primary = QGuiApplication.primaryScreen()
        self._saved_retina_display = dict(saved_identity) if saved_identity else None
        self._retina_display_selection_activated = False
        self.retina_display_combo.clear()
        self.retina_display_combo.addItem("System default", None)

        resolved, resolution_error = resolve_retina_display(
            saved_identity, screens, primary
        )
        for screen in screens:
            identity = screen_identity(screen)
            self.retina_display_combo.addItem(screen_label(screen), identity)
            row = self.retina_display_combo.count() - 1
            item = self.retina_display_combo.model().item(row)
            if identity is None:
                if item is not None:
                    item.setEnabled(False)
                    item.setToolTip("This display does not expose a usable logical identity.")
                continue
            _resolved, identity_error = resolve_retina_display(
                identity, screens, primary
            )
            if identity_error == "ambiguous" and item is not None:
                item.setEnabled(False)
                item.setToolTip("Duplicate display identity; it cannot be selected safely.")
            if screen is resolved and resolution_error is None:
                self.retina_display_combo.setCurrentIndex(row)

        if inventory_error:
            warning = f"Displays could not be enumerated: {inventory_error}. Saved preference is preserved."
        elif resolution_error == "missing":
            warning = "Saved display was not found. System default is effective; the saved preference is preserved."
        elif resolution_error == "ambiguous":
            warning = "Saved display identity is ambiguous. System default is effective; the saved preference is preserved."
        else:
            warning = ""
        self.retina_display_warning.setText(warning)

    def _on_retina_display_activated(self, _index: int) -> None:
        self._retina_display_selection_activated = True
        self.retina_display_warning.clear()

    def update_output_route_status(
        self,
        active_identity: dict[str, str] | None,
        change_pending: bool,
        fallback_reason: str | None,
        route_error: str | None,
        stream_active: bool,
    ) -> None:
        """Show requested and effective runtime routes independently."""
        requested = self.audio_output_device_preference
        requested_label = (
            f"{requested['name']} — {requested['host_api']}" if requested else "System Default"
        )
        active_label = (
            f"{active_identity['name']} — {active_identity['host_api']}"
            if active_identity else "System Default"
        )
        if change_pending:
            self.output_device_note.setText("Output device will change when playback stops.")
        else:
            self.output_device_note.setText("Output device selection is applied when an audio stream opens.")
        if stream_active:
            status = f"Requested: {requested_label}. Active: {active_label}."
        else:
            status = f"Requested: {requested_label}. Effective route will be resolved when the next audio stream opens."
        if stream_active and fallback_reason:
            status += f" Using System Default because {fallback_reason}."
        if route_error:
            status += f" Audio output could not be opened: {route_error}"
        self.output_device_status.setText(status)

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
            QLabel {{ color: {palette.text_secondary}; }}
            QLabel#outputDevicePendingNote {{ color: {palette.text_muted}; }}
            QLabel#outputDeviceStatus {{ color: {palette.text_secondary}; }}
            QLabel#outputDeviceWarning {{ color: {palette.warning}; }}
            QLabel#sleepTimerNote {{ color: {palette.text_muted}; }}
            QLabel#sleepTimerStatus {{ color: {palette.text_secondary}; }}
            QLabel#retinaDisplayNote {{ color: {palette.text_muted}; }}
            QLabel#retinaDisplayWarning {{ color: {palette.warning}; }}
            QComboBox {{
                color: {palette.text_primary};
                background-color: {palette.bg_control};
                border: 1px solid {palette.border_control};
                padding: 5px;
            }}
            QComboBox QAbstractItemView {{
                color: {palette.text_primary};
                background-color: {palette.bg_surface};
                selection-background-color: {palette.bg_surface_alt};
                selection-color: {palette.primary};
                border: 1px solid {palette.primary};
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
