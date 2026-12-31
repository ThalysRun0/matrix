from __future__ import annotations

from ..config import SourceConfig
from .dummy_source import DummyPacketSource
from .replay_source import ReplayPacketSource
from .stdin_source import StdinPacketSource
from .tcpdump_source import TcpdumpPacketSource


def build_source(config: SourceConfig):
    if config.kind == "stdin":
        return StdinPacketSource()
    if config.kind == "tcpdump":
        return TcpdumpPacketSource(config.interfaces)
    if config.kind == "dummy":
        return DummyPacketSource()
    if config.kind == "replay":
        if config.replay_file is None:
            raise ValueError("replay source requires replay_file")
        return ReplayPacketSource(config.replay_file, config.loop_replay)
    raise ValueError(f"unknown source kind: {config.kind}")
