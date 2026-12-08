"""
ToroidAMP - Production Official GPU Visualizer Descriptor (Octonion Rebel)
"""

import math
from pathlib import Path
from typing import Optional

from ..analysis.audio_frame import AudioFrame
from ..resources import resolve_package_asset
from .base import Visualizer
from .gpu_compiler import ShaderMetadata, parse_shader_parameters, parse_shader_textures


class OctonionLovecraftVisualizer(Visualizer):
    """
    Production descriptor and CPU fallback representation for ToroidAMP's
    official GPU visualizer: Octonion Rebel (Lovecraft Tribute).
    """

    def __init__(self, width: int = 640, height: int = 480):
        self.w = max(10, width)
        self.h = max(10, height)
        self._shader_path = self._resolve_shader_path()
        self._metadata: Optional[ShaderMetadata] = None
        self._angle = 0.0
        self._load_metadata()

    def get_id(self) -> str:
        return "octonion_lovecraft"

    def get_name(self) -> str:
        return "Octonion Rebel (GPU)"

    def is_gpu(self) -> bool:
        return True

    def is_retina_only(self) -> bool:
        return False

    def get_shader_path(self) -> Optional[Path]:
        return self._shader_path

    def get_metadata(self) -> Optional[ShaderMetadata]:
        return self._metadata

    def _resolve_shader_path(self) -> Optional[Path]:
        return resolve_package_asset("assets/official_shaders/octonion_lovecraft.frag")

    def _load_metadata(self):
        if self._shader_path and self._shader_path.exists():
            try:
                with open(self._shader_path, "r", encoding="utf-8-sig") as f:
                    code = f.read()
                params = parse_shader_parameters(code)
                textures = parse_shader_textures(code)
                self._metadata = ShaderMetadata(
                    name="Octonion Rebel",
                    is_shadertoy_style=False,
                    description="Official ToroidAMP GPU Visualizer (Lovecraft Tribute)",
                    parameters=params,
                    uses_texture=True,
                    texture_paths=textures,
                )
            except Exception:
                pass

    def resize(self, width: int, height: int) -> None:
        self.w = max(10, width)
        self.h = max(10, height)

    def update(self, frame: AudioFrame, dt: float) -> None:
        self._angle += dt * (0.35 + frame.mids * 0.9)

    def render(self, surface, frame: AudioFrame, dt: float) -> None:
        # Lightweight CPU fallback if rendered without an OpenGL context
        import pygame

        surface.fill((6, 5, 14))
        w, h = surface.get_size()
        cx, cy = w // 2, h // 2
        rad = min(w, h) * 0.34 * (1.0 + frame.bass * 0.18)

        pts = []
        for i in range(8):
            a = self._angle + i * (math.tau / 8.0)
            pts.append((int(cx + math.cos(a) * rad), int(cy + math.sin(a) * rad)))

        for i in range(8):
            pygame.draw.line(surface, (0, 240, 255), pts[i], pts[(i + 3) % 8], 2)
            pygame.draw.line(surface, (217, 27, 255), pts[i], pts[(i + 2) % 8], 1)
        pygame.draw.circle(surface, (57, 255, 136), (cx, cy), max(4, int(rad * 0.55)), 2)
