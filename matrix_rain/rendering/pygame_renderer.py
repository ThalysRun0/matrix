from __future__ import annotations

from pathlib import Path
from typing import Sequence

import pygame

from ..config import ScreenConfig, ScreenMetrics
from ..model import InputAction, MatrixSnapshot
from .palette import PALETTE
from .pygame_glyph_cache import PygameGlyphCache
from .zero_wall import build_zero_wall

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FONT_PATHS = [
    PROJECT_ROOT / "fonts" / "DejaVuSans.ttf",
    PROJECT_ROOT / "fonts" / "NotoSans-Regular.ttf",
    PROJECT_ROOT / "fonts" / "NotoSansCJK-Bold.ttc",
    PROJECT_ROOT / "fonts" / "NotoSansArabic-Regular.ttf",
    PROJECT_ROOT / "fonts" / "NotoSansHebrew-Regular.ttf",
]


class PygameMatrixRenderer:
    def __init__(self, bloom: bool = True):
        self.bloom_enabled = bloom
        self.screen: pygame.Surface | None = None
        self.metrics: ScreenMetrics | None = None
        self.glyph_cache: PygameGlyphCache | None = None

        self._zero_wall: pygame.Surface | None = None
        self._glow_canvas: pygame.Surface | None = None
        self._glyph_index = 0
        self._font_maps_ready = False
        self._debug = False

    def open(self, config: ScreenConfig) -> ScreenMetrics:
        pygame.init()
        pygame.display.set_caption("Matrix Rain Code")

        if config.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            width, height = self.screen.get_size()
        else:
            self.screen = pygame.display.set_mode((config.width, config.height))
            width, height = config.width, config.height

        self.metrics = ScreenMetrics.from_pixels(
            width,
            height,
            config.font_size,
            config.grid_sep,
        )

        self.glyph_cache = PygameGlyphCache(FONT_PATHS, config.font_size)
        self._glow_canvas = pygame.Surface(
            (self.metrics.width, self.metrics.height),
            pygame.SRCALPHA,
        ).convert_alpha()
        return self.metrics

    def pump_actions(self) -> list[InputAction]:
        actions: list[InputAction] = []

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                actions.append(InputAction("quit"))
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    actions.append(InputAction("quit"))
                elif event.key in (pygame.K_SPACE, pygame.K_p):
                    actions.append(InputAction("pause"))
                elif event.key == pygame.K_F3:
                    self._debug = not self._debug
                    actions.append(InputAction("toggle_debug"))

        return actions

    def prepare_resources(self, glyphs: Sequence[str], dt: float) -> float:
        assert self.glyph_cache is not None

        if not self._font_maps_ready:
            self.glyph_cache.build_font_maps(glyphs)
            self._font_maps_ready = True
            self._glyph_index = 0
            return 0.01

        # The loading wall can be drawn before the whole set is cached.
        self.glyph_cache.render_base_glyph("0")

        batch_size = 16
        self._glyph_index = self.glyph_cache.prepare_batch(
            glyphs,
            self._glyph_index,
            batch_size=batch_size,
        )
        return self._glyph_index / max(1, len(glyphs))

    def render_loading(self, progress: float) -> None:
        assert self.screen is not None
        assert self.glyph_cache is not None
        assert self.metrics is not None

        if self._zero_wall is None:
            from ..model import ColorId

            zero_surface = self.glyph_cache.get_colored_glyph(
                "0",
                PALETTE[ColorId.AMBIENT],
                brightness=1.0,
            )
            self._zero_wall = build_zero_wall(self.metrics, zero_surface)

        self.screen.blit(self._zero_wall, (0, 0))
        percent = round(max(0.0, min(1.0, progress)) * 100)
        pygame.display.set_caption(f"Matrix Rain — loading glyphs {percent:3d}%")

    def render(self, snapshot: MatrixSnapshot) -> None:
        assert self.screen is not None
        assert self.glyph_cache is not None
        assert self.metrics is not None
        assert self._glow_canvas is not None

        self.screen.fill((0, 0, 0))
        self._glow_canvas.fill((0, 0, 0, 0))

        for cell in snapshot.cells:
            if cell.brightness <= 0.02:
                continue

            rgb = PALETTE[cell.color_id]
            glyph = self.glyph_cache.get_colored_glyph(
                cell.glyph,
                rgb,
                cell.brightness,
            )
            x = self.metrics.x_for_col(cell.col)
            y = self.metrics.y_for_row(cell.row)
            self.screen.blit(glyph, (x, y))

            if self.bloom_enabled and cell.is_head:
                self._glow_canvas.blit(glyph, (x, y))

        if self.bloom_enabled:
            self._render_bloom()

        if self._debug:
            self._draw_debug(snapshot)

    def _render_bloom(self) -> None:
        assert self.screen is not None
        assert self._glow_canvas is not None
        assert self.metrics is not None

        width = max(1, self.metrics.width // 8)
        height = max(1, self.metrics.height // 8)
        small = pygame.transform.smoothscale(self._glow_canvas, (width, height))
        blur = pygame.transform.smoothscale(
            small,
            (self.metrics.width, self.metrics.height),
        )
        self.screen.blit(blur, (0, 0), special_flags=pygame.BLEND_ADD)

    def _draw_debug(self, snapshot: MatrixSnapshot) -> None:
        assert self.screen is not None
        lines = [
            f"events: {snapshot.stats.events_ingested}",
            f"dropped: {snapshot.stats.events_dropped_by_limit}",
            f"flows: {snapshot.stats.flow_count}",
            f"cells: {snapshot.stats.active_cell_count}",
            # f"intro: {snapshot.stats.intro_active}",
            # f"zero streams: {snapshot.stats.zero_stream_count}",
        ]
        font = pygame.font.Font(None, 22)
        for index, line in enumerate(lines):
            surface = font.render(line, True, (180, 255, 180))
            self.screen.blit(surface, (10, 10 + index * 22))

    def present(self) -> None:
        pygame.display.flip()

    def close(self) -> None:
        pygame.display.set_caption("Matrix Rain Code")
        pygame.quit()
