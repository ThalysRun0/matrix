from __future__ import annotations

import queue
import sys
import threading
from typing import TextIO

from ..model import PacketEvent
from ..packet_parser import parse_tcpdump_line


class StdinPacketSource:
    """Read tcpdump text lines from a stream in a background thread."""

    def __init__(self, stream: TextIO | None = None, maxsize: int = 1000):
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue[PacketEvent] = queue.Queue(maxsize=maxsize)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.dropped_count = 0
        self.parse_failure_count = 0

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._read_loop,
            name="matrix-tcpdump-stdin",
            daemon=True,
        )
        self._thread.start()

    def _read_loop(self) -> None:
        for line in self._stream:
            if self._stop.is_set():
                break
            event = parse_tcpdump_line(line)
            if event is None:
                continue
            try:
                self._queue.put(event, block=False)
            except queue.Full:
                self.dropped_count += 1

    def drain(self, max_events: int = 256) -> list[PacketEvent]:
        events: list[PacketEvent] = []
        for _ in range(max_events):
            try:
                events.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return events

    def close(self) -> None:
        self._stop.set()
