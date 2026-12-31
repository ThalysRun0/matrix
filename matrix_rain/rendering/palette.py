from __future__ import annotations

from ..model import ColorId

PALETTE: dict[ColorId, tuple[int, int, int]] = {
    ColorId.HEAD: (220, 255, 220),
    ColorId.TCP: (0, 255, 0),
    ColorId.TCP6: (0, 255, 128),
    ColorId.UDP: (0, 200, 255),
    ColorId.UDP6: (80, 180, 255),
    ColorId.ARP: (128, 255, 0),
    ColorId.ICMP: (255, 220, 0),
    ColorId.ICMP6: (255, 180, 80),
    ColorId.OTHER: (128, 255, 128),
    ColorId.AMBIENT: (0, 220, 0),
    # Bright red cap used by the audio spectrum row at the top of the screen.
    ColorId.SPECTRUM: (255, 74, 74),
}
