from __future__ import annotations

from ..model import ColorId, ProtocolId

PROTOCOL_COLORS = {
    ProtocolId.TCP: ColorId.TCP,
    ProtocolId.TCP6: ColorId.TCP6,
    ProtocolId.UDP: ColorId.UDP,
    ProtocolId.UDP6: ColorId.UDP6,
    ProtocolId.ARP: ColorId.ARP,
    ProtocolId.ICMP: ColorId.ICMP,
    ProtocolId.ICMP6: ColorId.ICMP6,
    ProtocolId.IP_OTHER: ColorId.OTHER,
    ProtocolId.UNKNOWN: ColorId.OTHER,
}
