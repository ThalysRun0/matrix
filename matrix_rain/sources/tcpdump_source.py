from __future__ import annotations

import subprocess

from .stdin_source import StdinPacketSource


class TcpdumpPacketSource(StdinPacketSource):
    """Start tcpdump directly and read its text output.

    Privileges/capabilities are intentionally handled outside this class.
    """

    def __init__(self, interfaces: tuple[str, ...] | list[str] = (), maxsize: int = 1000):
        super().__init__(maxsize=maxsize)
        self._interfaces = tuple(interfaces)
        self._process: subprocess.Popen[str] | None = None

    def start(self) -> None:
        command = ["tcpdump", "-l", "-nn", "-tt"]
        for interface in self._interfaces:
            command.extend(["-i", interface])

        self._process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        self._stream = self._process.stdout
        super().start()

    def close(self) -> None:
        super().close()
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self._process.kill()
