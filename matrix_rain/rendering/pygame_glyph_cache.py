from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import pygame
import pygame.freetype
from fontTools.ttLib import TTCollection, TTFont


class PygameGlyphCache:
    """White base glyph cache plus bounded colored/brightness variants."""

    def __init__(self, font_paths: Sequence[str | Path], size: int):
        self.font_paths = [Path(path) for path in font_paths if Path(path).exists()]
        self.missing_paths = [Path(path) for path in font_paths if not Path(path).exists()]
        self.size = size

        pygame.freetype.init()
        self.fonts = [pygame.freetype.Font(str(path), size) for path in self.font_paths]

        self.base_cache: dict[str, pygame.Surface] = {}
        self.colored_cache: dict[tuple[str, tuple[int, int, int], int], pygame.Surface] = {}
        self.font_cmaps: list[set[int]] = []
        self.char_font_map: dict[str, int] = {}
        self.glyphs_to_prepare: tuple[str, ...] = ()

    def build_font_maps(self, glyphs: Iterable[str] | None = None) -> None:
        if glyphs is not None:
            self.glyphs_to_prepare = tuple(glyphs)

        self.font_cmaps = []
        for path in self.font_paths:
            codepoints: set[int] = set()

            if path.suffix.lower() == ".ttc":
                collection = TTCollection(str(path), lazy=True)
                try:
                    for font in collection.fonts:
                        for table in font["cmap"].tables:
                            codepoints.update(table.cmap.keys())
                finally:
                    close = getattr(collection, "close", None)
                    if callable(close):
                        close()
            else:
                font = TTFont(str(path), lazy=True)
                try:
                    for table in font["cmap"].tables:
                        codepoints.update(table.cmap.keys())
                finally:
                    font.close()

            self.font_cmaps.append(codepoints)

        self.char_font_map = {}
        for char in self.glyphs_to_prepare:
            codepoint = ord(char)
            font_index = next(
                (index for index, cmap in enumerate(self.font_cmaps) if codepoint in cmap),
                0,
            )
            self.char_font_map[char] = font_index

    def render_base_glyph(self, char: str) -> pygame.Surface:
        cached = self.base_cache.get(char)
        if cached is not None:
            return cached

        font_index = self.char_font_map.get(char, 0)
        if font_index >= len(self.fonts):
            font_index = 0

        surface, _rect = self.fonts[font_index].render(char, (255, 255, 255))
        surface = surface.convert_alpha()
        self.base_cache[char] = surface
        return surface

    def prepare_batch(self, glyphs: Sequence[str], start: int, batch_size: int = 16) -> int:
        end = min(len(glyphs), start + batch_size)
        for char in glyphs[start:end]:
            self.render_base_glyph(char)
        return end

    def get_colored_glyph(
        self,
        char: str,
        rgb: tuple[int, int, int],
        brightness: float,
        levels: int = 12,
    ) -> pygame.Surface:
        brightness = max(0.0, min(1.0, float(brightness)))
        level = max(0, min(levels - 1, int(brightness * levels)))
        key = (char, rgb, level)

        cached = self.colored_cache.get(key)
        if cached is not None:
            return cached

        base = self.render_base_glyph(char)
        alpha = int(round(255 * (level + 1) / levels))

        colored = base.copy()
        tint = pygame.Surface(colored.get_size(), pygame.SRCALPHA)
        tint.fill((rgb[0], rgb[1], rgb[2], alpha))
        colored.blit(tint, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

        self.colored_cache[key] = colored
        return colored

    def clear_colored_cache(self) -> None:
        self.colored_cache.clear()
