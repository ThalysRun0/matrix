from __future__ import annotations

import ctypes

import glfw
import numpy as np
from OpenGL.GL import (
    GL_ARRAY_BUFFER,
    GL_BLEND,
    GL_DYNAMIC_DRAW,
    GL_FLOAT,
    GL_RED,
    GL_SRC_ALPHA,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_TEXTURE_2D,
    GL_TEXTURE_MAG_FILTER,
    GL_TEXTURE_MIN_FILTER,
    GL_TEXTURE_WRAP_S,
    GL_TEXTURE_WRAP_T,
    GL_CLAMP_TO_EDGE,
    GL_LINEAR,
    GL_UNSIGNED_BYTE,
    GL_TRIANGLES,
    GL_TEXTURE0,
    GL_UNPACK_ALIGNMENT,
    GL_VERTEX_SHADER,
    GL_FRAGMENT_SHADER,
    glActiveTexture,
    glAttachShader,
    glBindBuffer,
    glBindTexture,
    glBindVertexArray,
    glBlendFunc,
    glBufferData,
    glClear,
    glClearColor,
    glDeleteBuffers,
    glDeleteProgram,
    glDeleteTextures,
    glDeleteVertexArrays,
    glDrawArrays,
    glEnable,
    glEnableVertexAttribArray,
    glGenBuffers,
    glGenTextures,
    glGenVertexArrays,
    glGetProgramInfoLog,
    glGetProgramiv,
    glGetShaderInfoLog,
    glGetShaderiv,
    glGetUniformLocation,
    glPixelStorei,
    glShaderSource,
    glCompileShader,
    glCreateProgram,
    glCreateShader,
    glLinkProgram,
    glUseProgram,
    glUniform1i,
    glUniform2f,
    glVertexAttribPointer,
    glViewport,
    glTexImage2D,
    glTexParameteri,
)
from OpenGL.GL import GL_COMPILE_STATUS, GL_LINK_STATUS, GL_COLOR_BUFFER_BIT

from ..config import ScreenConfig, ScreenMetrics
from ..model import ColorId, InputAction, MatrixSnapshot
from .gl_glyph_atlas import GLGlyphAtlas
from .palette import PALETTE

VERTEX_SHADER = """
#version 330 core
layout(location = 0) in vec2 aPosition;
layout(location = 1) in vec2 aUV;
layout(location = 2) in vec3 aColor;
layout(location = 3) in float aBrightness;

uniform vec2 uResolution;

out vec2 vUV;
out vec3 vColor;
out float vBrightness;

void main() {
    vec2 clip = vec2(
        aPosition.x / uResolution.x * 2.0 - 1.0,
        1.0 - aPosition.y / uResolution.y * 2.0
    );
    gl_Position = vec4(clip, 0.0, 1.0);
    vUV = aUV;
    vColor = aColor;
    vBrightness = aBrightness;
}
"""

FRAGMENT_SHADER = """
#version 330 core
in vec2 vUV;
in vec3 vColor;
in float vBrightness;

out vec4 outColor;
uniform sampler2D uAtlas;

void main() {
    float alpha = texture(uAtlas, vUV).r;
    float brightness = clamp(vBrightness, 0.0, 1.0);
    vec3 color = vColor * (0.30 + 0.70 * brightness);

    if (brightness > 0.999) {
        color = mix(color, vec3(0.86, 1.0, 0.86), 0.25);
    }

    outColor = vec4(color, alpha * brightness);
}
"""

FLOATS_PER_VERTEX = 8
VERTICES_PER_QUAD = 6


class GLMatrixRenderer:
    """Batched OpenGL/GLFW renderer for the renderer-independent snapshot."""

    def __init__(self, bloom: bool = True):
        self.bloom_enabled = bloom  # Bloom is optional and not required for parity.
        self.window = None
        self.metrics: ScreenMetrics | None = None
        self.font_size = 18
        self.atlas: GLGlyphAtlas | None = None

        self._program = 0
        self._vao = 0
        self._vbo = 0
        self._texture = 0
        self._u_resolution = -1
        self._u_atlas = -1
        self._actions: list[InputAction] = []

    def open(self, config: ScreenConfig) -> ScreenMetrics:
        if not glfw.init():
            raise RuntimeError("GLFW initialization failed")

        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)

        if config.fullscreen:
            monitor = glfw.get_primary_monitor()
            mode = glfw.get_video_mode(monitor)
            width, height = mode.size.width, mode.size.height
            self.window = glfw.create_window(width, height, "Matrix Rain GL", monitor, None)
        else:
            width, height = config.width, config.height
            self.window = glfw.create_window(width, height, "Matrix Rain GL", None, None)

        if self.window is None:
            glfw.terminate()
            raise RuntimeError("Could not create OpenGL window")

        glfw.make_context_current(self.window)
        glfw.swap_interval(1)
        glfw.set_key_callback(self.window, self._key_callback)

        self.metrics = ScreenMetrics.from_pixels(
            width,
            height,
            config.font_size,
            config.grid_sep,
        )
        self.font_size = config.font_size

        self._initialize_gl()
        return self.metrics

    def _key_callback(self, window, key, scancode, action, mods) -> None:
        if action != glfw.PRESS:
            return
        if key == glfw.KEY_ESCAPE:
            self._actions.append(InputAction("quit"))
        elif key in (glfw.KEY_SPACE, glfw.KEY_P):
            self._actions.append(InputAction("pause"))
        elif key == glfw.KEY_F3:
            self._actions.append(InputAction("toggle_debug"))

    def _compile_shader(self, shader_type, source: str) -> int:
        shader = glCreateShader(shader_type)
        glShaderSource(shader, source)
        glCompileShader(shader)
        if not glGetShaderiv(shader, GL_COMPILE_STATUS):
            log = glGetShaderInfoLog(shader).decode(errors="replace")
            raise RuntimeError(f"Shader compilation failed:\n{log}")
        return shader

    def _initialize_gl(self) -> None:
        vertex = self._compile_shader(GL_VERTEX_SHADER, VERTEX_SHADER)
        fragment = self._compile_shader(GL_FRAGMENT_SHADER, FRAGMENT_SHADER)

        self._program = glCreateProgram()
        glAttachShader(self._program, vertex)
        glAttachShader(self._program, fragment)
        glLinkProgram(self._program)
        if not glGetProgramiv(self._program, GL_LINK_STATUS):
            log = glGetProgramInfoLog(self._program).decode(errors="replace")
            raise RuntimeError(f"Shader link failed:\n{log}")

        glUseProgram(self._program)
        self._u_resolution = glGetUniformLocation(self._program, "uResolution")
        self._u_atlas = glGetUniformLocation(self._program, "uAtlas")

        self._vao = glGenVertexArrays(1)
        self._vbo = glGenBuffers(1)
        glBindVertexArray(self._vao)
        glBindBuffer(GL_ARRAY_BUFFER, self._vbo)

        stride = FLOATS_PER_VERTEX * 4
        offsets = [0, 2 * 4, 4 * 4, 7 * 4]
        sizes = [2, 2, 3, 1]
        for index, (size, offset) in enumerate(zip(sizes, offsets)):
            glEnableVertexAttribArray(index)
            glVertexAttribPointer(
                index,
                size,
                GL_FLOAT,
                False,
                stride,
                ctypes.c_void_p(offset),
            )

        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def _create_atlas_texture(self) -> None:
        assert self.atlas is not None
        self._texture = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, self._texture)
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        glTexImage2D(
            GL_TEXTURE_2D,
            0,
            GL_RED,
            self.atlas.atlas_width,
            self.atlas.atlas_height,
            0,
            GL_RED,
            GL_UNSIGNED_BYTE,
            self.atlas.pixels,
        )
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)

    def prepare_resources(self, glyphs, dt: float) -> float:
        if self.atlas is None:
            self.atlas = GLGlyphAtlas(glyphs, self.font_size)
            self._create_atlas_texture()
        return 1.0

    def pump_actions(self) -> list[InputAction]:
        glfw.poll_events()
        actions = list(self._actions)
        self._actions.clear()

        if self.window is not None and glfw.window_should_close(self.window):
            actions.append(InputAction("quit"))
        return actions

    @staticmethod
    def _append_quad(
        vertices: list[float],
        x: float,
        y: float,
        width: float,
        height: float,
        glyph,
        color: tuple[int, int, int],
        brightness: float,
    ) -> None:
        r = color[0] / 255.0
        g = color[1] / 255.0
        b = color[2] / 255.0

        x0, y0 = x, y
        x1, y1 = x + width, y + height
        u0, vt = glyph.u0, glyph.v_top
        u1, vb = glyph.u1, glyph.v_bottom

        vertices.extend([
            x0, y0, u0, vt, r, g, b, brightness,
            x0, y1, u0, vb, r, g, b, brightness,
            x1, y1, u1, vb, r, g, b, brightness,
            x0, y0, u0, vt, r, g, b, brightness,
            x1, y1, u1, vb, r, g, b, brightness,
            x1, y0, u1, vt, r, g, b, brightness,
        ])

    def _draw_vertices(self, vertices: list[float]) -> None:
        if not vertices or self.metrics is None:
            return

        data = np.asarray(vertices, dtype=np.float32)
        glUseProgram(self._program)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self._texture)
        glUniform1i(self._u_atlas, 0)
        glUniform2f(self._u_resolution, float(self.metrics.width), float(self.metrics.height))

        glBindVertexArray(self._vao)
        glBindBuffer(GL_ARRAY_BUFFER, self._vbo)
        glBufferData(GL_ARRAY_BUFFER, data.nbytes, data, GL_DYNAMIC_DRAW)
        glDrawArrays(GL_TRIANGLES, 0, len(vertices) // FLOATS_PER_VERTEX)

    def _draw_zero_wall(self) -> None:
        assert self.atlas is not None
        assert self.metrics is not None

        glClearColor(0.0, 0.0, 0.0, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)

        zero = self.atlas.get("0")
        vertices: list[float] = []
        color = PALETTE[ColorId.AMBIENT]

        for row in range(self.metrics.first_row, self.metrics.first_row + self.metrics.row_count):
            y = self.metrics.y_for_row(row)
            for col in range(self.metrics.cols):
                x = self.metrics.x_for_col(col)
                draw_x = x + max(0, (self.metrics.cell_width - zero.width) // 2)
                draw_y = y + max(0, (self.metrics.cell_height - zero.height) // 2)
                self._append_quad(
                    vertices,
                    draw_x,
                    draw_y,
                    zero.width,
                    zero.height,
                    zero,
                    color,
                    1.0,
                )

        self._draw_vertices(vertices)

    def render_loading(self, progress: float) -> None:
        if self.atlas is not None:
            self._draw_zero_wall()

    def render(self, snapshot: MatrixSnapshot) -> None:
        assert self.atlas is not None
        assert self.metrics is not None

        glClearColor(0.0, 0.0, 0.0, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)

        vertices: list[float] = []
        for cell in snapshot.cells:
            if cell.brightness <= 0.02:
                continue

            glyph = self.atlas.get(cell.glyph)
            if glyph.width <= 0 or glyph.height <= 0:
                continue

            color = PALETTE[cell.color_id]
            base_x = self.metrics.x_for_col(cell.col)
            base_y = self.metrics.y_for_row(cell.row)
            draw_x = base_x + max(0, (self.metrics.cell_width - glyph.width) // 2)
            draw_y = base_y + max(0, (self.metrics.cell_height - glyph.height) // 2)

            self._append_quad(
                vertices,
                draw_x,
                draw_y,
                glyph.width,
                glyph.height,
                glyph,
                color,
                cell.brightness,
            )

        self._draw_vertices(vertices)

    def present(self) -> None:
        if self.window is not None:
            glfw.swap_buffers(self.window)

    def resize(self, width: int, height: int) -> None:
        glViewport(0, 0, width, height)

    def close(self) -> None:
        if self._texture:
            glDeleteTextures(1, [self._texture])
        if self._vbo:
            glDeleteBuffers(1, [self._vbo])
        if self._vao:
            glDeleteVertexArrays(1, [self._vao])
        if self._program:
            glDeleteProgram(self._program)

        if self.window is not None:
            glfw.destroy_window(self.window)
            self.window = None
        glfw.terminate()
