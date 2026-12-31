from __future__ import annotations

from ..model import PacketEvent, ProtocolId


class DummyPacketSource:
    """Deterministic synthetic packet source for demos, tests, and benchmarks."""

    def __init__(self, events_per_drain: int = 3):
        self.events_per_drain = events_per_drain
        self.dropped_count = 0
        self.parse_failure_count = 0
        self._counter = 0

    def start(self) -> None:
        return None

    def _next_event(self) -> PacketEvent:
        i = self._counter
        self._counter += 1
        kind = i % 5

        if kind == 0:
            return PacketEvent(
                protocol=ProtocolId.TCP,
                source_address=f"192.168.1.{20 + (i % 180)}",
                source_port=20000 + (i % 40000),
                destination_address="10.0.0.2",
                destination_port=443,
                packet_length=80 + (i % 900),
                summary_length=100 + (i % 120),
                raw_line=f"dummy tcp {i}",
            )
        if kind == 1:
            return PacketEvent(
                protocol=ProtocolId.UDP,
                source_address=f"192.168.1.{10 + (i % 200)}",
                source_port=5353,
                destination_address="224.0.0.251",
                destination_port=5353,
                packet_length=94,
                summary_length=94,
                raw_line=f"dummy udp {i}",
            )
        if kind == 2:
            return PacketEvent(
                protocol=ProtocolId.TCP6,
                source_address="2001:db8::1",
                source_port=40000 + (i % 20000),
                destination_address="2001:db8::2",
                destination_port=443,
                packet_length=120,
                summary_length=110,
                raw_line=f"dummy tcp6 {i}",
            )
        if kind == 3:
            return PacketEvent(
                protocol=ProtocolId.ARP,
                source_address="192.168.1.10",
                source_port=None,
                destination_address="192.168.1.1",
                destination_port=None,
                packet_length=28,
                summary_length=74,
                raw_line=f"dummy arp {i}",
            )
        return PacketEvent(
            protocol=ProtocolId.ICMP,
            source_address="192.168.1.1",
            source_port=None,
            destination_address="192.168.1.10",
            destination_port=None,
            packet_length=64,
            summary_length=85,
            raw_line=f"dummy icmp {i}",
        )

    def drain(self, max_events: int = 256) -> list[PacketEvent]:
        count = min(self.events_per_drain, max_events)
        return [self._next_event() for _ in range(count)]

    def close(self) -> None:
        return None
