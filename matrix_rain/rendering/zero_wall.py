from __future__ import annotations

import pygame

from ..config import ScreenMetrics


def build_zero_wall(metrics: ScreenMetrics, zero_surface: pygame.Surface) -> pygame.Surface:
    """Build the reusable full-screen grid of zero glyphs."""
    wall = pygame.Surface((metrics.width, metrics.height)).convert()
    wall.fill((0, 0, 0))

    for row in range(metrics.first_row, metrics.first_row + metrics.row_count):
        y = metrics.y_for_row(row)
        for col in range(metrics.cols):
            x = metrics.x_for_col(col)
            wall.blit(zero_surface, (x, y))

    return wall
