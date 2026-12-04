"""Focused GLVisualizerCanvas context-generation lifecycle tests.

These tests fake the context-destruction signal and resource wrappers. They do
not destroy or recreate a native OpenGL context.
"""

import os
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import toroidamp.visualizers.gpu_canvas as gpu_canvas_module
from toroidamp.visualizers.gpu_canvas import GLVisualizerCanvas


class FakeSignal:
    def __init__(self):
        self.callbacks = []

    def connect(self, callback):
        self.callbacks.append(callback)

    def emit(self):
        for callback in list(self.callbacks):
            callback()


class FakeContext:
    def __init__(self):
        self.aboutToBeDestroyed = FakeSignal()


def make_canvas():
    app = QApplication.instance() or QApplication([])
    canvas = GLVisualizerCanvas()
    canvas.isValid = lambda: True
    canvas.makeCurrent = MagicMock()
    canvas.doneCurrent = MagicMock()
    return app, canvas


def install_fake_resources(canvas):
    canvas._texture0 = MagicMock(name="texture")
    canvas._vao = MagicMock(name="vao")
    canvas._vbo = MagicMock(name="vbo")
    canvas._program = object()
    canvas._fallback_program = object()
    return canvas._texture0, canvas._vao, canvas._vbo


def initialize_with_fake_context(canvas, context):
    canvas.context = lambda: context
    vao = MagicMock(name="vao")
    vbo = MagicMock(name="vbo")
    fallback_program = MagicMock(name="fallback_program")

    with (
        patch.object(gpu_canvas_module, "QOpenGLVertexArrayObject", return_value=vao),
        patch.object(gpu_canvas_module, "QOpenGLBuffer", return_value=vbo),
        patch.object(
            canvas,
            "_build_fallback_program",
            side_effect=lambda: setattr(canvas, "_fallback_program", fallback_program),
        ),
        patch.object(canvas, "_load_packaged_texture"),
    ):
        canvas.initializeGL()

    return vao, vbo, fallback_program


def test_context_cleanup_reconnects_once_for_each_context_generation():
    app, canvas = make_canvas()
    first_context = FakeContext()
    try:
        first_resources = initialize_with_fake_context(canvas, first_context)
        canvas._connect_context_cleanup(first_context)
        assert len(first_context.aboutToBeDestroyed.callbacks) == 1
        assert canvas._connected_context is first_context

        first_context.aboutToBeDestroyed.emit()
        for resource in first_resources[:2]:
            resource.destroy.assert_called_once_with()
        assert canvas._vao is None
        assert canvas._vbo is None
        assert canvas._program is None
        assert canvas._fallback_program is None
        assert canvas._connected_context is None

        # A repeated notification is harmless and does not clean twice.
        first_context.aboutToBeDestroyed.emit()
        canvas.makeCurrent.assert_called_once_with()

        second_context = FakeContext()
        second_resources = initialize_with_fake_context(canvas, second_context)
        assert len(second_context.aboutToBeDestroyed.callbacks) == 1
        assert canvas._connected_context is second_context
        second_context.aboutToBeDestroyed.emit()
        for resource in second_resources[:2]:
            resource.destroy.assert_called_once_with()
        assert canvas._connected_context is None
        assert canvas.makeCurrent.call_count == 2
    finally:
        canvas.close()
        app.processEvents()


def test_cleanup_gl_is_idempotent_for_explicit_shutdown_cleanup():
    app, canvas = make_canvas()
    try:
        resources = install_fake_resources(canvas)
        canvas.cleanupGL()
        canvas.cleanupGL()

        for resource in resources:
            resource.destroy.assert_called_once_with()
        assert canvas._texture0 is None
        assert canvas._vao is None
        assert canvas._vbo is None
        assert canvas._program is None
        assert canvas._fallback_program is None
        canvas.makeCurrent.assert_called_once_with()
        canvas.doneCurrent.assert_called_once_with()
    finally:
        canvas.close()
        app.processEvents()
