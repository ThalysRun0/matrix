from __future__ import annotations

from pathlib import Path

from ..packet_parser import parse_tcpdump_line


class ReplayPacketSource:
    """Replay a text file containing tcpdump summaries."""

    def __init__(self, path: Path | str, loop: bool = False):
        self.path = Path(path)
        self.loop = loop
        self.dropped_count = 0
        self.parse_failure_count = 0
        self._events = []
        self._load()

    def _load(self) -> None:
        events = []
        for line in self.path.read_text().splitlines():
            event = parse_tcpdump_line(line)
            if event is not None:
                events.append(event)
            else:
                self.parse_failure_count += 1
        self._events = events

    def start(self) -> None:
        return None

    def drain(self, max_events: int = 256) -> list:
        if not self._events and self.loop:
            self._load()
        batch = self._events[:max_events]
        del self._events[:max_events]
        return batch

    def close(self) -> None:
        self._events.clear()
