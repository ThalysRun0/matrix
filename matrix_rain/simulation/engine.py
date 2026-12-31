from __future__ import annotations

from ..model import CellSnapshot, ColorId, MatrixSnapshot, PacketEvent, SimulationStats
from .columns import ColumnAllocator
from .flow import Flow
from .grid import GridState
from .zero_intro import ZeroColumnStream


class MatrixSimulation:
    """Renderer-independent Matrix rain state."""

    def __init__(
        self,
        metrics,
        max_streams: int = 120,
        zero_intro_enabled: bool = True,
        zero_fade_duration: float = 1.6,
        zero_step_interval: float = 0.025,
    ):
        self.metrics = metrics
        self.max_streams = max(1, int(max_streams))
        self.zero_intro_enabled = zero_intro_enabled
        self.zero_fade_duration = zero_fade_duration
        self.zero_step_interval = zero_step_interval

        self.grid = GridState(metrics)
        self.columns = ColumnAllocator(metrics.cols)
        self.flows: dict[int, Flow] = {}
        self.zero_streams: list[ZeroColumnStream] = []

        self._next_id = 1
        self.events_ingested = 0
        self.events_dropped_by_limit = 0
        self.intro_active = False

    def start_zero_intro(self) -> None:
        """Fill the first simulation frame with zeros and start zero columns."""
        self.grid.clear()

        for row in range(
            self.metrics.first_row,
            self.metrics.first_row + self.metrics.row_count,
        ):
            for col in range(self.metrics.cols):
                self.grid.set_cell(
                    col=col,
                    row=row,
                    glyph="0",
                    color_id=ColorId.AMBIENT,
                    brightness=1.0,
                    age=0.0,
                    fade_duration=self.zero_fade_duration,
                )

        if self.zero_intro_enabled:
            self.zero_streams = [
                ZeroColumnStream(
                    col=col,
                    stream_id=-1000 - col,
                    step_interval=self.zero_step_interval,
                )
                for col in range(self.metrics.cols)
            ]
            self.intro_active = True

    def ingest(self, event: PacketEvent) -> None:
        self.events_ingested += 1

        if len(self.flows) >= self.max_streams:
            self.events_dropped_by_limit += 1
            return

        column = self.columns.acquire()
        flow = Flow.from_event(self._next_id, event, column)
        self._next_id += 1
        self.flows[flow.stream_id] = flow

    def ingest_all(self, events: list[PacketEvent]) -> None:
        for event in events:
            self.ingest(event)

    def update(self, dt: float) -> None:
        dt = max(0.0, min(float(dt), 0.1))

        # Age first; newly activated heads reset their own cell age.
        self.grid.update_aging(dt)

        for stream in self.zero_streams:
            stream.update(dt, self.grid)
        self.zero_streams = [stream for stream in self.zero_streams if stream.alive]

        dead_ids: list[int] = []
        for stream_id, flow in self.flows.items():
            flow.update(dt, self.grid)
            if not flow.alive:
                dead_ids.append(stream_id)

        for stream_id in dead_ids:
            flow = self.flows.pop(stream_id, None)
            if flow is not None:
                self.columns.release(flow.col)
                self.grid.release_stream(stream_id)

        self.intro_active = bool(self.zero_streams)

    def snapshot(self) -> MatrixSnapshot:
        cells = [
            CellSnapshot(
                col=col,
                row=row,
                glyph=cell.glyph,
                color_id=cell.color_id,
                brightness=cell.brightness,
                age=cell.age,
                is_head=cell.color_id == ColorId.HEAD,
                dirty=cell.dirty,
            )
            for col, row, cell in self.grid.visible_cells()
        ]

        return MatrixSnapshot(
            cols=self.metrics.cols,
            rows=self.metrics.row_count,
            cells=cells,
            stats=SimulationStats(
                flow_count=len(self.flows),
                intro_active=self.intro_active,
                active_cell_count=len(cells),
                events_ingested=self.events_ingested,
                events_dropped_by_limit=self.events_dropped_by_limit,
                zero_stream_count=len(self.zero_streams),
            ),
        )
