from pathlib import Path

from matrix_rain.model import ProtocolId
from matrix_rain.packet_parser import parse_tcpdump_line

SAMPLE_FILE = Path(__file__).resolve().parents[1] / "samples" / "tcpdump_sample.txt"


def test_parse_tcp_ipv4_without_truncating_address():
    event = parse_tcpdump_line(
        "1777655000.1 IP 192.168.1.10.51000 > 10.0.0.2.443: "
        "Flags [S], seq 1, win 64240, length 0"
    )

    assert event is not None
    assert event.protocol == ProtocolId.TCP
    assert event.source_address == "192.168.1.10"
    assert event.source_port == 51000
    assert event.destination_address == "10.0.0.2"
    assert event.destination_port == 443
    assert event.packet_length == 0
    assert event.summary_length > 0


def test_dns_line_is_not_forced_to_tcp():
    event = parse_tcpdump_line(
        "1777655001.2 IP 192.168.1.10.5353 > 224.0.0.251.5353: "
        "2 [0q] PTR (QU)? example.local. (94)"
    )

    assert event is not None
    assert event.source_address == "192.168.1.10"
    assert event.source_port == 5353
    assert event.protocol in {ProtocolId.IP_OTHER, ProtocolId.UDP}


def test_parse_ipv6():
    event = parse_tcpdump_line(
        "1777655002.3 IP6 2001:db8::1.51000 > 2001:db8::2.443: "
        "Flags [P.], seq 1:101, length 100"
    )

    assert event is not None
    assert event.protocol == ProtocolId.TCP6
    assert event.source_address == "2001:db8::1"
    assert event.source_port == 51000
    assert event.destination_address == "2001:db8::2"
    assert event.destination_port == 443
    assert event.packet_length == 100


def test_parse_arp_direction():
    event = parse_tcpdump_line(
        "1777655003.4 ARP, Request who-has 192.168.1.1 tell 192.168.1.10, length 28"
    )

    assert event is not None
    assert event.protocol == ProtocolId.ARP
    assert event.source_address == "192.168.1.10"
    assert event.destination_address == "192.168.1.1"
    assert event.packet_length == 28


def test_parse_icmp_without_ports():
    event = parse_tcpdump_line(
        "1777655004.5 IP 192.168.1.1 > 192.168.1.10: "
        "ICMP echo request, id 1, seq 1, length 64"
    )

    assert event is not None
    assert event.protocol == ProtocolId.ICMP
    assert event.source_address == "192.168.1.1"
    assert event.destination_address == "192.168.1.10"
    assert event.source_port is None
    assert event.destination_port is None


def test_invalid_and_empty_lines_return_none():
    assert parse_tcpdump_line("") is None
    assert parse_tcpdump_line("   \n") is None
    assert parse_tcpdump_line("this is not a packet summary") is None


def test_sample_file_contains_parseable_events():
    lines = SAMPLE_FILE.read_text().splitlines()
    events = [event for line in lines if (event := parse_tcpdump_line(line)) is not None]

    assert len(events) >= 5
    assert {event.protocol for event in events} >= {
        ProtocolId.TCP,
        ProtocolId.TCP6,
        ProtocolId.ARP,
        ProtocolId.ICMP,
    }
