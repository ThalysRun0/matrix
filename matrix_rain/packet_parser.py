from __future__ import annotations

import re

from .model import PacketEvent, ProtocolId

_IPV4 = r"\d{1,3}(?:\.\d{1,3}){3}"

TCP4_RE = re.compile(
    rf"(?<![A-Za-z0-9.])IP\s+"
    rf"(?P<src>{_IPV4})\.(?P<sport>\d{{1,5}})\s+>\s+"
    rf"(?P<dst>{_IPV4})\.(?P<dport>\d{{1,5}}):"
)

TCP6_RE = re.compile(
    r"IP6\s+"
    r"(?P<src>[0-9a-fA-F:]+)\.(?P<sport>\d{1,5})\s+>\s+"
    r"(?P<dst>[0-9a-fA-F:]+)\.(?P<dport>\d{1,5}):"
)

ARP_RE = re.compile(
    rf"ARP\b.*?who-has\s+(?P<dst>{_IPV4})\s+tell\s+(?P<src>{_IPV4})",
    re.IGNORECASE,
)

ICMP4_RE = re.compile(
    rf"(?<![A-Za-z0-9.])IP\s+"
    rf"(?P<src>{_IPV4})\s+>\s+"
    rf"(?P<dst>{_IPV4}):\s+ICMP",
    re.IGNORECASE,
)

LENGTH_RE = re.compile(r"\blength\s+(?P<length>\d+)\b", re.IGNORECASE)
TIMESTAMP_RE = re.compile(r"^\s*(?P<ts>\d+(?:\.\d+)?)")


def _parse_timestamp(line: str) -> float | None:
    match = TIMESTAMP_RE.match(line)
    return float(match.group("ts")) if match else None


def _parse_packet_length(line: str) -> int | None:
    match = LENGTH_RE.search(line)
    return int(match.group("length")) if match else None


def _classify_ipv4_transport(line: str) -> ProtocolId:
    upper = line.upper()
    if "FLAGS [" in upper or re.search(r"\bTCP\b", upper):
        return ProtocolId.TCP
    if re.search(r"\bUDP\b", upper):
        return ProtocolId.UDP
    if "ICMP" in upper:
        return ProtocolId.ICMP
    return ProtocolId.IP_OTHER


def _classify_ipv6_transport(line: str) -> ProtocolId:
    upper = line.upper()
    if "FLAGS [" in upper or re.search(r"\bTCP\b", upper):
        return ProtocolId.TCP6
    if re.search(r"\bUDP\b", upper):
        return ProtocolId.UDP6
    if "ICMP6" in upper or "ICMPV6" in upper:
        return ProtocolId.ICMP6
    return ProtocolId.IP_OTHER


def parse_tcpdump_line(line: str) -> PacketEvent | None:
    """Parse one tcpdump text summary.

    Returns ``None`` for lines that should not create a Matrix flow. The old
    catch-all ``.*`` regex created low-value flows for every tcpdump line.
    """
    line = line.rstrip("\r\n")
    if not line.strip():
        return None

    timestamp = _parse_timestamp(line)
    packet_length = _parse_packet_length(line)

    if arp := ARP_RE.search(line):
        return PacketEvent(
            protocol=ProtocolId.ARP,
            source_address=arp.group("src"),
            source_port=None,
            destination_address=arp.group("dst"),
            destination_port=None,
            packet_length=packet_length,
            summary_length=len(line),
            raw_line=line,
            timestamp=timestamp,
        )

    if icmp := ICMP4_RE.search(line):
        return PacketEvent(
            protocol=ProtocolId.ICMP,
            source_address=icmp.group("src"),
            source_port=None,
            destination_address=icmp.group("dst"),
            destination_port=None,
            packet_length=packet_length,
            summary_length=len(line),
            raw_line=line,
            timestamp=timestamp,
        )

    if tcp6 := TCP6_RE.search(line):
        return PacketEvent(
            protocol=_classify_ipv6_transport(line),
            source_address=tcp6.group("src"),
            source_port=int(tcp6.group("sport")),
            destination_address=tcp6.group("dst"),
            destination_port=int(tcp6.group("dport")),
            packet_length=packet_length,
            summary_length=len(line),
            raw_line=line,
            timestamp=timestamp,
        )

    if tcp4 := TCP4_RE.search(line):
        return PacketEvent(
            protocol=_classify_ipv4_transport(line),
            source_address=tcp4.group("src"),
            source_port=int(tcp4.group("sport")),
            destination_address=tcp4.group("dst"),
            destination_port=int(tcp4.group("dport")),
            packet_length=packet_length,
            summary_length=len(line),
            raw_line=line,
            timestamp=timestamp,
        )

    return None
