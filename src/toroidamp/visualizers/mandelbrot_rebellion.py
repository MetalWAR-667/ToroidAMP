"""
ToroidAMP - Production Official GPU Visualizer Descriptor (Mandelbrot Rebellion)
"""

import math
from pathlib import Path
from typing import Optional

from ..analysis.audio_frame import AudioFrame
from ..resources import resolve_package_asset
from .base import Visualizer
from .gpu_compiler import ShaderMetadata, parse_shader_parameters


class MandelbrotRebellionVisualizer(Visualizer):
    """
    Production descriptor and CPU fallback representation for ToroidAMP's
    official GPU visualizer: Mandelbrot Rebellion (GPU).
    """

    def __init__(self, width: int = 640, height: int = 480):
        self.w = max(10, width)
        self.h = max(10, height)
        self._shader_path = self._resolve_shader_path()
        self._metadata: Optional[ShaderMetadata] = None
        self._phase = 0.0
        self._load_metadata()

    def get_id(self) -> str:
        return "mandelbrot_rebellion"

    def get_name(self) -> str:
        return "Mandelbrot Rebellion (GPU)"

    def is_gpu(self) -> bool:
        return True

    def is_retina_only(self) -> bool:
        return False

    def get_shader_path(self) -> Optional[Path]:
        return self._shader_path

    def get_metadata(self) -> Optional[ShaderMetadata]:
        return self._metadata

    def _resolve_shader_path(self) -> Optional[Path]:
        return resolve_package_asset("assets/official_shaders/mandelbrot_rebellion.frag")

    def _load_metadata(self):
        if self._shader_path and self._shader_path.exists():
            try:
                with open(self._shader_path, "r", encoding="utf-8-sig") as f:
                    code = f.read()
                params = parse_shader_parameters(code)
                self._metadata = ShaderMetadata(
                    name="Mandelbrot Rebellion",
                    is_shadertoy_style=False,
                    description="Official ToroidAMP GPU Visualizer (Mandelbrot Deep-Zoom & Rebellion Quotes)",
                    parameters=params,
                    uses_texture=False,
                )
            except Exception:
                pass

    def resize(self, width: int, height: int) -> None:
        self.w = max(10, width)
        self.h = max(10, height)

    def update(self, frame: AudioFrame, dt: float) -> None:
        self._phase += dt * (0.6 + frame.mids * 1.2)

    def render(self, surface, frame: AudioFrame, dt: float) -> None:
        import pygame

        self.update(frame, dt)
        surface.fill((6, 5, 16))
        w, h = surface.get_size()
        cx, cy = w // 2, h // 2
        rad = min(w, h) * 0.28 * (1.0 + frame.bass * 0.16)

        # Cardioid silhouette fallback when rendered without OpenGL
        pts = []
        for i in range(64):
            t = (i / 64.0) * math.tau + self._phase * 0.25
            r = rad * (1.0 - math.cos(t)) * 0.65
            pts.append((int(cx + math.cos(t) * r + rad * 0.25), int(cy + math.sin(t) * r)))
        if len(pts) >= 3:
            pygame.draw.polygon(surface, (0, 229, 255), pts, 2)
        pygame.draw.circle(surface, (255, 30, 142), (int(cx - rad * 0.55), cy), max(4, int(rad * 0.28)), 2)
