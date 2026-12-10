from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt, QPoint, QRect, QSize, Signal
from PySide6.QtGui import QMouseEvent, QPainter, QPen, QColor

from ...branding import apply_windows_taskbar_icon
from ..neon import NeonState
from ..theme import ThemeManager, ThemeDefinition, disconnect_theme_listener


class ModuleShell(QWidget):
    """
    Base floating & dockable module window.

    USER SIZE IS STATE — a module's floating dimensions are user choice, not
    layout incidental. `user_size` tracks the last size the human chose while
    the module was floating; lifecycle transitions (MINI/NORMAL, dock/undock)
    may hide or temporarily constrain a module but must never erase that choice.
    """
    dock_requested = Signal(object, str)
    undock_requested = Signal(object)
    closed_signal = Signal(object)

    # Subclasses override these three to define their resize contract.
    DEFAULT_SIZE = QSize(300, 200)
    MIN_SIZE = QSize(200, 150)
    # Edges disabled while docked — either because docking forces that
    # dimension programmatically (e.g. VIS width follows the chassis), or
    # because dragging that edge would fight the dock's position anchor
    # (e.g. PL's x is anchored to the chassis right edge, so its left edge
    # is not draggable while docked). Empty set = fully free even docked.
    DOCK_LOCKED_EDGES: set[str] = set()

    RESIZE_MARGIN = 6

    _CURSOR_MAP = {
        frozenset({"left"}): Qt.SizeHorCursor,
        frozenset({"right"}): Qt.SizeHorCursor,
        frozenset({"top"}): Qt.SizeVerCursor,
        frozenset({"bottom"}): Qt.SizeVerCursor,
        frozenset({"left", "top"}): Qt.SizeFDiagCursor,
        frozenset({"right", "bottom"}): Qt.SizeFDiagCursor,
        frozenset({"right", "top"}): Qt.SizeBDiagCursor,
        frozenset({"left", "bottom"}): Qt.SizeBDiagCursor,
    }

    def __init__(self, title: str, parent=None, embedded: bool = False):
        # RELEASE-BLOCKERS-001: `embedded=True` builds this as a plain
        # child widget (no Qt.Window flag) instead of an independent
        # top-level -- the Wayland unified-chassis hosting path. A plain
        # child widget's move()/setGeometry() operate in its PARENT's own
        # coordinate space and are always honored by Qt's own layout
        # system; this has nothing to do with compositor window placement
        # (the thing Wayland's xdg-shell refuses to let a client control
        # for independent top-levels), so it sidesteps that protocol
        # limitation entirely rather than working around it. Windows/X11
        # never pass embedded=True -- they keep the existing independent
        # top-level window behavior unchanged.
        self.embedded = embedded
        flags = Qt.Widget if embedded else (Qt.Window | Qt.FramelessWindowHint)
        super().__init__(parent, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.module_title = title
        self.is_docked = False
        self.dock_edge = None
        self._drag_pos = QPoint()
        self._is_dragging = False
        self._resizing = False
        self._resize_edges: set[str] = set()
        self._resize_start_geom = QRect()
        self._resize_start_pos = QPoint()
        self._current_neon: NeonState | None = None
        self._native_taskbar_icon_hwnd = 0
        self._theme_manager = ThemeManager.get_instance()
        self._current_theme: ThemeDefinition = self._theme_manager.current_theme

        self.setMinimumSize(self.MIN_SIZE)
        self._user_size = QSize(self.DEFAULT_SIZE)
        if self.embedded:
            self.setFixedSize(self.DEFAULT_SIZE)
        else:
            self.resize(self.DEFAULT_SIZE)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(4, 4, 4, 4)
        self.main_layout.setSpacing(4)

        # Title Bar
        self.title_bar = QWidget(self)
        self.title_bar.setFixedHeight(22)
        t_layout = QHBoxLayout(self.title_bar)
        t_layout.setContentsMargins(6, 0, 4, 0)
        t_layout.setSpacing(4)

        self.title_label = QLabel(self.module_title, self.title_bar)
        t_layout.addWidget(self.title_label)

        t_layout.addStretch()

        self.btn_reset = QPushButton("↺", self.title_bar)
        self.btn_reset.setToolTip("Reset size")
        self.btn_reset.setFixedSize(16, 16)
        self.btn_reset.clicked.connect(self.reset_size)
        t_layout.addWidget(self.btn_reset)

        self.btn_close = QPushButton("✕", self.title_bar)
        self.btn_close.setToolTip("Close Module")
        self.btn_close.setFixedSize(16, 16)
        self.btn_close.clicked.connect(self.close_module)
        t_layout.addWidget(self.btn_close)

        self.main_layout.addWidget(self.title_bar)

        # Connect Theme Changes. ThemeManager is a process-wide singleton, so
        # deleteLater() below already disconnects it for direct deletion,
        # but Qt's own parent-child cascade bypasses that Python-level
        # override entirely. Also disconnecting via the QObject-level
        # `destroyed` signal -- guaranteed to fire for every destruction
        # path -- keeps the singleton from retaining a connection to an
        # already-destroyed C++ object. Captured as locals (not `self.foo`)
        # so the slot never touches `self` while its C++ side is
        # mid-destruction.
        theme_manager = self._theme_manager
        apply_theme_slot = self.apply_theme
        self.destroyed.connect(
            lambda: disconnect_theme_listener(theme_manager.theme_changed, apply_theme_slot)
        )
        self._theme_manager.theme_changed.connect(self.apply_theme)
        self._apply_shell_theme(self._current_theme)

    def _apply_shell_theme(self, theme: ThemeDefinition):
        """Applies theme to module shell framing, titlebar and control buttons."""
        self._current_theme = theme
        pal = theme.palette
        typo = theme.typography

        disp_font = f"'{typo.display_family}', monospace"

        self.title_bar.setStyleSheet(f"background-color: {pal.bg_surface_alt}; border-bottom: 1px solid {pal.border_panel}; border-radius: 2px;")
        self.title_label.setStyleSheet(f"color: {pal.primary}; font-family: {disp_font}; font-size: 10px; font-weight: bold;")
        self.btn_reset.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {pal.text_muted}; font-size: 11px; }} QPushButton:hover {{ color: {pal.primary}; }}")
        self.btn_close.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {pal.text_muted}; font-size: 11px; }} QPushButton:hover {{ color: {pal.danger}; }}")
        self.update()

    def apply_theme(self, theme: ThemeDefinition):
        """Virtual hook for subclasses."""
        self._apply_shell_theme(theme)
        self.setStyleSheet(theme.qss_override)

    @property
    def user_size(self) -> QSize:
        """The module's last known floating (undocked) size — persisted session state."""
        return QSize(self._user_size)

    def set_user_size(self, width: int, height: int):
        """Applies a known user size (e.g. session restore), clamped to the module minimum."""
        size = QSize(max(self.MIN_SIZE.width(), width), max(self.MIN_SIZE.height(), height))
        self._user_size = size
        if self.embedded:
            self.setFixedSize(size)
            if self.parentWidget() is not None and hasattr(self.parentWidget(), "outer_layout"):
                self.parentWidget().outer_layout.activate()
                self.parentWidget().adjustSize()
        else:
            self.resize(size)

    def reset_size(self):
        """
        RESET SIZE — restores default dimensions only.
        Does not move, dock, undock, close, or change module content/selection.
        """
        self._user_size = QSize(self.DEFAULT_SIZE)
        if self.embedded:
            self.setFixedSize(self.DEFAULT_SIZE)
            if self.parentWidget() is not None and hasattr(self.parentWidget(), "outer_layout"):
                self.parentWidget().outer_layout.activate()
                self.parentWidget().adjustSize()
        else:
            self.resize(self.DEFAULT_SIZE)

    def restore_user_size(self):
        """Restores the last floating size — used when a module is undocked."""
        self.resize(self._user_size)

    def apply_neon_state(self, state: NeonState):
        """Applies dynamic reactive neon state to module borders."""
        self._current_neon = state
        self.update()

    def paintEvent(self, event):
        """Paints reactive electric border tailored for docked vs floating state."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = self.rect().adjusted(1, 1, -1, -1)
        theme = self._current_theme
        pal = theme.palette

        # Background fill (image-backed panel in Cyber Yellow, solid in Default)
        if theme.is_image_backed:
            pm = theme.assets.get_pixmap("panel")
            if pm:
                painter.setClipRect(rect)
                painter.drawPixmap(rect, pm)
            else:
                painter.setBrush(pal.bg_module)
                painter.setPen(Qt.NoPen)
                painter.drawRoundedRect(rect, 4, 4)
        else:
            painter.setBrush(pal.bg_module)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(rect, 4, 4)

        # Border styling:
        if self._current_neon:
            color = self._current_neon.tier1_chassis_color if not self.is_docked else self._current_neon.tier2_panel_color
            pen = QPen(color, 1.2)
        else:
            pen = QPen(pal.border_module_default, 1.2)

        painter.setClipping(False)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 4, 4)
        painter.end()

    # ------------------------------------------------------------------
    # Resize affordance — frameless windows get no native edge resize, so
    # ModuleShell hit-tests its own border margin and drives geometry by hand.
    # ------------------------------------------------------------------

    def _allowed_edges(self) -> set[str]:
        """Edges the user may currently drag, given docking constraints."""
        if self.embedded:
            return {"left", "right", "top", "bottom"}
        if not self.is_docked:
            return {"left", "right", "top", "bottom"}
        return {"left", "right", "top", "bottom"} - self.DOCK_LOCKED_EDGES

    def _edge_at(self, pos: QPoint) -> set[str]:
        edges = set()
        w, h = self.width(), self.height()
        m = self.RESIZE_MARGIN
        if pos.x() <= m:
            edges.add("left")
        elif pos.x() >= w - m:
            edges.add("right")
        if pos.y() <= m:
            edges.add("top")
        elif pos.y() >= h - m:
            edges.add("bottom")
        return edges & self._allowed_edges()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() != Qt.LeftButton:
            return
        edges = self._edge_at(event.position().toPoint())
        if edges:
            self._resizing = True
            self._resize_edges = edges
            self._resize_start_geom = self.geometry()
            self._resize_start_size = self.size()
            self._resize_start_pos = event.globalPosition().toPoint()
            event.accept()
            return
        # Embedded (Wayland-hosted child widget) modules don't move
        # independently -- their position is entirely owned by the
        # chassis's own grid layout, and frameGeometry()/globalPosition()
        # math below assumes a top-level window's screen-space geometry,
        # which is meaningless (and would misbehave) for a child widget.
        if not self.embedded and event.position().toPoint().y() <= 24:
            self._is_dragging = True
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._resizing and (event.buttons() & Qt.LeftButton):
            self._apply_resize_drag(event.globalPosition().toPoint())
            event.accept()
            return

        if self._is_dragging and (event.buttons() & Qt.LeftButton):
            new_pos = event.globalPosition().toPoint() - self._drag_pos
            if self.is_docked:
                self.undock_requested.emit(self)
            self.move(new_pos)
            event.accept()
            return

        # Hover feedback: show a resize cursor near a draggable edge.
        if not (event.buttons() & Qt.LeftButton):
            edges = self._edge_at(event.position().toPoint())
            if edges:
                cursor = self._CURSOR_MAP.get(frozenset(edges))
                self.setCursor(cursor if cursor is not None else Qt.ArrowCursor)
            else:
                self.unsetCursor()

    def _apply_resize_drag(self, global_pos: QPoint):
        delta = global_pos - self._resize_start_pos
        min_w, min_h = self.MIN_SIZE.width(), self.MIN_SIZE.height()

        if self.embedded:
            start_size = getattr(self, "_resize_start_size", self.size())
            new_w = start_size.width()
            new_h = start_size.height()

            if "right" in self._resize_edges:
                new_w = max(min_w, start_size.width() + delta.x())
            elif "left" in self._resize_edges:
                new_w = max(min_w, start_size.width() - delta.x())

            if "bottom" in self._resize_edges:
                new_h = max(min_h, start_size.height() + delta.y())
            elif "top" in self._resize_edges:
                new_h = max(min_h, start_size.height() - delta.y())

            new_size = QSize(new_w, new_h)
            self._user_size = new_size
            self.setFixedSize(new_size)
            if self.parentWidget() is not None and hasattr(self.parentWidget(), "outer_layout"):
                self.parentWidget().outer_layout.activate()
                self.parentWidget().adjustSize()
        else:
            geom = QRect(self._resize_start_geom)
            if "left" in self._resize_edges:
                new_left = geom.left() + delta.x()
                if geom.right() - new_left + 1 < min_w:
                    new_left = geom.right() - min_w + 1
                geom.setLeft(new_left)
            if "right" in self._resize_edges:
                geom.setWidth(max(min_w, geom.width() + delta.x()))
            if "top" in self._resize_edges:
                new_top = geom.top() + delta.y()
                if geom.bottom() - new_top + 1 < min_h:
                    new_top = geom.bottom() - min_h + 1
                geom.setTop(new_top)
            if "bottom" in self._resize_edges:
                geom.setHeight(max(min_h, geom.height() + delta.y()))

            self.setGeometry(geom)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._resizing:
            self._resizing = False
            self._resize_edges = set()
            self._user_size = self.size()
            event.accept()
            return
        if self._is_dragging:
            self._is_dragging = False
            event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.is_docked:
            self._user_size = self.size()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.embedded:
            try:
                hwnd = int(self.winId())
                if hwnd and hwnd != self._native_taskbar_icon_hwnd:
                    if apply_windows_taskbar_icon(hwnd):
                        self._native_taskbar_icon_hwnd = hwnd
            except Exception:
                pass

    def close_module(self):
        self.hide()
        self.closed_signal.emit(self)

    def deleteLater(self):
        try:
            self._theme_manager.theme_changed.disconnect(self.apply_theme)
        except Exception:
            pass
        super().deleteLater()
