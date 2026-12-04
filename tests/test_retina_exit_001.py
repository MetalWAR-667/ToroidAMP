"""Focused regression tests for RETINA native-close routing."""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from toroidamp.analysis.audio_frame import AnalysisHandoff
from toroidamp.audio.player import PlayerEngine
from toroidamp.audio.playlist import PlaylistManager
from toroidamp.session import SessionManager
from toroidamp.ui.window_manager import WindowManager


def _process_events(app):
    loop = QEventLoop()
    QTimer.singleShot(0, loop.quit)
    loop.exec()
    app.processEvents()


def _make_window_manager(session_path):
    handoff = AnalysisHandoff(2048)
    player = PlayerEngine(handoff=handoff)
    return WindowManager(
        player=player,
        handoff=handoff,
        playlist=PlaylistManager(),
        session_manager=SessionManager(str(session_path)),
    )


def test_native_close_routes_once_to_chassis_without_stopping_playback_or_gpu():
    app = QApplication.instance() or QApplication(sys.argv)

    with tempfile.TemporaryDirectory() as temp_dir:
        wm = _make_window_manager(Path(temp_dir) / "session.json")
        wm._enter_retina_melt()
        _process_events(app)
        assert wm.retina_melt.isVisible()
        assert not wm.chassis.isVisible()

        requested = []
        wm.retina_melt.exit_requested.connect(lambda: requested.append(True))
        canvas = wm.retina_melt.gpu_canvas
        canvas_identity = id(canvas)

        with patch.object(wm.player_engine, "stop") as stop, \
                patch.object(wm.player_engine, "close") as close, \
                patch.object(canvas, "cleanupGL") as cleanup:
            assert wm.retina_melt.close() is False  # closeEvent ignored native destruction
            _process_events(app)

        assert requested == [True]
        assert not wm.retina_melt.isVisible()
        assert wm.chassis.isVisible()
        stop.assert_not_called()
        close.assert_not_called()
        cleanup.assert_not_called()
        assert id(wm.retina_melt.gpu_canvas) == canvas_identity

        # A subsequent activation reuses the same RETINA window and canvas.
        wm._enter_retina_melt()
        _process_events(app)
        assert wm.retina_melt.isVisible()
        assert id(wm.retina_melt.gpu_canvas) == canvas_identity
        wm.shutdown()
        _process_events(app)


def test_tray_exit_still_runs_authoritative_shutdown_and_gpu_cleanup():
    app = QApplication.instance() or QApplication(sys.argv)

    with tempfile.TemporaryDirectory() as temp_dir:
        wm = _make_window_manager(Path(temp_dir) / "session.json")
        with patch.object(wm.player_engine, "stop") as stop, \
                patch.object(wm.player_engine, "close") as close, \
                patch.object(wm.retina_melt.gpu_canvas, "cleanupGL") as retina_cleanup, \
                patch.object(wm.vis_mod.gpu_canvas, "cleanupGL") as vis_cleanup:
            wm.tray_icon.exit_requested.emit()
            _process_events(app)

        assert wm._is_shutting_down
        stop.assert_called_once_with()
        close.assert_called_once_with()
        retina_cleanup.assert_called_once_with()
        vis_cleanup.assert_called_once_with()
