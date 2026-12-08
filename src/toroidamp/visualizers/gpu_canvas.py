"""
ToroidAMP - Shared Production Hardware-Accelerated OpenGL Visualizer Host Canvas

Provides:
- QOpenGLWidget implementation with verified VAO/VBO attribute bindings.
- Direct standard QOpenGLFunctions glUniform* uniform upload.
- AudioFrame and dynamic parameter uniform upload.
- Packaged 2D texture loading with mipmapping.
- Explicit cleanupGL lifecycle hooked to context destruction and closeEvent.
- Zero CPU/GPU background rendering when inactive.
"""

import logging
import math
import time
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtOpenGL import (
    QOpenGLBuffer,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLTexture,
    QOpenGLVertexArrayObject,
)

from ..analysis.audio_frame import AudioFrame
from ..resources import resolve_package_asset
from .gpu_compiler import (
    FALLBACK_FRAG_SOURCE,
    VERTEX_SHADER_SOURCE,
    ShaderMetadata,
    ShaderParameter,
    classify_and_wrap_source,
)

logger = logging.getLogger("toroidamp.visualizers.gpu")


class GLVisualizerCanvas(QOpenGLWidget):
    """
    Production OpenGL viewport rendering GLSL fragment visualizers with
    live authoring parameter uniform bindings and packaged texture support.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._program: Optional[QOpenGLShaderProgram] = None
        self._fallback_program: Optional[QOpenGLShaderProgram] = None
        self._vbo: Optional[QOpenGLBuffer] = None
        self._vao: Optional[QOpenGLVertexArrayObject] = None

        # Packaged Texture + Per-Shader Texture Overrides (slots 0, 1)
        self._texture0: Optional[QOpenGLTexture] = None
        self._shader_textures: Dict[int, QOpenGLTexture] = {}
        self._connected_context = None

        self._start_time = time.time()
        self._last_frame_time = time.time()
        self._frame_count = 0

        # AudioFrame State & Beat Compass Tracking
        self._current_audio_frame: Optional[AudioFrame] = None
        self._beat_count: int = 0
        self._beat_pulse: float = 0.0
        self._last_beat_time: float = 0.0
        self._prev_beat_flag: bool = False

        # Telemetry & Benchmarking
        self.frame_times: List[float] = []
        self.last_render_dt_ms: float = 0.0
        self.last_fps: float = 60.0
        self.last_error_log: str = ""
        self.is_using_fallback: bool = False
        # True when load_shader_file() ran before the GL context/native
        # surface was realized (e.g. the widget is still hidden behind a
        # QStackedLayout page): metadata/params are stored but nothing has
        # actually been compiled yet. Cleared once initializeGL()'s own
        # queued-recompile runs for real. Lets callers report this state
        # honestly instead of a compiled-shader "OK" that hasn't happened
        # yet -- this was hard to tell apart from a real success before,
        # which made a genuine compile-vs-lifecycle-ordering bug look like
        # an unexplained black-output failure (GLSL-002 investigation).
        self.shader_load_deferred: bool = False

        # Current shader source code, path, metadata & active parameters
        self.current_shader_path: Optional[Path] = None
        self.metadata: Optional[ShaderMetadata] = None
        self.active_shader_name: str = "None"
        self.current_params: Dict[str, float] = {}
        # param_name -> (source_name, amount, mode, origin)
        #   mode:   "absolute" -> final = base + audio*amount   (manual default)
        #           "relative" -> final = base * (1 + audio*amount), clamped to
        #                          the param's declared range (GPU-AUDIO-005,
        #                          used by auto-generated MUSICALIZE bindings)
        #   origin: "manual" | "auto" (GPU-AUDIO-005 ownership — lets CLEAR AUTO
        #           and re-running MUSICALIZE leave human-configured bindings alone)
        self.audio_bindings: Dict[str, Tuple[str, float, str, str]] = {}
        self.auto_react: bool = False

    def set_auto_react(self, enabled: bool):
        """Enables or disables presentation-level generic auto-reactivity."""
        self.auto_react = bool(enabled)

    def set_param_audio_binding(
        self, name: str, source: str, amount: float,
        mode: str = "absolute", origin: str = "manual"
    ):
        """
        Binds a numeric parameter to an audio source with a specified
        modulation amount. `mode`/`origin` default to the pre-existing manual
        behavior ("absolute"/"manual") so every pre-GPU-AUDIO-005 call site
        (LAB source-select / amount-slider handlers) is unaffected and, as a
        side effect, any manual edit to an auto-generated binding naturally
        re-classifies it as manual/absolute — see GPU-AUDIO-005 ownership.
        """
        if not source or source == "NONE":
            self.audio_bindings.pop(name, None)
        else:
            self.audio_bindings[name] = (source, float(amount), mode, origin)

    def get_param_audio_binding(self, name: str) -> Tuple[str, float]:
        """Returns the (source, amount) binding for a parameter, or ('NONE', 0.0)."""
        b = self.audio_bindings.get(name)
        return (b[0], b[1]) if b else ("NONE", 0.0)

    def get_param_audio_binding_full(self, name: str) -> Tuple[str, float, str, str]:
        """Returns the full (source, amount, mode, origin) binding tuple."""
        return self.audio_bindings.get(name, ("NONE", 0.0, "absolute", "manual"))

    def is_param_binding_auto(self, name: str) -> bool:
        """True if `name`'s current binding was generated by MUSICALIZE and not since hand-edited."""
        b = self.audio_bindings.get(name)
        return bool(b) and b[3] == "auto"

    def clear_auto_bindings(self) -> int:
        """
        GPU-AUDIO-005 reversibility: removes only bindings with origin=="auto",
        leaving manually-configured bindings untouched. Affected parameters
        simply revert to rendering at BASE (no binding == no modulation).
        Returns the number of bindings cleared.
        """
        auto_names = [n for n, b in self.audio_bindings.items() if b[3] == "auto"]
        for n in auto_names:
            del self.audio_bindings[n]
        return len(auto_names)

    # GPU-AUDIO-005 — Bounded Auto Musicalization: deterministic assignment pools.
    # BEAT/STRONG BEAT are discontinuous transient signals, so they get their
    # own smaller amount pool and a low selection weight (1-in-6) rather than
    # being mixed evenly with the continuous signals.
    _MUSICALIZE_CONTINUOUS_SOURCES = ["BASS", "MIDS", "TREBLE", "RMS", "PEAK"]
    _MUSICALIZE_TRANSIENT_SOURCES = ["BEAT", "STRONG BEAT"]
    _MUSICALIZE_CONTINUOUS_MAGNITUDES = [0.05, 0.08, 0.10, 0.12, 0.15]
    _MUSICALIZE_TRANSIENT_MAGNITUDES = [0.03, 0.05]

    @staticmethod
    def _musicalize_hash(name: str) -> int:
        """
        Stable, deterministic per-name hash for MUSICALIZE assignment.
        Deliberately NOT Python's built-in hash() — that is salted per
        process (PYTHONHASHSEED) and would produce a different mapping on
        every launch. zlib.crc32 is a plain deterministic function of the
        bytes, so the same shader/parameter set always musicalizes the same way.
        """
        return zlib.crc32(name.encode("utf-8"))

    @staticmethod
    def _read_audio_source(src_name: str, frame: AudioFrame) -> float:
        """Resolves a binding's named source against the live AudioFrame. Unknown/'NONE' -> 0.0."""
        if src_name == "BASS":
            return float(frame.bass)
        if src_name == "MIDS":
            return float(frame.mids)
        if src_name == "TREBLE":
            return float(frame.treble)
        if src_name == "BEAT":
            return 1.0 if frame.beat else 0.0
        if src_name == "STRONG BEAT":
            return 1.0 if frame.strong_beat else 0.0
        if src_name == "RMS":
            return float(frame.rms)
        if src_name == "PEAK":
            return float(frame.peak)
        return 0.0

    @staticmethod
    def _apply_audio_modulation(
        base: float, audio_val: float, amount: float, mode: str,
        min_value: Optional[float] = None, max_value: Optional[float] = None,
    ) -> float:
        """
        Pure modulation formula, independently unit-testable without a live
        GL context (see tests/test_gpu_audio_005.py):

          mode == "absolute" (manual, GPU-AUDIO-003 default):
              final = base + audio_val * amount                — unclamped,
              matching the pre-existing validated manual behavior exactly.

          mode == "relative" (GPU-AUDIO-005, used by MUSICALIZE):
              final = base * (1 + audio_val * amount)           — clamped to
              [min_value, max_value] when both are provided and well-formed.
              At silence (audio_val == 0) this is always exactly `base`,
              including for base == 0. A near-zero base (abs(base) < 1e-6)
              is otherwise degenerate under multiplication (any multiple of
              ~0 stays ~0), so it falls back to the same small bounded
              absolute nudge as the manual formula, still clamped.
        """
        if mode == "relative":
            if abs(base) < 1e-6:
                final = base + (audio_val * amount)
            else:
                final = base * (1.0 + audio_val * amount)
            if min_value is not None and max_value is not None and min_value <= max_value:
                final = max(min_value, min(max_value, final))
            return final
        return base + (audio_val * amount)

    def musicalize(self) -> Dict[str, Tuple[str, float]]:
        """
        GPU-AUDIO-005: assigns bounded, deterministic, RELATIVE audio bindings
        to every eligible float parameter that does not already carry a
        manually-configured binding. Never overwrites a "manual" origin
        binding — re-running MUSICALIZE only (re)computes parameters that are
        currently unbound or still "auto". Returns {name: (source, amount)}
        for the bindings actually (re)generated.
        """
        applied: Dict[str, Tuple[str, float]] = {}
        if not self.metadata:
            return applied

        for p_name in sorted(self.metadata.parameters.keys()):
            param = self.metadata.parameters[p_name]
            if param.param_type != "float":
                continue
            existing = self.audio_bindings.get(p_name)
            if existing is not None and existing[3] == "manual":
                continue

            h = self._musicalize_hash(p_name)
            use_transient = (h % 6) == 0
            if use_transient:
                pool = self._MUSICALIZE_TRANSIENT_SOURCES
                mags = self._MUSICALIZE_TRANSIENT_MAGNITUDES
            else:
                pool = self._MUSICALIZE_CONTINUOUS_SOURCES
                mags = self._MUSICALIZE_CONTINUOUS_MAGNITUDES

            source = pool[(h // 6) % len(pool)]
            magnitude = mags[(h // 37) % len(mags)]
            sign = 1.0 if (h % 2 == 0) else -1.0
            amount = sign * magnitude

            self.set_param_audio_binding(p_name, source, amount, mode="relative", origin="auto")
            applied[p_name] = (source, amount)

        return applied

    def initializeGL(self):
        import numpy as np

        self._connect_context_cleanup(self.context())

        quad_verts = np.array(
            [
                -1.0, -1.0,
                 1.0, -1.0,
                -1.0,  1.0,
                -1.0,  1.0,
                 1.0, -1.0,
                 1.0,  1.0,
            ],
            dtype=np.float32,
        )

        self._vao = QOpenGLVertexArrayObject(self)
        self._vao.create()
        self._vao.bind()

        self._vbo = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
        self._vbo.create()
        self._vbo.bind()
        self._vbo.allocate(quad_verts.tobytes(), quad_verts.nbytes)

        # Build fallback program first to bind attribute pointers to VAO
        self._build_fallback_program()
        if self._fallback_program:
            self._fallback_program.bind()
            self._fallback_program.enableAttributeArray(0)
            self._fallback_program.setAttributeBuffer(0, 0x1406, 0, 2, 0)
            self._fallback_program.release()

        self._vao.release()
        self._vbo.release()

        # Load packaged texture
        self._load_packaged_texture()

        # If a shader was queued or previously loaded, compile it now with the live context
        if self.current_shader_path and self.current_shader_path.exists():
            self.load_shader_file(self.current_shader_path)

    def _connect_context_cleanup(self, context) -> None:
        """Connect cleanup once per context, including contexts recreated by Qt."""
        if context is None or context is self._connected_context:
            return

        self._connected_context = context
        context.aboutToBeDestroyed.connect(
            lambda connected_context=context: self._on_context_about_to_be_destroyed(
                connected_context
            )
        )

    def _on_context_about_to_be_destroyed(self, context) -> None:
        # Ignore a stale signal if Qt has already initialized a replacement
        # context. Cleanup of that replacement belongs to its own signal.
        if context is not self._connected_context:
            return
        try:
            self.cleanupGL()
        finally:
            self._connected_context = None

    def cleanupGL(self):
        """Cleanly releases every canvas-owned OpenGL resource while current.

        Reachable twice for the same widget: once explicitly from
        closeEvent(), and again later from the context's own
        aboutToBeDestroyed signal (initializeGL connects it for the case
        where the context goes away without a closeEvent, e.g. the owning
        window being destroyed outright). The first call already frees
        every tracked resource, so the second call has nothing left to do
        -- skip it before touching makeCurrent()/doneCurrent(), since
        calling those again while the context is mid-teardown is unsafe
        and has been observed to crash natively when many widgets are
        torn down together.
        """
        if (
            not self._shader_textures
            and all(
                resource is None
                for resource in (
                    self._texture0,
                    self._vao,
                    self._vbo,
                    self._program,
                    self._fallback_program,
                )
            )
        ):
            return
        if not self.isValid():
            return
        self.makeCurrent()
        try:
            self._destroy_shader_textures()
            for attr in ("_texture0", "_vao", "_vbo"):
                resource = getattr(self, attr)
                if resource is not None:
                    try:
                        resource.destroy()
                    except Exception as exc:
                        logger.warning("Failed to release OpenGL %s: %s", attr, exc)
                    finally:
                        setattr(self, attr, None)

            # Shader programs are Python-owned, not QObject children, so
            # dropping these references destroys their wrappers while this
            # context is still current. initializeGL recompiles the selected
            # shader and fallback program for the next context.
            self._program = None
            self._fallback_program = None
        finally:
            self.doneCurrent()

    def closeEvent(self, event):
        self.cleanupGL()
        super().closeEvent(event)

    def _resolve_packaged_texture_path(self) -> Optional[Path]:
        """Resolves the canonical packaged ToroidAMP master artwork (RC-069-002: shared package-asset resolver)."""
        for rel in ("assets/images/ToroidAMP.png", "assets/branding/toroidamp_icon.png"):
            candidate = resolve_package_asset(rel)
            if candidate is not None:
                return candidate
        return None

    def _create_gl_texture_from_path(self, img_path: Path) -> Optional[QOpenGLTexture]:
        """Loads an image file into a mipmapped RGBA8888 QOpenGLTexture (requires current GL context)."""
        try:
            img = QImage(str(img_path))
            if not img.isNull():
                img = img.convertToFormat(QImage.Format.Format_RGBA8888)
                img = img.flipped() if hasattr(img, "flipped") else img.mirrored(False, True)
                tex = QOpenGLTexture(img)
                tex.setMinMagFilters(QOpenGLTexture.LinearMipMapLinear, QOpenGLTexture.Linear)
                tex.generateMipMaps()
                tex.setWrapMode(QOpenGLTexture.ClampToEdge)
                return tex
        except Exception as e:
            logger.warning(f"Failed to load GPU texture {img_path}: {e}")
        return None

    def _destroy_shader_textures(self) -> None:
        """Destroys any per-shader texture overrides (caller must hold current GL context)."""
        for slot, tex in list(self._shader_textures.items()):
            if tex is not None:
                try:
                    tex.destroy()
                except Exception as exc:
                    logger.warning("Failed to release shader texture slot %s: %s", slot, exc)
        self._shader_textures.clear()

    def _load_shader_textures(self, texture_paths: Dict[int, str]) -> None:
        """Replaces per-shader texture overrides from `// [textureN]` directives (current GL context)."""
        self._destroy_shader_textures()
        for slot, rel_path in texture_paths.items():
            resolved = resolve_package_asset(rel_path)
            if resolved is None:
                logger.warning("Shader texture slot %s asset not found: %s", slot, rel_path)
                continue
            tex = self._create_gl_texture_from_path(resolved)
            if tex is not None:
                self._shader_textures[slot] = tex

    def _load_packaged_texture(self):
        """Loads and uploads the packaged ToroidAMP master artwork to OpenGL texture."""
        target_img_path = self._resolve_packaged_texture_path()
        if target_img_path:
            self._texture0 = self._create_gl_texture_from_path(target_img_path)

    def _build_fallback_program(self):
        prog = QOpenGLShaderProgram()
        prog.addShaderFromSourceCode(QOpenGLShader.Vertex, VERTEX_SHADER_SOURCE)
        prog.addShaderFromSourceCode(QOpenGLShader.Fragment, FALLBACK_FRAG_SOURCE)
        if prog.link():
            self._fallback_program = prog
        else:
            logger.warning(f"Fallback shader link failed: {prog.log()}")

    def load_shader_file(self, file_path: Path) -> bool:
        if not file_path.exists():
            self.last_error_log = f"File not found: {file_path}"
            return False

        try:
            # utf-8-sig strips a leading BOM if present (some editors save
            # .frag files with one). A BOM left in raw_code would land
            # mid-source once classify_and_wrap_source prepends the
            # ToroidAMP header, and strict GLSL compilers (e.g. Mesa) treat
            # the stray byte sequence as an invalid token and fail to link,
            # even though lenient vendor drivers silently ignore it.
            with open(file_path, "r", encoding="utf-8-sig") as f:
                raw_code = f.read()
        except Exception as e:
            self.last_error_log = f"Failed to read file: {e}"
            return False

        wrapped_code, meta = classify_and_wrap_source(raw_code, file_path.stem)

        # GPU-AUDIO-005: a load targeting a DIFFERENT file than the one
        # currently active is a shader switch, not a hot reload — audio
        # bindings (manual or auto) must never leak from the previous
        # shader onto a same-named parameter in an unrelated one. A reload
        # of the same path (file_path == self.current_shader_path, or no
        # shader loaded yet) keeps the existing preserve-by-name behavior.
        is_shader_switch = (
            self.current_shader_path is not None and self.current_shader_path != file_path
        )
        if is_shader_switch:
            self.audio_bindings = {}

        if not self.isValid():
            # In headless mode or before showEvent, store metadata and parameters and return True
            self.metadata = meta
            self.current_shader_path = file_path
            self.active_shader_name = meta.name
            new_params = {}
            for p_name, param in meta.parameters.items():
                if p_name in self.current_params:
                    new_params[p_name] = self.current_params[p_name]
                else:
                    new_params[p_name] = param.default_value
            self.current_params = new_params
            self.shader_load_deferred = True
            return True

        self.shader_load_deferred = False
        self.makeCurrent()
        new_prog = QOpenGLShaderProgram()
        if not new_prog.addShaderFromSourceCode(QOpenGLShader.Vertex, VERTEX_SHADER_SOURCE):
            self.last_error_log = f"Vertex Error:\n{new_prog.log()}"
            return False

        if not new_prog.addShaderFromSourceCode(QOpenGLShader.Fragment, wrapped_code):
            self.last_error_log = f"Fragment Compile Error in {file_path.name}:\n{new_prog.log()}"
            if self._program is None:
                self.is_using_fallback = True
            return False

        if not new_prog.link():
            self.last_error_log = f"Shader Link Error in {file_path.name}:\n{new_prog.log()}"
            if self._program is None:
                self.is_using_fallback = True
            return False

        # Bind VAO and VBO to configure attribute buffer for this new program
        if self._vao and self._vbo:
            self._vao.bind()
            self._vbo.bind()
            new_prog.bind()
            new_prog.enableAttributeArray(0)
            new_prog.setAttributeBuffer(0, 0x1406, 0, 2, 0)
            new_prog.release()
            self._vbo.release()
            self._vao.release()

        # Update authoritative program and metadata only upon link success
        self._program = new_prog
        self.current_shader_path = file_path
        self._load_shader_textures(meta.texture_paths)

        # Filter parameters to only active uniforms present in the linked GPU program
        active_parameters = {}
        for p_name, param in meta.parameters.items():
            loc = new_prog.uniformLocation(p_name.encode("utf-8"))
            if loc != -1:
                active_parameters[p_name] = param

        filtered_meta = ShaderMetadata(
            name=meta.name,
            is_shadertoy_style=meta.is_shadertoy_style,
            description=meta.description,
            parameters=active_parameters,
            uses_texture=meta.uses_texture,
            texture_paths=dict(meta.texture_paths),
        )

        self.metadata = filtered_meta
        self.active_shader_name = meta.name
        self.last_error_log = ""
        self.is_using_fallback = False

        new_params = {}
        new_bindings = {}
        for p_name, param in active_parameters.items():
            if p_name in self.current_params:
                new_params[p_name] = self.current_params[p_name]
            else:
                new_params[p_name] = param.default_value

            if p_name in self.audio_bindings and param.param_type == "float":
                new_bindings[p_name] = self.audio_bindings[p_name]

        self.current_params = new_params
        self.audio_bindings = new_bindings

        return True

    def reload_current_shader(self) -> bool:
        if self.current_shader_path:
            return self.load_shader_file(self.current_shader_path)
        return False

    def update_audio_frame(self, frame: AudioFrame):
        self._current_audio_frame = frame

    def set_param_value(self, name: str, value: any):
        self.current_params[name] = value

    def reset_params(self):
        if self.metadata:
            for p_name, param in self.metadata.parameters.items():
                self.current_params[p_name] = param.default_value

    def paintGL(self):
        t0 = time.perf_counter()

        now = time.time()
        dt = now - self._last_frame_time
        self._last_frame_time = now
        self._frame_count += 1
        elapsed = now - self._start_time

        gl = self.context().functions()
        w = max(1, self.width())
        h = max(1, self.height())
        gl.glViewport(0, 0, w, h)
        gl.glClearColor(0.02, 0.02, 0.04, 1.0)
        gl.glClear(0x00004000)

        prog = self._program if (self._program and not self.is_using_fallback) else self._fallback_program
        if not prog or not prog.bind():
            return

        # Helper functions for robust standard OpenGL uniform binding
        def set_u_float(name_str: str, val: float):
            loc = prog.uniformLocation(name_str.encode("utf-8"))
            if loc != -1:
                gl.glUniform1f(loc, float(val))

        def set_u_int(name_str: str, val: int):
            loc = prog.uniformLocation(name_str.encode("utf-8"))
            if loc != -1:
                gl.glUniform1i(loc, int(val))

        def set_u_trigger(name_str: str, active: bool):
            """Uploads a trigger/beat uniform whether the shader authors it as int or float."""
            loc = prog.uniformLocation(name_str.encode("utf-8"))
            if loc != -1:
                # glUniform1i works for int and bool uniforms, glUniform1f works for float uniforms
                gl.glUniform1i(loc, 1 if active else 0)
                gl.glUniform1f(loc, 1.0 if active else 0.0)

        def set_u_vec2(name_str: str, x: float, y: float):
            loc = prog.uniformLocation(name_str.encode("utf-8"))
            if loc != -1:
                gl.glUniform2f(loc, float(x), float(y))

        def set_u_vec3(name_str: str, x: float, y: float, z: float):
            loc = prog.uniformLocation(name_str.encode("utf-8"))
            if loc != -1:
                gl.glUniform3f(loc, float(x), float(y), float(z))

        def set_u_array(name_str: str, arr: list, count: int):
            loc = prog.uniformLocation(name_str.encode("utf-8"))
            if loc != -1:
                gl.glUniform1fv(loc, count, list(arr))

        # Viewport & Timing
        set_u_vec2("u_resolution", float(w), float(h))
        set_u_float("u_time", float(elapsed))
        set_u_float("u_timeDelta", float(dt))
        set_u_int("u_frame", int(self._frame_count))

        set_u_vec3("iResolution", float(w), float(h), 1.0)
        set_u_float("iTime", float(elapsed))
        set_u_float("iTimeDelta", float(dt))
        set_u_int("iFrame", int(self._frame_count))

        frame = self._current_audio_frame
        if frame is not None:
            set_u_float("taRms", float(frame.rms))
            set_u_float("taPeak", float(frame.peak))
            set_u_float("taBass", float(frame.bass))
            set_u_float("taMids", float(frame.mids))
            set_u_float("taTreble", float(frame.treble))
            set_u_trigger("taBeat", frame.beat)
            set_u_trigger("taStrongBeat", frame.strong_beat)

            if len(frame.spectrum) == 64:
                set_u_array("taSpectrum", list(frame.spectrum), 64)

            if len(frame.waveform) == 128:
                set_u_array("taWaveform", list(frame.waveform), 128)
        else:
            set_u_float("taRms", 0.0)
            set_u_float("taPeak", 0.0)
            set_u_float("taBass", 0.0)
            set_u_float("taMids", 0.0)
            set_u_float("taTreble", 0.0)
            set_u_trigger("taBeat", False)
            set_u_trigger("taStrongBeat", False)
            set_u_array("taSpectrum", [0.0] * 64, 64)
            set_u_array("taWaveform", [0.0] * 128, 128)

        set_u_float("taBpm", 130.0)
        set_u_float("taBeatPhase", float((elapsed * 2.166) % 1.0))
        set_u_float("taBarPhase", float((elapsed * 0.541) % 1.0))

        # Musical beat compass tracker (driven purely by real AudioFrame beats)
        if frame is not None and frame.rms > 0.015:
            beat_now = bool(frame.beat or frame.strong_beat)
            if beat_now and not self._prev_beat_flag and (now - self._last_beat_time) >= 0.18:
                self._beat_count += 1
                self._last_beat_time = now
                self._beat_pulse = 1.35 if frame.strong_beat else 1.0
            self._prev_beat_flag = beat_now
        else:
            self._prev_beat_flag = False
        self._beat_pulse *= math.exp(-max(0.0, min(dt, 0.1)) * 6.0)
        set_u_int("taBeatCount", int(self._beat_count))
        set_u_float("taBeatPulse", float(self._beat_pulse))

        set_u_int("taAutoReact", 1 if self.auto_react else 0)

        # Dynamic Authoring Uniform Parameters (float, bool, color)
        param_meta_map = self.metadata.parameters if self.metadata else {}
        for p_name, p_val in self.current_params.items():
            meta_p = param_meta_map.get(p_name)
            p_type = meta_p.param_type if meta_p else "float"

            if p_type == "bool":
                b_int = 1 if (p_val is True or p_val == 1 or str(p_val).lower() in ("true", "1")) else 0
                set_u_int(p_name, b_int)
            elif p_type == "color":
                if isinstance(p_val, (tuple, list)) and len(p_val) == 3:
                    set_u_vec3(p_name, float(p_val[0]), float(p_val[1]), float(p_val[2]))
                elif isinstance(p_val, str):
                    from toroidamp.visualizers.gpu_compiler import hex_to_rgb_normalized
                    rgb = hex_to_rgb_normalized(p_val) or (1.0, 1.0, 1.0)
                    set_u_vec3(p_name, rgb[0], rgb[1], rgb[2])
                else:
                    set_u_vec3(p_name, 1.0, 1.0, 1.0)
            else:
                # Default float with optional audio parameter modulation
                try:
                    f_base = float(p_val)
                    if p_name in self.audio_bindings and frame is not None:
                        src_name, amount, bind_mode, _origin = self.audio_bindings[p_name]
                        audio_val = self._read_audio_source(src_name, frame)
                        lo = meta_p.min_value if meta_p is not None else None
                        hi = meta_p.max_value if meta_p is not None else None
                        f_final = self._apply_audio_modulation(f_base, audio_val, amount, bind_mode, lo, hi)
                    else:
                        f_final = f_base

                    set_u_float(p_name, f_final)
                except (ValueError, TypeError):
                    set_u_float(p_name, 0.0)

        tex0 = self._shader_textures.get(0) or self._texture0
        tex1 = self._shader_textures.get(1)
        if tex0 and tex0.isCreated():
            tex0.bind(0)
            set_u_int("taTexture0", 0)
        if tex1 and tex1.isCreated():
            tex1.bind(1)
            set_u_int("taTexture1", 1)

        self._vao.bind()
        gl.glDrawArrays(0x0004, 0, 6)
        self._vao.release()

        if tex1 and tex1.isCreated():
            tex1.release()
        if tex0 and tex0.isCreated():
            tex0.release()

        prog.release()

        t1 = time.perf_counter()
        render_ms = (t1 - t0) * 1000.0
        self.last_render_dt_ms = render_ms
        self.frame_times.append(render_ms)
        if len(self.frame_times) > 60:
            self.frame_times.pop(0)

        if dt > 0.0:
            current_instant_fps = 1.0 / dt
            self.last_fps = (self.last_fps * 0.9) + (current_instant_fps * 0.1)
