from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ProtocolId(str, Enum):
    TCP = "TCP"
    TCP6 = "TCP6"
    UDP = "UDP"
    UDP6 = "UDP6"
    ARP = "ARP"
    ICMP = "ICMP"
    ICMP6 = "ICMP6"
    IP_OTHER = "IP_OTHER"
    UNKNOWN = "UNKNOWN"


class ColorId(str, Enum):
    HEAD = "HEAD"
    TCP = "TCP"
    TCP6 = "TCP6"
    UDP = "UDP"
    UDP6 = "UDP6"
    ARP = "ARP"
    ICMP = "ICMP"
    ICMP6 = "ICMP6"
    OTHER = "OTHER"
    AMBIENT = "AMBIENT"
    SPECTRUM = "SPECTRUM"


@dataclass(frozen=True)
class PacketEvent:
    protocol: ProtocolId
    source_address: str | None
    source_port: int | None
    destination_address: str | None
    destination_port: int | None
    packet_length: int | None
    summary_length: int
    raw_line: str
    timestamp: float | None = None


@dataclass(frozen=True)
class CellSnapshot:
    col: int
    row: int
    glyph: str
    color_id: ColorId
    brightness: float
    age: float
    is_head: bool
    dirty: bool = True


@dataclass(frozen=True)
class SimulationStats:
    flow_count: int = 0
    intro_active: bool = False
    active_cell_count: int = 0
    events_ingested: int = 0
    events_dropped_by_limit: int = 0
    zero_stream_count: int = 0


@dataclass(frozen=True)
class MatrixSnapshot:
    cols: int
    rows: int
    cells: list[CellSnapshot] = field(default_factory=list)
    stats: SimulationStats = field(default_factory=SimulationStats)


@dataclass(frozen=True)
class InputAction:
    kind: str
    width: int | None = None
    height: int | None = None
