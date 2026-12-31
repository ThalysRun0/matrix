from __future__ import annotations

from typing import Protocol

from ..model import PacketEvent


class PacketSource(Protocol):
    dropped_count: int
    parse_failure_count: int

    def start(self) -> None: ...

    def drain(self, max_events: int = 256) -> list[PacketEvent]: ...

    def close(self) -> None: ...
