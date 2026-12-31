from matrix_rain.config import ScreenMetrics
from matrix_rain.model import PacketEvent, ProtocolId
from matrix_rain.simulation.engine import MatrixSimulation


def make_metrics():
    return ScreenMetrics.from_pixels(320, 240, 18, 1)


def make_tcp_event(index: int = 0) -> PacketEvent:
    return PacketEvent(
        protocol=ProtocolId.TCP,
        source_address=f"192.168.1.{10 + index}",
        source_port=40000 + index,
        destination_address="10.0.0.2",
        destination_port=443,
        packet_length=120,
        summary_length=120,
        raw_line=f"dummy {index}",
    )


def test_packet_event_creates_flow():
    simulation = MatrixSimulation(make_metrics(), max_streams=10)
    simulation.ingest(make_tcp_event())

    assert len(simulation.flows) == 1
    snapshot = simulation.snapshot()
    assert snapshot.stats.flow_count == 1
    assert snapshot.stats.events_ingested == 1


def test_flow_limit_drops_extra_events():
    simulation = MatrixSimulation(make_metrics(), max_streams=2)

    for index in range(5):
        simulation.ingest(make_tcp_event(index))

    assert len(simulation.flows) == 2
    assert simulation.events_dropped_by_limit == 3
    assert simulation.snapshot().stats.events_dropped_by_limit == 3


def test_flow_moves_and_creates_head_cell():
    simulation = MatrixSimulation(make_metrics(), max_streams=10)
    simulation.ingest(make_tcp_event())
    flow = next(iter(simulation.flows.values()))
    initial_row = flow.row

    # A few steps are enough to move into the visible area without advancing
    # past the short test screen.
    for _ in range(6):
        simulation.update(0.05)

    assert flow.row > initial_row
    assert any(cell.is_head for cell in simulation.snapshot().cells)


def test_dead_flow_releases_column():
    simulation = MatrixSimulation(make_metrics(), max_streams=10)
    simulation.ingest(make_tcp_event())
    flow_id, flow = next(iter(simulation.flows.items()))
    column = flow.col
    used_before = simulation.columns.usage[column]

    flow.alive = False
    simulation.update(0.016)

    assert flow_id not in simulation.flows
    assert simulation.columns.usage[column] == max(0, used_before - 1)


def test_aging_reduces_brightness():
    simulation = MatrixSimulation(make_metrics(), max_streams=10)
    simulation.grid.set_cell(0, 0, "0", "AMBIENT", brightness=1.0, fade_duration=1.0)

    simulation.update(0.5)
    cell = simulation.grid.get(0, 0)

    assert cell is not None
    assert 0.0 < cell.brightness < 1.0

    # The engine clamps a single dt, so advance in normal frame-sized steps.
    for _ in range(15):
        simulation.update(0.1)

    assert simulation.grid.get(0, 0) is None
