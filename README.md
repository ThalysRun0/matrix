# Matrix Network / Audio Rain

A Matrix-style glyph rain driven by either `tcpdump` summaries or a live audio spectrum.

The active application is split into:

- `matrix_rain/sources/` — stdin, direct `tcpdump`, replay, and dummy packet sources
- `matrix_rain/packet_parser.py` — pure tcpdump-line parser
- `matrix_rain/simulation/` — renderer-independent flows, grid cells, zero intro, timing, and the audio rain engine
- `matrix_rain/audio/` — device discovery/resolution, pure NumPy FFT analyzer, PortAudio capture, and deterministic fake audio
- `matrix_rain/rendering/` — dummy, Pygame, and OpenGL renderers
- `matrix_rain/cli.py` and `matrix_rain/app.py` — command-line parsing and the mode-neutral application loop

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

Audio-spectrum input is optional and lives in `requirements-audio.txt`:

```bash
python -m pip install -r requirements-audio.txt
# Debian/Ubuntu may also need the system PortAudio library:
sudo apt install libportaudio2
```

The pure FFT analyzer, device-name resolver, fake audio input, and all audio unit tests work **without** `sounddevice`; it is only required to capture real microphones or monitor/loopback devices.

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

### Audio spectrum mode

Use `--mode audio` to drive the rain from an audio spectrum instead of packets. Low frequencies drive the left columns and high frequencies the right; amplitude controls fall speed, trail length, and brightness. Sound-active columns also grow **red spectrum bars downward from the top row** whose length follows that band's energy; the bright falling head accelerates ("runs away") through the red bar and is pushed to its lower red tip before resuming normal falling. When the band falls quiet the red merges into the column's green trail and fades. The same zero loading wall, zero intro, and renderers are reused, and no renderer-specific audio code is involved.

First list the devices PortAudio can see:

```bash
python main.py --list-audio-devices
```

Select an input with `--audio-device`. It accepts `default`, `fake`, `monitor`, an integer device index, or a case-insensitive name substring:

```bash
# Deterministic synthetic audio — no hardware, great for demos/tests
python main.py --mode audio --audio-device fake --renderer pygame

# System default input (microphone / default PipeWire source)
python main.py --mode audio --audio-device default --renderer pygame

# A specific PortAudio index or name substring
python main.py --mode audio --audio-device 5
python main.py --mode audio --audio-device ALC1220

# Desktop playback via a PipeWire/PulseAudio monitor/loopback source
python main.py --mode audio --audio-device monitor --renderer pygame
```

If `monitor` is not visible through PortAudio (common on newer PipeWire setups), inspect sources with `pactl list sources short`; the resolver prints the available input devices and the same hint. A `parec`/PulseAudio fallback backend is planned but not required for the current version.

Headless deterministic audio benchmark:

```bash
python main.py --mode audio --audio-device fake --renderer dummy \
  --width 768 --height 864 --frames 600 --benchmark
```

Audio tuning options (all have safe defaults):

```text
--audio-sample-rate 48000
--audio-block-size 1024
--audio-fft-size 2048
--audio-bands N          # defaults to the grid column count
--audio-min-hz 30
--audio-max-hz 16000
--audio-sensitivity 1.25
--audio-smoothing 0.82   # release smoothing in [0, 1)
--audio-mapping rain     # 'bars' is reserved for a later version
--audio-idle-rain / --no-audio-idle-rain
```

Silence keeps sparse slow rain by default; pass `--no-audio-idle-rain` to make silent columns dormant. Audio mode ignores the packet `--source` options.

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

# Audio feature (no real audio hardware required)
python -m pytest tests/test_audio_devices.py -q
python -m pytest tests/test_audio_analyzer.py -q
python -m pytest tests/test_audio_simulation.py -q
python -m pytest tests/test_audio_app.py -q
```

The audio device resolver, FFT analyzer, and audio simulation are all tested with fake device lists, generated sine waves, and deterministic spectra. The `fake` audio device drives the full application loop without hardware.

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

Audio-mode dummy benchmark (FFT + audio simulation, no graphics):

```bash
python main.py \
  --mode audio --audio-device fake \
  --renderer dummy \
  --width 768 --height 864 \
  --frames 600 --benchmark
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
