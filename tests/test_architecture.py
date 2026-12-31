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
