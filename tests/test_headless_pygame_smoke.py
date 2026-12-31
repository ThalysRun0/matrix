import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from matrix_rain.config import ScreenConfig
from matrix_rain.glyph_catalog import GLYPHS
from matrix_rain.rendering.pygame_renderer import PygameMatrixRenderer
from matrix_rain.simulation.engine import MatrixSimulation
from matrix_rain.sources.dummy_source import DummyPacketSource


def test_pygame_loading_wall_and_simulation_frames():
    config = ScreenConfig(width=320, height=240, font_size=18)
    renderer = PygameMatrixRenderer(bloom=True)

    try:
        metrics = renderer.open(config)

        progress = 0.0
        for _ in range(120):
            progress = renderer.prepare_resources(GLYPHS, 1.0 / 60.0)
            if progress >= 1.0:
                break

        assert progress >= 1.0
        renderer.render_loading(progress)
        renderer.present()
        assert renderer._zero_wall is not None

        simulation = MatrixSimulation(metrics, max_streams=20)
        simulation.start_zero_intro()
        source = DummyPacketSource(events_per_drain=4)

        for frame in range(60):
            simulation.ingest_all(source.drain(8))
            simulation.update(1.0 / 60.0)
            renderer.render(simulation.snapshot())
            renderer.present()

        assert renderer.screen is not None
    finally:
        renderer.close()
