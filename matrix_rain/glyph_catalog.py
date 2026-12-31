from __future__ import annotations

import glyphes

GLYPH_SETS = {
    "matrix_default": (
        glyphes.languages["digits"]
        + glyphes.languages["katakana"]
        + glyphes.languages["symbols"]
        + glyphes.languages["ascii"]
    ),
    "ascii": glyphes.languages["ascii"] + glyphes.languages["digits"],
    "digits": glyphes.languages["digits"],
    "katakana": glyphes.languages["katakana"] + glyphes.languages["digits"],
}

DEFAULT_GLYPH_SET = "matrix_default"
GLYPHS: tuple[str, ...] = tuple(GLYPH_SETS[DEFAULT_GLYPH_SET])
