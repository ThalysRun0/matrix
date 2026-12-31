from __future__ import annotations

import random


class ColumnAllocator:
    """Weighted column selection with usage counts released when flows end."""

    def __init__(self, column_count: int):
        self.column_count = max(1, column_count)
        self.usage = [0] * self.column_count

    def acquire(self) -> int:
        weights = [1.0 / (1 + count) for count in self.usage]
        column = random.choices(range(self.column_count), weights=weights, k=1)[0]
        self.usage[column] += 1
        return column

    def release(self, column: int) -> None:
        if 0 <= column < self.column_count and self.usage[column] > 0:
            self.usage[column] -= 1
