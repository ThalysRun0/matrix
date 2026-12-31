from __future__ import annotations


def scale_value(value: float, source_range: tuple[float, float], target_range: tuple[float, float]) -> float:
    source_min, source_max = source_range
    target_min, target_max = target_range

    if source_min > source_max:
        source_min, source_max = source_max, source_min
    if target_min > target_max:
        target_min, target_max = target_max, target_min

    if source_max == source_min:
        return target_min

    clamped = max(source_min, min(value, source_max))
    ratio = (clamped - source_min) / (source_max - source_min)
    return target_min + ratio * (target_max - target_min)
