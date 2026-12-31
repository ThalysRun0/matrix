import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "matrix_rain"


def read(relative_path: str) -> str:
    return (PKG / relative_path).read_text()


def test_simulation_has_no_graphics_or_source_imports():
    for path in (PKG / "simulation").rglob("*.py"):
        text = path.read_text()
        assert "import pygame" not in text
        assert "from pygame" not in text
        assert "import OpenGL" not in text
        assert "from OpenGL" not in text
        assert "matrix_rain.sources" not in text
        assert "matrix_rain.rendering" not in text
        assert "import subprocess" not in text
        assert "import sys" not in text


def test_sources_have_no_graphics_or_simulation_imports():
    for path in (PKG / "sources").rglob("*.py"):
        text = path.read_text()
        assert "import pygame" not in text
        assert "from pygame" not in text
        assert "import OpenGL" not in text
        assert "from OpenGL" not in text
        assert "matrix_rain.simulation" not in text
        assert "matrix_rain.rendering" not in text


def test_renderers_do_not_import_packet_sources_or_parser():
    for path in (PKG / "rendering").rglob("*.py"):
        text = path.read_text()
        assert "matrix_rain.sources" not in text
        assert "packet_parser" not in text
        assert "import subprocess" not in text


def test_model_has_no_framework_imports():
    text = (PKG / "model.py").read_text()
    assert "import pygame" not in text
    assert "import OpenGL" not in text
    assert "import threading" not in text
    assert "import subprocess" not in text


def _imported_modules(relative_path: str) -> list[str]:
    tree = ast.parse((PKG / relative_path).read_text())
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def _has_root(modules: list[str], root: str) -> bool:
    return any(m == root or m.startswith(root + ".") for m in modules)


def test_audio_analyzer_is_pure_numpy():
    modules = _imported_modules("audio/analyzer.py")
    assert not _has_root(modules, "sounddevice")
    assert not _has_root(modules, "pygame")
    assert not _has_root(modules, "OpenGL")
    assert not any("simulation" in m for m in modules)
    assert not any("rendering" in m for m in modules)


def test_audio_capture_has_no_graphics_imports():
    modules = _imported_modules("audio/capture.py")
    assert not _has_root(modules, "pygame")
    assert not _has_root(modules, "OpenGL")
    # sounddevice is allowed here (lazily imported inside start()).


def test_audio_engine_does_not_import_capture_or_hardware():
    modules = _imported_modules("simulation/audio_engine.py")
    assert not _has_root(modules, "sounddevice")
    assert not _has_root(modules, "pygame")
    assert not _has_root(modules, "OpenGL")
    assert not any(m.endswith("audio.capture") for m in modules)
    assert not any(m.endswith("audio.devices") for m in modules)
    # The simulation may only depend on the audio *data model*, not capture.
    audio_imports = [m for m in modules if "audio" in m]
    assert all(m.endswith("audio.model") for m in audio_imports)


def test_audio_devices_module_does_not_import_graphics():
    modules = _imported_modules("audio/devices.py")
    assert not _has_root(modules, "pygame")
    assert not _has_root(modules, "OpenGL")
