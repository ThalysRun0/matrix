# Matrix Network Rain

A Matrix-style glyph rain driven by `tcpdump` summaries.

The active application is now split into:

- `matrix_rain/sources/` — stdin, direct `tcpdump`, replay, and dummy packet sources
- `matrix_rain/packet_parser.py` — pure tcpdump-line parser
- `matrix_rain/simulation/` — renderer-independent flows, grid cells, zero intro, and timing
- `matrix_rain/rendering/` — dummy, Pygame, and OpenGL renderers
- `matrix_rain/cli.py` and `matrix_rain/app.py` — command-line parsing and application loop

The old root scripts (`02_main.py`, `main_init.py`, `old_main.py`, `test*.py`) are historical prototypes and are not the active entry point.

---

## 1. Install

### Linux

```bash
cd <wherever-you-can-write>
mkdir -p ./thalysrun0/
cd ./thalysrun0/

python3.11 -m venv matrix-venv
source matrix-venv/bin/activate
python -m pip install --upgrade pip

git clone git@github.com:ThalysRun0/matrix.git
cd matrix
python -m pip install -r requirements.txt
```

For tests:

```bash
python -m pip install -r requirements-dev.txt
```

The OpenGL backend uses the GLFW/PyOpenGL/FreeType packages already included by `requirements-gl.txt` if you prefer to install only the extra GL dependencies.

---

## 2. Run with tcpdump over stdin

This preserves the original workflow:

```bash
sudo tcpdump -l -nn -tt | python main.py
```

With the project virtual environment:

```bash
sudo tcpdump -l -nn -tt | /media/reno/games/python/venvs/matrix/bin/python main.py
```

---

## 3. Command-line options

### Screen

The original screen size remains the default:

```text
--width 768
--height 864
--font-size 18
--grid-sep 1
--fps 60
```

Example at 720p with a larger glyph:

```bash
python main.py --width 1280 --height 720 --font-size 20
```

Example at 1080p:

```bash
python main.py --width 1920 --height 1080 --font-size 22
```

Use `--fullscreen` for a fullscreen Pygame/GL window.

### Packet source

```text
--source {stdin,tcpdump,dummy,replay}
```

Examples:

```bash
# Default: read tcpdump text lines from stdin
python main.py --source stdin

# Start tcpdump directly from the application
python main.py --source tcpdump --iface enp6s0

# Deterministic synthetic traffic for demos and benchmarks
python main.py --source dummy

# Replay a captured tcpdump text file
python main.py --source replay --replay-file samples/tcpdump_sample.txt --loop-replay
```

### Renderer

```text
--renderer {dummy,pygame,gl}
```

- `pygame` is the default graphical renderer.
- `dummy` opens no window and is useful for tests/benchmarks.
- `gl` uses GLFW/OpenGL with a batched glyph atlas.

Examples:

```bash
python main.py --source dummy --renderer pygame
python main.py --source dummy --renderer gl --width 1280 --height 720
python main.py --source dummy --renderer dummy --frames 600 --benchmark
```

### Other useful options

```text
--max-streams N
--no-zero-intro
--glyph-set {matrix_default,ascii,digits,katakana}
--frames N
--benchmark
--no-bloom
```

---

## 4. Zero loading screen

At startup the Pygame renderer immediately builds and displays a full grid of green `0` glyphs. The complete glyph set is then cached in small batches while the zero wall remains visible.

After resource preparation, the simulation starts with another full zero wall and one deterministic zero stream per column. These intro streams are simulation objects, not fake packet-queue entries.

---

## 5. Tests

Run the complete suite with the project interpreter:

```bash
/media/reno/games/python/venvs/matrix/bin/python -m pytest tests -q
```

The Pygame smoke test uses the headless SDL dummy driver automatically.

Useful individual suites:

```bash
python -m pytest tests/test_cli_screen_config.py -q
python -m pytest tests/test_packet_parser.py -q
python -m pytest tests/test_simulation.py tests/test_zero_intro.py -q
python -m pytest tests/test_architecture.py -q
python -m pytest tests/test_dummy_renderer.py -q
python -m pytest tests/test_headless_pygame_smoke.py -q
```

---

## 6. Benchmark

Headless simulation/renderer benchmark:

```bash
python main.py \
  --source dummy \
  --renderer dummy \
  --width 768 \
  --height 864 \
  --frames 600 \
  --benchmark
```

Headless Pygame CPU/render benchmark:

```bash
SDL_VIDEODRIVER=dummy \
SDL_AUDIODRIVER=dummy \
python main.py \
  --source dummy \
  --renderer pygame \
  --width 768 \
  --height 864 \
  --frames 600 \
  --benchmark
```

The original implementation measured approximately `65–91 ms/frame` in the same headless environment. The cached renderer and renderer-independent simulation are substantially faster; record current numbers after changes rather than treating the old baseline as a live benchmark.

---

## 7. Controls

- `Space` or `P`: pause/resume
- `F3`: toggle the debug HUD
- `Escape`: quit

---

## 8. Notes

- The tcpdump parser intentionally ignores lines that do not contain a recognized packet summary. The old catch-all `.*` behavior created low-value flows for every tcpdump line.
- Packet length uses tcpdump's `length N` field when present; otherwise the summary-line length is used for the visual speed mapping.
- The OpenGL backend is optional. If a machine lacks a suitable GL context, use the default Pygame renderer.
