from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import freetype
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FONT_PATHS = [
    PROJECT_ROOT / "fonts" / "DejaVuSans.ttf",
    PROJECT_ROOT / "fonts" / "NotoSans-Regular.ttf",
    PROJECT_ROOT / "fonts" / "NotoSansCJK-Bold.ttc",
    PROJECT_ROOT / "fonts" / "NotoSansArabic-Regular.ttf",
    PROJECT_ROOT / "fonts" / "NotoSansHebrew-Regular.ttf",
]


@dataclass(frozen=True)
class AtlasGlyph:
    char: str
    u0: float
    v_top: float
    u1: float
    v_bottom: float
    width: int
    height: int
    bearing_x: int
    bearing_y: int
    advance: int


class GLGlyphAtlas:
    """Simple shelf-packed FreeType glyph atlas with one RED/alpha texture."""

    def __init__(self, glyphs, pixel_size: int, atlas_size: int = 2048):
        self.glyphs = list(dict.fromkeys(glyphs))
        self.pixel_size = pixel_size
        self.atlas_width = atlas_size
        self.atlas_height = atlas_size
        self.padding = 2

        existing_paths = [path for path in FONT_PATHS if path.exists()]
        self.faces = [freetype.Face(str(path)) for path in existing_paths]
        for face in self.faces:
            face.set_pixel_sizes(0, pixel_size)

        self.pixels = np.zeros((self.atlas_height, self.atlas_width), dtype=np.uint8)
        self.glyphs_uv: dict[str, AtlasGlyph] = {}
        self._pack()

    def _face_for_char(self, char: str):
        codepoint = ord(char)
        for face in self.faces:
            if face.get_char_index(codepoint) != 0:
                return face
        return self.faces[0]

    def _pack(self) -> None:
        x = self.padding
        y = self.padding
        row_height = 0

        for char in self.glyphs:
            face = self._face_for_char(char)
            face.load_char(char, freetype.FT_LOAD_RENDER)
            bitmap = face.glyph.bitmap

            width = int(bitmap.width)
            height = int(bitmap.rows)
            pitch = int(bitmap.pitch)

            if width == 0 or height == 0:
                # Spaces and a few symbols can have empty bitmaps.
                self.glyphs_uv[char] = AtlasGlyph(
                    char=char,
                    u0=0.0,
                    v_top=0.0,
                    u1=0.0,
                    v_bottom=0.0,
                    width=0,
                    height=0,
                    bearing_x=face.glyph.bitmap_left,
                    bearing_y=face.glyph.bitmap_top,
                    advance=face.glyph.advance.x,
                )
                continue

            if x + width + self.padding >= self.atlas_width:
                x = self.padding
                y += row_height + self.padding
                row_height = 0

            if y + height + self.padding >= self.atlas_height:
                raise RuntimeError("GL glyph atlas is full; increase atlas_size")

            bitmap_array = np.array(bitmap.buffer, dtype=np.uint8).reshape(height, pitch)
            self.pixels[y : y + height, x : x + width] = bitmap_array[:, :width]

            # The atlas is uploaded without a vertical flip. These V values
            # address the original top-left FreeType rows in GL bottom-origin UVs.
            u0 = x / self.atlas_width
            u1 = (x + width) / self.atlas_width
            v_top = 1.0 - y / self.atlas_height
            v_bottom = 1.0 - (y + height) / self.atlas_height

            self.glyphs_uv[char] = AtlasGlyph(
                char=char,
                u0=u0,
                v_top=v_top,
                u1=u1,
                v_bottom=v_bottom,
                width=width,
                height=height,
                bearing_x=face.glyph.bitmap_left,
                bearing_y=face.glyph.bitmap_top,
                advance=face.glyph.advance.x,
            )

            x += width + self.padding
            row_height = max(row_height, height)

        # Flip once for OpenGL's bottom-origin texture row convention.
        self.pixels = np.flipud(self.pixels).copy()

    def get(self, char: str) -> AtlasGlyph:
        return self.glyphs_uv.get(char) or self.glyphs_uv.get("0")
