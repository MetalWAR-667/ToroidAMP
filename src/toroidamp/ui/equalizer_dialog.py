"""Independent, non-modal module controls for the DSP-002 ten-band equalizer."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication, QHideEvent, QMoveEvent, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..audio.equalizer import BAND_FREQUENCIES_HZ, EqualizerSettings
from ..audio.equalizer_presets import (
    CUSTOM_PRESET_ID,
    EQUALIZER_PRESETS,
    identify_preset,
)
from .modules.base import ModuleShell
from .theme import ThemeDefinition


_FREQUENCY_LABELS = ("31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k")


class EqualizerDialog(ModuleShell):
    """Reusable floating EQ module matching // MODULE: PLAYLIST visual chrome."""

    DEFAULT_SIZE = QSize(560, 372)
    MIN_SIZE = QSize(460, 325)

    settings_changed = Signal(object, str)
    reset_requested = Signal()
    visibility_changed = Signal(bool)

    def __init__(
        self,
        settings: EqualizerSettings,
        preset_id: str,
        parent=None,
    ):
        super().__init__("// MODULE: EQUALIZER", parent=parent, embedded=False)
        self.setObjectName("equalizerDialog")
        self.setWindowTitle("ToroidAMP — Equalizer")
        self.setWindowModality(Qt.NonModal)
        self.setAttribute(Qt.WA_DeleteOnClose, False)

        self._settings = settings
        self._preset_id = identify_preset(settings.band_gains_db, settings.preamp_db)
        if self._preset_id == CUSTOM_PRESET_ID:
            preset_id = CUSTOM_PRESET_ID
        elif preset_id != self._preset_id:
            preset_id = self._preset_id
        self._preset_id = preset_id
        self._clamping_geometry = False
        self._band_sliders: list[QSlider] = []
        self._band_value_labels: list[QLabel] = []

        self.content_container = QWidget(self)
        self.content_container.setObjectName("equalizerContent")
        layout = QVBoxLayout(self.content_container)
        layout.setContentsMargins(10, 6, 10, 8)
        layout.setSpacing(8)

        # Top strip: Preset selector + Bypass toggle
        options_row = QHBoxLayout()
        options_row.setSpacing(8)
        self.preset_label = QLabel("PRESET", self.content_container)
        self.preset_label.setObjectName("equalizerSectionLabel")
        self.preset_combo = QComboBox(self.content_container)
        self.preset_combo.setObjectName("equalizerPreset")
        for preset in EQUALIZER_PRESETS.values():
            self.preset_combo.addItem(preset.name, preset.preset_id)
        self.preset_combo.addItem("Custom", CUSTOM_PRESET_ID)
        custom_row = self.preset_combo.count() - 1
        custom_item = self.preset_combo.model().item(custom_row)
        if custom_item is not None:
            custom_item.setEnabled(False)
        options_row.addWidget(self.preset_label)
        options_row.addWidget(self.preset_combo, 1)

        self.bypass_checkbox = QCheckBox("BYPASS", self.content_container)
        self.bypass_checkbox.setObjectName("equalizerBypass")
        options_row.addWidget(self.bypass_checkbox)
        layout.addLayout(options_row)

        # Center rack: 10 graphic equalizer bands
        self.bands_container = QWidget(self.content_container)
        self.bands_container.setObjectName("equalizerBandsRack")
        bands_layout = QHBoxLayout(self.bands_container)
        bands_layout.setContentsMargins(6, 6, 6, 6)
        bands_layout.setSpacing(3)
        for index, frequency in enumerate(BAND_FREQUENCIES_HZ):
            column = QVBoxLayout()
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(3)
            value_label = QLabel("+0.0", self.bands_container)
            value_label.setAlignment(Qt.AlignCenter)
            value_label.setObjectName(f"equalizerBandValue{index}")
            value_label.setProperty("eqRole", "bandValue")
            slider = QSlider(Qt.Vertical, self.bands_container)
            slider.setObjectName(f"equalizerBand{int(frequency)}Hz")
            slider.setAccessibleName(f"{int(frequency)} Hz gain")
            slider.setRange(-120, 120)
            slider.setSingleStep(1)
            slider.setPageStep(20)
            slider.setTickInterval(60)
            slider.setTickPosition(QSlider.TicksBothSides)
            slider.setMinimumHeight(190)
            slider.valueChanged.connect(lambda value, band=index: self._on_band_changed(band, value))
            frequency_label = QLabel(_FREQUENCY_LABELS[index], self.bands_container)
            frequency_label.setAlignment(Qt.AlignCenter)
            frequency_label.setObjectName(f"equalizerBandFrequency{index}")
            frequency_label.setProperty("eqRole", "bandFreq")
            column.addWidget(value_label)
            column.addWidget(slider, 1, Qt.AlignHCenter)
            column.addWidget(frequency_label)
            bands_layout.addLayout(column, 1)
            self._band_sliders.append(slider)
            self._band_value_labels.append(value_label)
        layout.addWidget(self.bands_container, 1)

        # Bottom strip: Preamp + Reset Flat
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(8)
        self.preamp_label = QLabel("PREAMP", self.content_container)
        self.preamp_label.setObjectName("equalizerPreampLabel")
        self.preamp_label.setProperty("eqRole", "sectionLabel")
        self.preamp_slider = QSlider(Qt.Horizontal, self.content_container)
        self.preamp_slider.setObjectName("equalizerPreamp")
        self.preamp_slider.setRange(-120, 120)
        self.preamp_slider.setSingleStep(1)
        self.preamp_slider.setPageStep(20)
        self.preamp_value_label = QLabel("+0.0 dB", self.content_container)
        self.preamp_value_label.setObjectName("equalizerPreampValue")
        self.preamp_value_label.setMinimumWidth(56)
        self.preamp_value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.reset_button = QPushButton("Reset Flat", self.content_container)
        self.reset_button.setObjectName("equalizerResetFlat")
        bottom_row.addWidget(self.preamp_label)
        bottom_row.addWidget(self.preamp_slider, 1)
        bottom_row.addWidget(self.preamp_value_label)
        bottom_row.addWidget(self.reset_button)
        layout.addLayout(bottom_row)

        self.main_layout.addWidget(self.content_container, 1)

        self.preset_combo.activated.connect(self._on_preset_selected)
        self.bypass_checkbox.toggled.connect(self._on_bypass_toggled)
        self.preamp_slider.valueChanged.connect(self._on_preamp_changed)
        self.reset_button.clicked.connect(self._on_reset_clicked)

        self._sync_controls()
        self.apply_theme(self._current_theme)

    @property
    def settings(self) -> EqualizerSettings:
        return self._settings

    @property
    def preset_id(self) -> str:
        return self._preset_id

    @property
    def band_sliders(self) -> tuple[QSlider, ...]:
        return tuple(self._band_sliders)

    @staticmethod
    def clamp_geometry(rect, available):
        """Return a window rect fully contained by a screen's available area."""
        width = min(max(1, rect.width()), available.width())
        height = min(max(1, rect.height()), available.height())
        left = max(available.left(), min(available.right() - width + 1, rect.left()))
        top = max(available.top(), min(available.bottom() - height + 1, rect.top()))
        return type(rect)(left, top, width, height)

    @classmethod
    def position_left_of(cls, player_rect, panel_size, available):
        """Place the panel left-aligned to the player, then clamp to desktop."""
        panel = type(player_rect)(
            player_rect.left() - panel_size.width() - 8,
            player_rect.top(),
            panel_size.width(),
            panel_size.height(),
        )
        return cls.clamp_geometry(panel, available)

    @classmethod
    def position_pair_left_of_player(cls, player_rect, player_size, panel_size, available):
        """Fit an initial player/panel pair on-screen when room exists."""
        panel_left = available.left()
        player_left = max(player_rect.left(), panel_left + panel_size.width() + 8)
        latest_player_left = available.right() - player_size.width() + 1
        if player_left > latest_player_left:
            # Very narrow desktops cannot fit both windows side by side; keep
            # both fully visible and prefer the requested left placement.
            return player_rect, cls.position_left_of(player_rect, panel_size, available)
        player_target = type(player_rect)(
            player_left, player_rect.top(), player_size.width(), player_size.height()
        )
        panel_target = type(player_rect)(
            player_left - panel_size.width() - 8,
            player_rect.top(),
            panel_size.width(),
            panel_size.height(),
        )
        return player_target, cls.clamp_geometry(panel_target, available)

    def ensure_visible_on_screen(self, available) -> None:
        target = self.clamp_geometry(self.geometry(), available)
        if target != self.geometry():
            self.setGeometry(target)

    def _active_available_geometry(self):
        screen = None
        try:
            screen = self.screen()
        except RuntimeError:
            pass
        screen = QGuiApplication.screenAt(self.frameGeometry().center()) or screen or QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else None

    def moveEvent(self, event: QMoveEvent) -> None:
        super().moveEvent(event)
        if self.isVisible() and not self._clamping_geometry:
            available = self._active_available_geometry()
            if available is not None:
                target = self.clamp_geometry(self.geometry(), available)
                if target != self.geometry():
                    self._clamping_geometry = True
                    try:
                        self.setGeometry(target)
                    finally:
                        self._clamping_geometry = False

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        available = self._active_available_geometry()
        if available is not None:
            self.ensure_visible_on_screen(available)
        self.visibility_changed.emit(True)

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self.visibility_changed.emit(False)

    def closeEvent(self, event: QCloseEvent) -> None:
        # A panel close means hide; the parent owns this reusable instance.
        self.hide()
        event.accept()

    def _sync_controls(self) -> None:
        blockers = [
            QSignalBlocker(self.preset_combo),
            QSignalBlocker(self.bypass_checkbox),
            QSignalBlocker(self.preamp_slider),
            *(QSignalBlocker(slider) for slider in self._band_sliders),
        ]
        for index, gain in enumerate(self._settings.band_gains_db):
            value = round(gain * 10)
            self._band_sliders[index].setValue(value)
            self._band_value_labels[index].setText(f"{gain:+.1f}")
        self.preamp_slider.setValue(round(self._settings.preamp_db * 10))
        self.preamp_value_label.setText(f"{self._settings.preamp_db:+.1f} dB")
        self.bypass_checkbox.setChecked(self._settings.bypass)
        row = self.preset_combo.findData(self._preset_id)
        self.preset_combo.setCurrentIndex(max(0, row))
        del blockers

    def _set_settings(self, settings: EqualizerSettings, preset_id: str, *, notify: bool) -> None:
        self._settings = settings
        self._preset_id = identify_preset(settings.band_gains_db, settings.preamp_db)
        if self._preset_id == CUSTOM_PRESET_ID:
            self._preset_id = CUSTOM_PRESET_ID
        self._sync_controls()
        if notify:
            self.settings_changed.emit(self._settings, self._preset_id)

    def set_settings(self, settings: EqualizerSettings, preset_id: str | None = None) -> None:
        resolved_id = identify_preset(settings.band_gains_db, settings.preamp_db)
        if preset_id is not None and resolved_id != CUSTOM_PRESET_ID and preset_id == resolved_id:
            resolved_id = preset_id
        self._set_settings(settings, resolved_id, notify=False)

    def _commit(self, settings: EqualizerSettings) -> None:
        preset_id = identify_preset(settings.band_gains_db, settings.preamp_db)
        self._set_settings(settings, preset_id, notify=True)

    def _commit_adjustment(self, settings: EqualizerSettings) -> None:
        """A direct EQ edit activates processing so its new value is audible live."""
        if settings.bypass:
            settings = EqualizerSettings(
                settings.band_gains_db,
                settings.preamp_db,
                False,
            )
        self._commit(settings)

    def _on_band_changed(self, band: int, value: int) -> None:
        gains = list(self._settings.band_gains_db)
        gains[band] = value / 10.0
        self._band_value_labels[band].setText(f"{gains[band]:+.1f}")
        self._commit_adjustment(
            EqualizerSettings(tuple(gains), self._settings.preamp_db, self._settings.bypass)
        )

    def _on_preamp_changed(self, value: int) -> None:
        preamp = value / 10.0
        self.preamp_value_label.setText(f"{preamp:+.1f} dB")
        self._commit_adjustment(
            EqualizerSettings(self._settings.band_gains_db, preamp, self._settings.bypass)
        )

    def _on_bypass_toggled(self, bypass: bool) -> None:
        self._commit(
            EqualizerSettings(self._settings.band_gains_db, self._settings.preamp_db, bypass)
        )

    def _on_preset_selected(self, row: int) -> None:
        preset_id = self.preset_combo.itemData(row)
        preset = EQUALIZER_PRESETS.get(preset_id)
        if preset is None:
            return
        settings = EqualizerSettings(
            preset.band_gains_db,
            preset.preamp_db,
            self._settings.bypass,
        )
        # Flat is neutral either way, so preserve the user's explicit bypass
        # state. Non-flat presets must activate processing to be audible.
        if preset_id == "flat":
            self._commit(settings)
        else:
            self._commit_adjustment(settings)

    def _on_reset_clicked(self) -> None:
        self._settings = EqualizerSettings()
        self._preset_id = "flat"
        self._sync_controls()
        self.reset_requested.emit()

    def apply_theme(self, theme: ThemeDefinition) -> None:
        super().apply_theme(theme)
        palette = theme.palette
        typo = theme.typography
        mono_font = f"'{typo.monospace_family}', monospace"
        disp_font = f"'{typo.display_family}', monospace"

        eq_qss = f"""
            QWidget#equalizerContent {{
                background: transparent;
                color: {palette.text_primary};
            }}
            QWidget#equalizerBandsRack {{
                background-color: {palette.bg_surface};
                border: 1px solid {palette.border_panel};
                border-radius: 3px;
            }}
            QLabel {{
                color: {palette.text_primary};
                background: transparent;
                font-family: {mono_font};
                font-size: 10px;
            }}
            QLabel#equalizerSectionLabel,
            QLabel#equalizerPreampLabel {{
                color: {palette.primary};
                font-family: {disp_font};
                font-size: 9px;
                font-weight: bold;
                letter-spacing: 0.5px;
            }}
            QLabel#equalizerPreampValue {{
                color: {palette.primary};
                font-family: {mono_font};
                font-size: 10px;
                font-weight: bold;
            }}
            QLabel[eqRole="bandValue"] {{
                color: {palette.text_secondary};
                font-family: {mono_font};
                font-size: 9px;
            }}
            QLabel[eqRole="bandFreq"] {{
                color: {palette.primary};
                font-family: {disp_font};
                font-size: 9px;
                font-weight: bold;
            }}
            QCheckBox {{
                color: {palette.text_secondary};
                font-family: {disp_font};
                font-size: 9px;
                font-weight: bold;
                spacing: 5px;
                background: transparent;
            }}
            QCheckBox::indicator {{
                width: 14px;
                height: 14px;
                border: 1px solid {palette.border_control};
                border-radius: 2px;
                background-color: {palette.bg_control};
            }}
            QCheckBox::indicator:checked {{
                background-color: {palette.primary};
                border-color: {palette.primary};
            }}
            QComboBox, QPushButton {{
                background: {palette.bg_control};
                border: 1px solid {palette.border_control};
                color: {palette.text_secondary};
                font-family: {mono_font};
                font-size: 10px;
                padding: 3px 7px;
                border-radius: 2px;
            }}
            QComboBox QAbstractItemView {{
                color: {palette.text_primary};
                background-color: {palette.bg_surface};
                selection-background-color: {palette.bg_surface_alt};
                selection-color: {palette.primary};
                border: 1px solid {palette.primary};
            }}
            QComboBox:hover, QPushButton:hover {{
                border-color: {palette.border_control_hover};
                background: {palette.bg_control_hover};
                color: {palette.text_primary};
            }}
            QSlider {{
                background: transparent;
            }}
            QSlider::groove:vertical {{
                width: 4px;
                background: {palette.slider_groove};
                border-radius: 2px;
            }}
            QSlider::sub-page:vertical {{
                background: {palette.slider_groove};
                border-radius: 2px;
            }}
            QSlider::add-page:vertical {{
                background: {palette.slider_subpage};
                border-radius: 2px;
            }}
            QSlider::handle:vertical {{
                height: 10px;
                width: 16px;
                margin: 0 -6px;
                background: {palette.slider_handle};
                border: 1px solid {palette.slider_handle_border};
                border-radius: 2px;
            }}
            QSlider::handle:vertical:hover {{
                background: {palette.primary};
                border-color: {palette.primary};
            }}
            QSlider::groove:horizontal {{
                height: 4px;
                background: {palette.slider_groove};
                border-radius: 2px;
            }}
            QSlider::sub-page:horizontal {{
                background: {palette.slider_subpage};
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                width: 10px;
                height: 14px;
                margin: -5px 0;
                background: {palette.slider_handle};
                border: 1px solid {palette.slider_handle_border};
                border-radius: 2px;
            }}
            QSlider::handle:horizontal:hover {{
                background: {palette.primary};
                border-color: {palette.primary};
            }}
            """
        self.setStyleSheet((theme.qss_override or "") + "\n" + eq_qss)
