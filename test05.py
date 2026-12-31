#%%
import sys, re
import threading
import time
import random
import queue
# import struct

from re import Match

import glyphes

#%%
import numpy as np
from scapy.all import sniff, IP, TCP, UDP, ICMP

import freetype

import glfw
from OpenGL.GL import *
from OpenGL.GLUT import *

# ======================
# CONFIG
# ======================

IFACES = ['enp6s0', 'wlp5s0']
# IFACES = ['eth0', 'wlan0']
BUFFER_SIZE = 1000
MAX_STREAMS = 200

GLYPHS = (
    glyphes.languages["hiragana"] +
    glyphes.languages["katakana"] + 
    # glyphes.languages["korean"] +
    glyphes.languages["ascii"] +
    glyphes.languages["digits"]
)

SCREEN_WIDTH = 1200
SCREEN_HEIGHT = 800
FONT_SIZE = 18

# ======================
# DATA STRUCTURES
# ======================

packet_queue = queue.Queue(maxsize=BUFFER_SIZE)

flows = {}
lock = threading.Lock()


class Flow:
    def __init__(self, key):
        self.key = key
        src, dst, sport, dport, proto, length = key
        self.intensity = 1.0
        self.speed = random.uniform(50, 200)
        self.y = random.uniform(0, SCREEN_HEIGHT)
        self.length = length #random.randint(5, 20)
        self.last_update = time.time()
        # 🔥 buffer de glyphes stable
        self.glyphs = [random.choice(GLYPHS) for _ in range(self.length)]

        # contrôle du rafraîchissement des glyphes
        self.last_glyph_update = time.time()

    def update(self):
        # dt = time.time() - self.last_update
        # dt = min(time.time() - self.last_update, 0.05)
        now = time.time()
        dt = min(now - self.last_update, 0.05)

        self.y -= self.speed * dt
        self.intensity *= 0.97

        # 🔥 rotation lente des glyphes (effet Matrix réaliste)
        if now - self.last_glyph_update > 0.1:
            self.glyphs.pop()
            self.glyphs.insert(0, random.choice(GLYPHS))
            self.last_glyph_update = now

        self.last_update = now

        if self.y < -self.length * FONT_SIZE:
            self.y = SCREEN_HEIGHT
            self.intensity = 1.0


# ======================
# NETWORK CAPTURE
# ======================

def packet_handler(pkt):
    try:
        if IP not in pkt:
            return

        ip = pkt[IP]

        proto = "OTHER"
        sport, dport = 0, 0

        if TCP in pkt:
            proto = "TCP"
            sport = pkt[TCP].sport
            dport = pkt[TCP].dport
        elif UDP in pkt:
            proto = "UDP"
            sport = pkt[UDP].sport
            dport = pkt[UDP].dport
        elif ICMP in pkt:
            proto = "ICMP"

        key = (ip.src, ip.dst, sport, dport, proto)

        if not packet_queue.full():
            packet_queue.put(key)

    except Exception:
        pass


def capture_thread(iface):
    sniff(iface=iface, prn=packet_handler, store=False)


# ======================
# FLOW AGGREGATION
# ======================

def aggregator():
    while True:
        try:
            key = packet_queue.get(timeout=1)

            with lock:
                if key not in flows:
                    if len(flows) < MAX_STREAMS:
                        flows[key] = Flow(key)
                else:
                    flows[key].intensity = min(1.0, flows[key].intensity + 0.2)

        except queue.Empty:
            continue

# sudo tcpdump -l -nn -tt
#%%
match_expressions = {
    "TCP": re.compile(
        r'.*IP.*(?P<src>\d+\.\d+\.\d+\.\d+)\.(?P<sport>\d+) > (?P<dst>\d+\.\d+\.\d+\.\d+)\.(?P<dport>\d+):.*'
    ),
    "TCP6": re.compile(
        r'.*IP6.*(?P<src>\b[0-9a-fA-F:]*:[0-9a-fA-F:]+\b)\.(?P<sport>\d+) > (?P<dst>\b[0-9a-fA-F:]*:[0-9a-fA-F:]+\b)\.(?P<dport>\d+):.*'
    ),
    "ARP": re.compile(
        r'.*ARP.*(?P<src>\d+\.\d+\.\d+\.\d+).*(?P<dst>\d+\.\d+\.\d+\.\d+).*'
    ),
    "*": re.compile(
        r'.*'
    )
}

#%%
# line = "1777654999.512441 d8:44:89:75:7f:7e > ff:ff:ff:ff:ff:ff, Realtek unknown type 0x25"
# line = "1777655000.481117 IP 192.168.1.102.5353 > 224.0.0.251.5353: 1 [2q] PTR (QU)? _googlecast._tcp.local. PTR (QU)? _%9E5E7C8F47989526C9BCD95D24084F6F0B27C5ED._sub._googlecast._tcp.local. (94)"
# m: Match = match_expressions["TCP"].match(line)
# if m:
#     print(m.groupdict())

#%%

def stdin_reader():
    for line in sys.stdin:
        m = None
        protocole = ""
        # print(f"len: {len(match_expressions)}")
        for _index_pattern in range(0, len(match_expressions)):
            protocole = list(match_expressions.keys())[_index_pattern]
            m: Match = match_expressions[protocole].match(line)
            # print(f"{protocole}: {_index_pattern} - {m}")
            if m:
                break

        if not m:
            continue

        print(m.groupdict())
        message = m.groupdict()
        src = message.get('src', "")
        sport = message.get('sport', "0")
        dst = message.get('dst', "")
        dport = message.get('dport', "0")

        key = (src, dst, int(sport), int(dport), protocole, len(line))

        if not packet_queue.full():
            packet_queue.put(key)


# ======================
# OPENGL RENDERING
# ======================

def draw_char(x, y, char, intensity, color):
    red, green, blue = color
    green = intensity
    glColor3f(red, green, blue)
    glRasterPos2f(x, y)
    for c in char:
        glutBitmapCharacter(GLUT_BITMAP_8_BY_13, ord(c))


def render():

    if not glfw.init():
        return

    window = glfw.create_window(SCREEN_WIDTH, SCREEN_HEIGHT, "Matrix Network Rain", None, None)
    glfw.make_context_current(window)

    # ---------- FreeType ----------
    # face = freetype.Face("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    face = freetype.Face("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2)
    face.set_pixel_sizes(0, 48)

    glutInit()
    glViewport(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT)

    glMatrixMode(GL_PROJECTION)
    glLoadIdentity()
    glOrtho(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, -1, 1)

    # glMatrixMode(GL_MODELVIEW)
    # glLoadIdentity()

    while not glfw.window_should_close(window):
        glClear(GL_COLOR_BUFFER_BIT)

        with lock:
            keys = list(flows.keys())

            for i, key in enumerate(keys):
                flow = flows[key]
                flow.update()

                x = (i % (SCREEN_WIDTH // FONT_SIZE)) * FONT_SIZE
                # x = i * FONT_SIZE

                proto = key[4]

                if proto == "TCP":
                    color = (0, 1, 0)
                elif proto == "TCP6":
                    color = (0, 1, 1)
                elif proto == "ARP":
                    color = (1, 1, 0)
                else:
                    color = (0.5, 1, 0.5)
                # color = (0.5, 1, 0.5)

                for j in range(flow.length):
                    # char = random.choice(GLYPHS)
                    char = flow.glyphs[j]
                    y = flow.y + j * FONT_SIZE

                    # intensity = flow.intensity * (1 - j / flow.length)
                    intensity = flow.intensity * (1 - j / flow.length)

                    if j == 0:
                        color = (0.8, 1.0, 0.8)  # tête brillante
                    else:
                        color = (0.0, intensity, 0.0)
                    draw_char(x, y, char, intensity, color)
                    # glColor3f(*color)
                    # glRasterPos2f(x, y)
                    # glutBitmapCharacter(GLUT_BITMAP_8_BY_13, ord(char))

        draw_char(10, 10, str(len(keys)), 1.0, (1.0, 1.0, 1.0))

        glfw.swap_buffers(window)
        glfw.poll_events()
        time.sleep(1/60)
        # print(f"flows : {len(flows)}")

    glfw.terminate()


# ======================
# MAIN
# ======================

if __name__ == "__main__":
    # Start capture threads
    # for iface in IFACES:
    #     t = threading.Thread(target=capture_thread, args=(iface,), daemon=True)
    #     t.start()
    threading.Thread(target=stdin_reader, daemon=True).start()

    # Start aggregator
    threading.Thread(target=aggregator, daemon=True).start()

    # Start renderer
    render()