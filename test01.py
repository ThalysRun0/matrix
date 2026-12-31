import curses
import random
from scapy.all import rdpcap

# --- CONFIG ---
PCAP_FILE = "capture.pcap"
GLYPHS = "01アイウエオカキクケコサシスセソABCDEFGHIJKLMNOPQRSTUVWXYZ"
NUM_COLUMNS = 80

# --- LOAD DATA ---
packets = rdpcap(PCAP_FILE)

# Flatten all bytes from packets
byte_stream = []
for pkt in packets:
    raw = bytes(pkt)
    byte_stream.extend(raw)

# --- MAPPING FUNCTION ---
def byte_to_glyph(b):
    return GLYPHS[b % len(GLYPHS)]

# --- MATRIX COLUMN CLASS ---
class Column:
    def __init__(self, x, height):
        self.x = x
        self.height = height
        self.y = random.randint(-height, 0)
        self.speed = random.randint(1, 3)

    def update(self):
        self.y += self.speed
        if self.y > self.height:
            self.y = random.randint(-20, 0)

# --- MAIN RENDER ---
def matrix_rain(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)

    height, width = stdscr.getmaxyx()
    columns = [Column(x, height) for x in range(min(width, NUM_COLUMNS))]

    byte_index = 0

    while True:
        stdscr.erase()

        for col in columns:
            col.update()

            if 0 <= col.y < height:
                if byte_index < len(byte_stream):
                    b = byte_stream[byte_index]
                    glyph = byte_to_glyph(b)
                    byte_index += 1
                else:
                    glyph = random.choice(GLYPHS)

                try:
                    stdscr.addstr(col.y, col.x, glyph)
                except:
                    pass

        stdscr.refresh()
        curses.napms(50)

# --- RUN ---
curses.wrapper(matrix_rain)