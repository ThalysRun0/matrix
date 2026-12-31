from .dummy_renderer import DummyMatrixRenderer

__all__ = ["DummyMatrixRenderer", "build_renderer"]


def build_renderer(config):
    if config.backend == "dummy":
        return DummyMatrixRenderer()
    if config.backend == "pygame":
        from .pygame_renderer import PygameMatrixRenderer

        return PygameMatrixRenderer(bloom=config.bloom)
    if config.backend == "gl":
        from .gl_renderer import GLMatrixRenderer

        return GLMatrixRenderer(bloom=config.bloom)
    raise ValueError(f"unknown renderer backend: {config.backend}")
