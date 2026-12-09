"""
ToroidAMP - Chaos Attractors Visualizer (Strange Attractors + Cosmic Nebula + Sine Scroller)

Musical Thesis:
Six iconic strange attractors (Lorenz, Rössler, Aizawa, Thomas, Clifford, De Jong)
warp their phase-space parameters to bass, orbit in true 3D perspective with mids,
leave glowing persistent spectral filaments on treble, morph between chaotic systems
on musical phrase boundaries (strong_beat), and drive a neon demoscene sine-scroller
("FUCK THE SYSTEMS! EMBRACE CHAOS TO BRING ORDER!") across a deep cosmic nebula.
"""

from __future__ import annotations

import math
from typing import List, Tuple

import numpy as np
import pygame

from ..analysis.audio_frame import AudioFrame
from .base import Visualizer


# Attractor definitions adapted from caos.html
_ATTRACTORS = [
    {
        "id": "lorenz",
        "name": "LORENZ",
        "eq": "dx/dt = s(y-x)  |  dy/dt = x(r-z)-y  |  dz/dt = xy-bz",
        "params": (10.0, 28.0, 2.667, 0.0),
        "mod": (0.35, 1.4, 0.12, 0.0),
        "scale": 0.048,
        "center": (0.0, 0.0, 25.0),
        "dt": 0.0055,
        "pitch": 0.14,
        "dist": 4.35,
        "palette": ((167, 139, 250), (34, 211, 238), (244, 114, 182)),
    },
    {
        "id": "rossler",
        "name": "ROSSLER",
        "eq": "dx/dt = -(y+z)  |  dy/dt = x+ay  |  dz/dt = b+z(x-c)",
        "params": (0.2, 0.2, 5.7, 0.0),
        "mod": (0.02, 0.03, 0.35, 0.0),
        "scale": 0.082,
        "center": (0.0, 0.0, 7.0),
        "dt": 0.017,
        "pitch": 0.42,
        "dist": 4.35,
        "palette": ((251, 191, 36), (251, 113, 133), (249, 115, 22)),
    },
    {
        "id": "aizawa",
        "name": "AIZAWA",
        "eq": "dx/dt = (z-b)x-dy  |  dy/dt = dx+(z-b)y  |  dz/dt = c+az-z^3/3...",
        "params": (0.95, 0.7, 0.6, 3.5),
        "mod": (0.018, 0.018, 0.025, 0.08),
        "scale": 0.78,
        "center": (0.0, 0.0, 0.0),
        "dt": 0.010,
        "pitch": 0.20,
        "dist": 4.35,
        "palette": ((163, 230, 53), (45, 212, 191), (232, 121, 249)),
    },
    {
        "id": "thomas",
        "name": "THOMAS",
        "eq": "dx/dt = sin(y)-bx  |  dy/dt = sin(z)-by  |  dz/dt = sin(x)-bz",
        "params": (0.19, 0.0, 0.0, 0.0),
        "mod": (0.022, 0.0, 0.0, 0.0),
        "scale": 0.28,
        "center": (0.0, 0.0, 0.0),
        "dt": 0.048,
        "pitch": 0.18,
        "dist": 4.35,
        "palette": ((147, 197, 253), (196, 181, 253), (224, 242, 254)),
    },
    {
        "id": "clifford",
        "name": "CLIFFORD",
        "eq": "x' = sin(ay)+c*cos(ax)  |  y' = sin(bx)+d*cos(by)",
        "params": (-1.4, 1.6, 1.0, 0.7),
        "mod": (0.11, 0.11, 0.07, 0.07),
        "scale": 0.56,
        "center": (0.0, 0.0, 0.0),
        "dt": 0.0,
        "pitch": 0.18,
        "dist": 2.45,
        "palette": ((251, 146, 60), (239, 68, 68), (253, 224, 71)),
    },
    {
        "id": "dejong",
        "name": "DE JONG",
        "eq": "x' = sin(ay)-cos(bx)  |  y' = sin(cx)-cos(dy)",
        "params": (-2.24, 0.43, -0.65, -2.43),
        "mod": (0.11, 0.11, 0.07, 0.07),
        "scale": 0.62,
        "center": (-0.85, 0.45, 0.0),
        "dt": 0.0,
        "pitch": 0.18,
        "dist": 2.45,
        "palette": ((34, 211, 238), (244, 114, 182), (163, 230, 53)),
    },
]

_SCROLLER_TEXT = "FUCK THE SYSTEMS!   EMBRACE CHAOS TO BRING ORDER!   "


class ChaosAttractorsVisualizer(Visualizer):
    """
    Real-time strange attractor particle cloud with persistent glowing trails,
    procedural cosmic nebula backdrop, closed spectral ring, and a neon
    demoscene sine-wave scroller.
    """

    def __init__(self, width: int = 640, height: int = 480):
        self.w = max(10, width)
        self.h = max(10, height)
        self._rng = np.random.default_rng(1963)

        # Particle count tuned for silky < 4ms software rendering
        self._n_pts = 2600
        self._attr_idx = 0
        self._time = 0.0
        self._attr_age = 0.0
        self._switch_flash = 0.0
        self._beat_pulse = 0.0

        # Smooth camera orbit
        self._yaw = 0.6
        self._pitch = _ATTRACTORS[0]["pitch"]
        self._pitch_target = _ATTRACTORS[0]["pitch"]
        self._dist = _ATTRACTORS[0]["dist"]
        self._dist_target = _ATTRACTORS[0]["dist"]

        # Smoothed audio envelopes
        self._bass = 0.0
        self._mids = 0.0
        self._treble = 0.0
        self._rms = 0.0

        # Particle phase-space coordinates (N,) float32 + color index (N,) uint8
        self._x = np.zeros(self._n_pts, dtype=np.float32)
        self._y = np.zeros(self._n_pts, dtype=np.float32)
        self._z = np.zeros(self._n_pts, dtype=np.float32)
        self._seed_t = self._rng.random(self._n_pts).astype(np.float32)

        # Low-res nebula & persistent trail buffers (cheap demoscene trick!)
        self._neb_w = 128
        self._neb_h = 72
        self._neb_surf = pygame.Surface((self._neb_w, self._neb_h))
        gx = np.linspace(-1.4, 1.4, self._neb_w, dtype=np.float32)
        gy = np.linspace(-0.9, 0.9, self._neb_h, dtype=np.float32)
        self._gx, self._gy = np.meshgrid(gx, gy)  # shape (H, W)
        self._gr = np.sqrt(self._gx * self._gx + self._gy * self._gy)
        self._ga = np.arctan2(self._gy, self._gx)

        # Starfield points in normalized [0, 1] space
        self._star_n = 75
        self._star_x = self._rng.random(self._star_n).astype(np.float32)
        self._star_y = self._rng.random(self._star_n).astype(np.float32)
        self._star_phase = self._rng.random(self._star_n).astype(np.float32) * math.tau
        self._star_speed = 1.2 + self._rng.random(self._star_n).astype(np.float32) * 2.4

        # Trail accumulation buffer (scaled to viewport aspect, max 480px wide)
        self._trail_w = 480
        self._trail_h = 270
        self._trail_surf: pygame.Surface | None = None
        self._fade_surf: pygame.Surface | None = None

        # Scroller state & glyph cache
        self._scroll_x = 0.0
        self._glyph_font_size = 0
        self._glyph_cache: dict[str, Tuple[pygame.Surface, pygame.Surface]] = {}
        self._glyph_advances: List[Tuple[str, int]] = []
        self._scroller_total_w = 1
        self._badge_font: pygame.font.Font | None = None
        self._badge_surf: pygame.Surface | None = None
        self._updated_this_frame = False

        self._rebuild_buffers()
        self._seed_attractor(0)

    def get_id(self) -> str:
        return "chaos_attractors"

    def get_name(self) -> str:
        return "Chaos Attractors"

    def resize(self, width: int, height: int) -> None:
        nw = max(10, int(width))
        nh = max(10, int(height))
        if nw != self.w or nh != self.h:
            self.w = nw
            self.h = nh
            self._rebuild_buffers()

    def _rebuild_buffers(self) -> None:
        aspect = self.w / max(1, self.h)
        tw = min(480, max(240, self.w))
        th = max(135, int(round(tw / max(0.5, aspect))))
        if self._trail_surf is None or tw != self._trail_w or th != self._trail_h:
            self._trail_w, self._trail_h = tw, th
            self._trail_surf = pygame.Surface((tw, th))
            self._trail_surf.fill((0, 0, 0))
            self._fade_surf = pygame.Surface((tw, th))
            self._fade_surf.fill((224, 224, 232))

        # Rebuild scroller glyph cache when viewport height changes noticeably
        target_font_sz = max(16, min(42, int(self.h * 0.044)))
        if abs(target_font_sz - self._glyph_font_size) >= 3 or not self._glyph_cache:
            self._build_scroller_cache(target_font_sz)
            self._rebuild_badge()

    def _build_scroller_cache(self, font_size: int) -> None:
        if not pygame.font.get_init():
            pygame.font.init()
        self._glyph_font_size = font_size
        font = pygame.font.SysFont("consolas,dejavusansmono,monospace", font_size, bold=True)
        self._badge_font = pygame.font.SysFont(
            "consolas,dejavusansmono,monospace", max(11, int(font_size * 0.48)), bold=True
        )
        self._glyph_cache.clear()
        self._glyph_advances.clear()

        cfg = _ATTRACTORS[self._attr_idx]
        c_glow = cfg["palette"][1]
        c_core = (248, 250, 255)

        total = 0
        for ch in _SCROLLER_TEXT:
            if ch not in self._glyph_cache:
                core = font.render(ch, True, c_core)
                gw, gh = core.get_size()
                glow_raw = font.render(ch, True, c_glow)
                pad = max(3, font_size // 7)
                halo = pygame.Surface((gw + pad * 2, gh + pad * 2), pygame.SRCALPHA)
                for ox, oy in ((-pad, 0), (pad, 0), (0, -pad), (0, pad), (-pad // 2, -pad // 2), (pad // 2, pad // 2)):
                    glow_raw.set_alpha(95)
                    halo.blit(glow_raw, (pad + ox, pad + oy))
                self._glyph_cache[ch] = (halo, core)
            adv = self._glyph_cache[ch][1].get_width() + max(1, font_size // 14)
            self._glyph_advances.append((ch, adv))
            total += adv
        self._scroller_total_w = max(1, total)

    def _rebuild_badge(self) -> None:
        if self._badge_font is None:
            return
        cfg = _ATTRACTORS[self._attr_idx]
        label = f"{cfg['name']}  //  {cfg['eq']}"
        self._badge_surf = self._badge_font.render(label, True, cfg["palette"][1])

    def _seed_attractor(self, idx: int) -> None:
        self._attr_idx = idx % len(_ATTRACTORS)
        cfg = _ATTRACTORS[self._attr_idx]
        aid = cfg["id"]
        n = self._n_pts
        r = self._rng

        if aid == "lorenz":
            self._x = (r.random(n) * 2.0 - 1.0).astype(np.float32) * 12.0
            self._y = (r.random(n) * 2.0 - 1.0).astype(np.float32) * 15.0
            self._z = (15.0 + r.random(n) * 20.0).astype(np.float32)
        elif aid == "rossler":
            self._x = (r.random(n) * 2.0 - 1.0).astype(np.float32) * 6.0
            self._y = (r.random(n) * 2.0 - 1.0).astype(np.float32) * 6.0
            self._z = (r.random(n) * 4.0).astype(np.float32)
        elif aid == "thomas":
            self._x = (r.random(n) * 2.0 - 1.0).astype(np.float32) * 2.0
            self._y = (r.random(n) * 2.0 - 1.0).astype(np.float32) * 2.0
            self._z = (r.random(n) * 2.0 - 1.0).astype(np.float32) * 2.0
        elif aid == "aizawa":
            th = r.random(n) * math.tau
            ph = np.arccos(r.random(n) * 2.0 - 1.0)
            rr = 0.6 * np.cbrt(r.random(n))
            self._x = (rr * np.sin(ph) * np.cos(th) + 0.1).astype(np.float32)
            self._y = (rr * np.sin(ph) * np.sin(th)).astype(np.float32)
            self._z = (rr * np.cos(ph)).astype(np.float32)
        else:
            # Clifford / De Jong 2D maps — warm up 8 iterations so silk filaments
            # appear immediately at full scale instead of starting as a dot cloud.
            self._x = (r.random(n) * 2.0 - 1.0).astype(np.float32) * 1.2
            self._y = (r.random(n) * 2.0 - 1.0).astype(np.float32) * 1.2
            self._z = np.zeros(n, dtype=np.float32)
            p0, p1, p2, p3 = cfg["params"]
            for _ in range(8):
                if aid == "clifford":
                    nx = np.sin(p0 * self._y) + p2 * np.cos(p0 * self._x)
                    ny = np.sin(p1 * self._x) + p3 * np.cos(p1 * self._y)
                else:
                    nx = np.sin(p0 * self._y) - np.cos(p1 * self._x)
                    ny = np.sin(p2 * self._x) - np.cos(p3 * self._y)
                self._x, self._y = nx.astype(np.float32), ny.astype(np.float32)

        self._pitch_target = cfg["pitch"]
        self._dist_target = cfg["dist"]
        self._attr_age = 0.0
        self._switch_flash = 1.0

        # Refresh scroller halo & badge colors for new attractor
        if self._glyph_font_size > 0:
            self._build_scroller_cache(self._glyph_font_size)
            self._rebuild_badge()

    def _step_attractor(self, dt: float) -> None:
        cfg = _ATTRACTORS[self._attr_idx]
        aid = cfg["id"]
        p0, p1, p2, p3 = cfg["params"]
        m0, m1, m2, m3 = cfg["mod"]

        # Bass bends the attractor's bifurcation parameters
        k = self._bass * 1.15
        q0 = p0 + m0 * k
        q1 = p1 + m1 * k
        q2 = p2 + m2 * k
        q3 = p3 + m3 * k

        # Silence = calm slow-motion laminar drift; music = energetic flow
        energy_speed = 0.35 + self._rms * 0.95 + self._mids * 0.95
        x, y, z = self._x, self._y, self._z

        if aid == "clifford":
            nx = np.sin(q0 * y) + q2 * np.cos(q0 * x)
            ny = np.sin(q1 * x) + q3 * np.cos(q1 * y)
            # Exact discrete map iteration avoids contracting the attractor toward origin
            x[:] = nx
            y[:] = ny
            z.fill(0.0)
        elif aid == "dejong":
            nx = np.sin(q0 * y) - np.cos(q1 * x)
            ny = np.sin(q2 * x) - np.cos(q3 * y)
            x[:] = nx
            y[:] = ny
            z.fill(0.0)
        else:
            # 2 substeps for ODE stability
            h = np.float32(cfg["dt"] * energy_speed * (dt * 60.0) * 0.5)
            for _ in range(2):
                if aid == "lorenz":
                    dx = q0 * (y - x)
                    dy = x * (q1 - z) - y
                    dz = x * y - q2 * z
                elif aid == "rossler":
                    dx = -(y + z)
                    dy = x + q0 * y
                    dz = q1 + z * (x - q2)
                elif aid == "aizawa":
                    r2 = x * x + y * y
                    dx = (z - q1) * x - q3 * y
                    dy = q3 * x + (z - q1) * y
                    dz = q2 + q0 * z - (z * z * z) / 3.0 - r2 * (1.0 + 0.25 * z) + 0.1 * z * x * x * x
                else:  # thomas
                    dx = np.sin(y) - q0 * x
                    dy = np.sin(z) - q0 * y
                    dz = np.sin(x) - q0 * z
                x += dx * h
                y += dy * h
                z += dz * h

        # Reseed any escaped trajectories safely back into basin
        mag2 = x * x + y * y + z * z
        bad = (~np.isfinite(mag2)) | (mag2 > 25000.0)
        if np.any(bad):
            cnt = int(np.sum(bad))
            x[bad] = (self._rng.random(cnt) * 2.0 - 1.0).astype(np.float32) * 1.5
            y[bad] = (self._rng.random(cnt) * 2.0 - 1.0).astype(np.float32) * 1.5
            z[bad] = (cfg["center"][2] + (self._rng.random(cnt) * 2.0 - 1.0) * 1.5).astype(np.float32)

    def update(self, frame: AudioFrame, dt: float) -> None:
        dt = max(0.001, min(dt, 0.05))
        self._time += dt
        self._attr_age += dt

        # Smooth audio envelopes
        a = 1.0 - math.exp(-dt * 12.0)
        self._bass += (frame.bass - self._bass) * a
        self._mids += (frame.mids - self._mids) * a
        self._treble += (frame.treble - self._treble) * a
        self._rms += (frame.rms - self._rms) * a

        if frame.strong_beat:
            self._beat_pulse = 1.25
        elif frame.beat:
            self._beat_pulse = max(self._beat_pulse, 0.75)
        self._beat_pulse *= math.exp(-dt * 6.5)
        self._switch_flash *= math.exp(-dt * 3.2)

        # Cycle strange attractors on musical phrase boundaries (or gentle timer during ambient/silence)
        should_switch = (self._attr_age >= 11.0 and frame.strong_beat) or (self._attr_age >= 18.0)
        if should_switch:
            self._seed_attractor(self._attr_idx + 1)

        # Orbit camera smoothly with mids; 2D maps (dt == 0) sway gently face-on
        # instead of spinning 90 deg edge-on into a flat sliver.
        cam_k = 1.0 - math.exp(-dt * 3.5)
        if _ATTRACTORS[self._attr_idx]["dt"] == 0.0:
            sway_target = math.sin(self._time * (0.45 + self._mids * 0.35)) * 0.38
            self._yaw += (sway_target - self._yaw) * cam_k
        else:
            self._yaw += dt * (0.20 + self._mids * 0.65)
        self._pitch += (self._pitch_target - self._pitch) * cam_k
        self._dist += (self._dist_target - self._dist) * cam_k

        # Advance chaotic system
        self._step_attractor(dt)

        # Advance neon sine-scroller
        scroll_speed = (68.0 + self._rms * 95.0 + self._mids * 55.0) * (self.w / 640.0)
        self._scroll_x = (self._scroll_x + scroll_speed * dt) % self._scroller_total_w
        self._updated_this_frame = True

    def _render_nebula(self, target: pygame.Surface) -> None:
        cfg = _ATTRACTORS[self._attr_idx]
        c0 = np.array(cfg["palette"][0], dtype=np.float32)
        c1 = np.array(cfg["palette"][1], dtype=np.float32)
        c2 = np.array(cfg["palette"][2], dtype=np.float32)

        t = self._time * 0.35
        gx, gy = self._gx, self._gy

        # Two-octave trig nebula plasma (vectorized NumPy on 128x72 -> ~0.3ms!)
        w1 = np.sin(gx * 2.4 + t + np.cos(gy * 2.1 - t * 0.7))
        w2 = np.cos(gy * 3.1 - t * 0.8 + np.sin(gx * 2.7 + t * 0.5))
        n = 0.5 + 0.25 * (w1 + w2)
        n2 = 0.5 + 0.5 * np.sin(self._gr * 3.8 - t * 1.1 + self._ga * 2.0)

        vignette = np.clip(1.15 - self._gr * 0.68, 0.12, 1.0)
        energy = 0.22 + 0.26 * self._rms + 0.10 * self._beat_pulse

        # Compose RGB (H, W, 3) -> transpose to (W, H, 3) for pygame.surfarray
        r_ch = (8.0 + (c0[0] * n * 0.55 + c1[0] * n2 * 0.35 + c2[0] * (n * n2) * 0.50) * energy) * vignette
        g_ch = (6.0 + (c0[1] * n * 0.55 + c1[1] * n2 * 0.35 + c2[1] * (n * n2) * 0.50) * energy) * vignette
        b_ch = (18.0 + (c0[2] * n * 0.55 + c1[2] * n2 * 0.35 + c2[2] * (n * n2) * 0.50) * energy) * vignette

        rgb = np.empty((self._neb_w, self._neb_h, 3), dtype=np.uint8)
        rgb[:, :, 0] = np.clip(r_ch.T, 0, 255)
        rgb[:, :, 1] = np.clip(g_ch.T, 0, 255)
        rgb[:, :, 2] = np.clip(b_ch.T, 0, 255)

        pygame.surfarray.blit_array(self._neb_surf, rgb)
        scaled = pygame.transform.smoothscale(self._neb_surf, (self.w, self.h))
        target.blit(scaled, (0, 0))

        # Twinkling deep-space stars
        t_now = self._time
        for i in range(self._star_n):
            tw = 0.45 + 0.55 * math.sin(t_now * float(self._star_speed[i]) + float(self._star_phase[i]))
            bright = int(90 + tw * (120 + self._treble * 45))
            sx = int(self._star_x[i] * self.w)
            sy = int(self._star_y[i] * self.h)
            target.fill((bright, bright, min(255, bright + 25)), (sx, sy, 2, 2))

    def _render_attractor_trails(self, target: pygame.Surface) -> None:
        if self._trail_surf is None or self._fade_surf is None:
            return

        # Fade previous trail frame smoothly (multiplicative decay)
        decay_val = int(218 + min(26, self._rms * 22))
        if self._switch_flash > 0.25:
            decay_val = 175
        self._fade_surf.fill((decay_val, decay_val, min(248, decay_val + 4)))
        self._trail_surf.blit(self._fade_surf, (0, 0), special_flags=pygame.BLEND_RGB_MULT)

        cfg = _ATTRACTORS[self._attr_idx]
        cx0, cy0, cz0 = cfg["center"]
        sc = cfg["scale"]

        # Center & scale in 3D phase space
        px = (self._x - cx0) * sc
        py = (self._y - cy0) * sc
        pz = (self._z - cz0) * sc

        # 3D camera rotation (yaw then pitch)
        cy, sy = math.cos(self._yaw), math.sin(self._yaw)
        cx, sx = math.cos(self._pitch), math.sin(self._pitch)

        x1 = cy * px + sy * pz
        z1 = -sy * px + cy * pz
        y1 = cx * py - sx * z1
        z2 = sx * py + cx * z1

        # True 3D perspective projection
        dist = self._dist - self._bass * 0.45 - self._beat_pulse * 0.18
        zz = np.maximum(z2 + dist, 0.45)
        fov = 1.75
        aspect = self._trail_w / max(1, self._trail_h)

        nx = (x1 * fov) / (zz * aspect)
        ny = (y1 * fov) / zz

        sx_arr = ((nx * 0.5 + 0.5) * self._trail_w).astype(np.int32)
        sy_arr = ((1.0 - (ny * 0.5 + 0.5)) * self._trail_h).astype(np.int32)

        valid = (sx_arr >= 1) & (sx_arr < self._trail_w - 1) & (sy_arr >= 1) & (sy_arr < self._trail_h - 1)
        vx = sx_arr[valid]
        vy = sy_arr[valid]
        vt = self._seed_t[valid]
        vdepth = np.clip(2.4 / zz[valid], 0.45, 1.35)

        if vx.size > 0:
            c0 = np.array(cfg["palette"][0], dtype=np.float32)
            c1 = np.array(cfg["palette"][1], dtype=np.float32)
            c2 = np.array(cfg["palette"][2], dtype=np.float32)

            phase = (vt + self._time * 0.08 + self._mids * 0.25) % 1.0
            w0 = np.clip(1.0 - np.abs(phase - 0.15) * 2.5, 0.0, 1.0)
            w1 = np.clip(1.0 - np.abs(phase - 0.50) * 2.5, 0.0, 1.0)
            w2 = np.clip(1.0 - np.abs(phase - 0.85) * 2.5, 0.0, 1.0)
            wsum = np.maximum(w0 + w1 + w2, 0.001)

            boost = (0.70 + 0.55 * self._rms + 0.35 * self._beat_pulse) * vdepth
            pr = np.clip(((c0[0] * w0 + c1[0] * w1 + c2[0] * w2) / wsum) * boost, 0, 255).astype(np.uint16)
            pg = np.clip(((c0[1] * w0 + c1[1] * w1 + c2[1] * w2) / wsum) * boost, 0, 255).astype(np.uint16)
            pb = np.clip(((c0[2] * w0 + c1[2] * w1 + c2[2] * w2) / wsum) * boost, 0, 255).astype(np.uint16)

            # Fast additive splat into trail surfarray (2x2 emissive kernel on bright particles)
            arr = pygame.surfarray.pixels3d(self._trail_surf)
            arr[vx, vy, 0] = np.minimum(255, arr[vx, vy, 0].astype(np.uint16) + pr).astype(np.uint8)
            arr[vx, vy, 1] = np.minimum(255, arr[vx, vy, 1].astype(np.uint16) + pg).astype(np.uint8)
            arr[vx, vy, 2] = np.minimum(255, arr[vx, vy, 2].astype(np.uint16) + pb).astype(np.uint8)

            # Subtle 1px emissive halo neighbor for richness
            hr = (pr >> 1)
            hg = (pg >> 1)
            hb = (pb >> 1)
            arr[vx + 1, vy, 0] = np.minimum(255, arr[vx + 1, vy, 0].astype(np.uint16) + hr).astype(np.uint8)
            arr[vx + 1, vy, 1] = np.minimum(255, arr[vx + 1, vy, 1].astype(np.uint16) + hg).astype(np.uint8)
            arr[vx + 1, vy, 2] = np.minimum(255, arr[vx + 1, vy, 2].astype(np.uint16) + hb).astype(np.uint8)
            del arr

        # Additive upscale onto full viewport
        upscaled = pygame.transform.smoothscale(self._trail_surf, (self.w, self.h))
        target.blit(upscaled, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def _render_spectral_ring(self, target: pygame.Surface, frame: AudioFrame) -> None:
        cfg = _ATTRACTORS[self._attr_idx]
        cx, cy = self.w * 0.5, self.h * 0.5
        r0 = min(self.w, self.h) * (0.37 + self._bass * 0.025)
        spec = frame.spectrum
        n_spec = len(spec)
        if n_spec == 0:
            return

        segs = 96
        pts = []
        for i in range(segs):
            t = i / segs
            a = t * math.tau + self._time * 0.12
            # Symmetric bilateral mapping -> 100% closed & continuous!
            u = abs(t * 2.0 - 1.0)
            s_val = spec[min(n_spec - 1, int(u * (n_spec - 1)))]
            rr = r0 + (s_val * s_val) * r0 * 0.24
            pts.append((int(cx + math.cos(a) * rr), int(cy + math.sin(a) * rr)))

        if len(pts) >= 3:
            c_ring = cfg["palette"][1]
            c_halo = cfg["palette"][0]
            pygame.draw.polygon(target, c_halo, pts, 3)
            pygame.draw.polygon(target, c_ring, pts, 1)

    def _render_scroller(self, target: pygame.Surface) -> None:
        if not self._glyph_advances:
            return

        base_y = int(self.h * 0.84)
        wave_amp = max(6.0, self.h * (0.022 + self._bass * 0.022 + self._beat_pulse * 0.012))
        wave_freq = 0.014 * (640.0 / max(200, self.w))
        wave_phase = self._time * (3.2 + self._mids * 2.6)

        # Draw enough copies to seamlessly cover the entire viewport width
        x_cursor = -self._scroll_x
        while x_cursor < self.w + 40:
            for ch, adv in self._glyph_advances:
                if -50 <= x_cursor <= self.w + 20 and ch != " ":
                    halo, core = self._glyph_cache[ch]
                    y_off = math.sin(x_cursor * wave_freq + wave_phase) * wave_amp
                    gx = int(x_cursor)
                    gy = int(base_y + y_off - core.get_height() * 0.5)
                    pad = (halo.get_width() - core.get_width()) // 2
                    target.blit(halo, (gx - pad, gy - pad), special_flags=pygame.BLEND_RGB_ADD)
                    target.blit(core, (gx, gy))
                x_cursor += adv
                if x_cursor > self.w + 60:
                    break

        # Subtle top-left attractor telemetry badge (fades gently when quiet)
        if self._badge_surf is not None:
            pad_x = max(10, int(self.w * 0.02))
            pad_y = max(8, int(self.h * 0.025))
            target.blit(self._badge_surf, (pad_x, pad_y))

    def render(self, surface: pygame.Surface, frame: AudioFrame, dt: float) -> None:
        w, h = surface.get_size()
        if w != self.w or h != self.h:
            self.resize(w, h)

        # ToroidAMP's UI hosts call render(surface, frame, dt) directly without
        # a separate update() pass; advance simulation here unless update() ran.
        if not self._updated_this_frame:
            self.update(frame, dt)
        self._updated_this_frame = False

        self._render_nebula(surface)
        self._render_attractor_trails(surface)
        self._render_spectral_ring(surface, frame)
        self._render_scroller(surface)
