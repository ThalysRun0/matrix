#%%
import glyphes
import glfw
from OpenGL.GL import *
import freetype
import numpy as np

#%%

# ---------- Init GLFW ----------
if not glfw.init():
    raise Exception("GLFW init failed")

SCREEN_WIDTH = 1200
SCREEN_HEIGHT = 800
FONT_SIZE = 18

window = glfw.create_window(SCREEN_WIDTH, SCREEN_HEIGHT, "Text Rendering", None, None)
glfw.make_context_current(window)

version = glGetString(GL_VERSION)
print(version)

VBO = glGenBuffers(1)

# ---------- FreeType ----------
face = freetype.Face("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
face.set_pixel_sizes(0, 48)

# ---------- Shader minimal ----------
# #version 330
# in vec4 vertex;
# out vec2 TexCoords;
# uniform mat4 projection;
# void main() {
#     gl_Position = projection * vec4(vertex.xy, 0.0, 1.0);
#     TexCoords = vertex.zw;
# }

# #version 330 core
# layout (location = 0) in vec4 vertex;
# out vec2 TexCoords;
# uniform mat4 projection;
# void main()
# {
#     gl_Position = projection * vec4(vertex.xy, 0.0, 1.0);
#     TexCoords = vertex.zw;
# }
#version 330 core

# in vec2 TexCoords;
# out vec4 color;

# uniform sampler2D text;
# uniform vec3 textColor;

# void main()
# {
#     float a = texture(text, TexCoords).r;

#     // 🔥 crucial : forcer usage alpha correctement
#     color = vec4(textColor, a);

#     // option debug (si besoin)
#     // color = vec4(vec3(a), 1.0);
# }
VERTEX_SHADER = """
#version 330 core
layout (location = 0) in vec4 vertex;
out vec2 TexCoords;
uniform mat4 projection;
void main()
{
    gl_Position = projection * vec4(vertex.xy, 0.0, 1.0);
    TexCoords = vertex.zw;
}
"""

# #version 330
# in vec2 TexCoords;
# out vec4 color;
# uniform sampler2D text;
# uniform vec3 textColor;
# void main() {
#     float alpha = texture(text, TexCoords).r;
#     color = vec4(textColor, alpha);
# }
FRAGMENT_SHADER = """
#version 330
in vec2 TexCoords;
out vec4 color;

uniform sampler2D text;
uniform vec3 textColor;

void main() {
    float alpha = texture(text, TexCoords).r;
    color = vec4(textColor * alpha, alpha);
}
"""

def compile_shader(src, type):
    shader = glCreateShader(type)
    glShaderSource(shader, src)
    glCompileShader(shader)
    return shader

def load_glyph(glyphes: list[str]):
    # ---------- Préparer caractères ----------
    characters = {}
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
    for c in [ord(char) for char in glyphes]:
    # for c in range(32, 128):  # ASCII de base
        face.load_char(chr(c))
        bitmap = face.glyph.bitmap

        _buffer = np.array(bitmap.buffer, dtype=np.ubyte)

        tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, tex)
        glTexImage2D(
            GL_TEXTURE_2D,
            0,
            GL_RED,
            bitmap.width,
            bitmap.rows,
            0,
            GL_RED,
            GL_UNSIGNED_BYTE,
            _buffer
        )

        # glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        # glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        # glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        # glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        # 🔥 AJOUT CRUCIAL
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_SWIZZLE_R, GL_ONE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_SWIZZLE_G, GL_ONE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_SWIZZLE_B, GL_ONE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_SWIZZLE_A, GL_RED)

        characters[chr(c)] = {
            "texture": tex,
            "size": (bitmap.width, bitmap.rows),
            "bearing": (face.glyph.bitmap_left, face.glyph.bitmap_top),
            "advance": face.glyph.advance.x
        }
        print(f"{characters[chr(c)]} - ('{chr(c)}')", end="\r")
    print()
    return characters

# ---------- Rendering ----------
def render_text(text, x, y, scale=1.0):
    glEnable(GL_BLEND)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    glUseProgram(shader)

    # ⚠️ important : sampler lié à texture unit 0
    glUniform1i(glGetUniformLocation(shader, "text"), 0)
    glUniform3f(glGetUniformLocation(shader, "textColor"), 1.0, 1.0, 1.0)

    projection = np.array([
        [2/SCREEN_WIDTH, 0,      0, 0],
        [0,     2/SCREEN_HEIGHT,  0, 0],
        [0,     0,     -1, 0],
        [-1,   -1,      0, 1]
    ], dtype=np.float32)

    loc = glGetUniformLocation(shader, "projection")
    glUniformMatrix4fv(loc, 1, GL_FALSE, projection)

    for c in text:
        ch = characters.get(c)
        if not ch:
            continue

        xpos = x + ch["bearing"][0] * scale
        ypos = y - (ch["size"][1] - ch["bearing"][1]) * scale

        w = ch["size"][0] * scale
        h = ch["size"][1] * scale

        vertices = np.array([
            [xpos,     ypos + h, 0.0, 0.0],
            [xpos,     ypos,     0.0, 1.0],
            [xpos + w, ypos,     1.0, 1.0],

            [xpos,     ypos + h, 0.0, 0.0],
            [xpos + w, ypos,     1.0, 1.0],
            [xpos + w, ypos + h, 1.0, 0.0],
        ], dtype=np.float32)

        # vertices = np.array(vertices, dtype=np.float32, order='C')

        # glBindTexture(GL_TEXTURE_2D, ch["texture"])
        # glEnableClientState(GL_VERTEX_ARRAY)
        # glEnableClientState(GL_TEXTURE_COORD_ARRAY)

        # glVertexPointer(2, GL_FLOAT, 4 * 4, vertices)
        # glTexCoordPointer(2, GL_FLOAT, 4 * 4, vertices[:, 2:])

        # glDrawArrays(GL_TRIANGLES, 0, 6)
        
        # 🔥 upload VBO
        glBindBuffer(GL_ARRAY_BUFFER, VBO)
        glBufferData(GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL_DYNAMIC_DRAW)

        # pos_loc = glGetAttribLocation(shader, "vertex")
        # glEnableVertexAttribArray(pos_loc)
        pos_loc = 0
        glEnableVertexAttribArray(pos_loc)
        glVertexAttribPointer(pos_loc, 4, GL_FLOAT, GL_FALSE, 0, None)

        # bind texture glyph
        glDrawArrays(GL_TRIANGLES, 0, 6)

        # glDisableVertexAttribArray(pos_loc)

        x += (ch["advance"] >> 6) * scale  # conversion 1/64 pixels

# characters = load_glyph(glyphes.languages['hiragana'] + glyphes.languages['korean'] + glyphes.languages['ascii'])
characters = load_glyph(glyphes.languages['hiragana'] + glyphes.languages['ascii'])

shader = glCreateProgram()
glAttachShader(shader, compile_shader(VERTEX_SHADER, GL_VERTEX_SHADER))
glAttachShader(shader, compile_shader(FRAGMENT_SHADER, GL_FRAGMENT_SHADER))
glLinkProgram(shader)

print("LINK STATUS:", glGetProgramiv(shader, GL_LINK_STATUS))
print("VALID:", glGetProgramiv(shader, GL_VALIDATE_STATUS))
print("SHADER:", glGetProgramInfoLog(shader))

# ---------- Loop ----------
while not glfw.window_should_close(window):
    glEnable(GL_BLEND)
    glClear(GL_COLOR_BUFFER_BIT)
    glViewport(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT)

    # # glClearColor(1.0, 0.0, 0.0, 1.0)
    # _test_text = ['Z', 'B', 'C'] + glyphes.languages['korean']
    # render_text(_test_text, 25, 300, 1.0)

    render_text("TEST", 25, 300, 1.0)
    render_text("TEST TTTTTT", 25, 200, 1.0)

    glfw.swap_buffers(window)
    glfw.poll_events()

glfw.terminate()