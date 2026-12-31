import sys
import math
import random
import threading
from queue import Queue
from collections import defaultdict

import pygame
from scapy.all import PcapReader, TCP, UDP, ICMP

# =========================
# CONFIG VISUELLE
# =========================

WIDTH, HEIGHT = 900, 900
CENTER = (WIDTH // 2, HEIGHT // 2)
MAX_RADIUS = 420

GLYPHS = "01アイウエオカキクケコサシスセソABCDEFGHIJKLMNOPQRSTUVWXYZ"

PROTO_COLORS = {
    "TCP": (0, 255, 0),
    "UDP": (0, 200, 255),
    "ICMP": (255, 120, 120),
    "OTHER": (180, 180, 180)
}

PROTO_GLYPH = {
    "TCP": "T",
    "UDP": "U",
    "ICMP": "I",
    "OTHER": "*"
}

# =========================
# FLOW STRUCTURE
# =========================

class Flow:
    def __init__(self, proto, angle):
        self.proto = proto
        self.angle = angle
        self.radius = 0

        self.bytes = bytearray()
        self.index = 0

        self.speed = random.uniform(0.8, 1.8)

    def update(self):
        self.radius += self.speed

    def add_bytes(self, data):
        self.bytes.extend(data)

    def glyph_stream(self):
        return [GLYPHS[b % len(GLYPHS)] for b in self.bytes]

    def draw(self, screen, font):
        if self.radius > MAX_RADIUS:
            return

        glyphs = self.glyph_stream()
        if not glyphs:
            return

        glyph = glyphs[self.index % len(glyphs)]
        self.index += 1

        x = CENTER[0] + self.radius * math.cos(self.angle)
        y = CENTER[1] + self.radius * math.sin(self.angle)

        color = PROTO_COLORS.get(self.proto, (255, 255, 255))

        text = font.render(glyph, True, color)
        screen.blit(text, (x, y))

        # protocole signature (stable)
        sig = font.render(PROTO_GLYPH[self.proto], True, color)
        screen.blit(sig, (CENTER[0], CENTER[1]))


# =========================
# FLOW MANAGEMENT
# =========================

flows = {}

def flow_id(pkt):
    if pkt.haslayer("IP"):
        ip = pkt["IP"]

        if pkt.haslayer(TCP):
            t = pkt[TCP]
            return ("TCP", ip.src, t.sport, ip.dst, t.dport)

        elif pkt.haslayer(UDP):
            u = pkt[UDP]
            return ("UDP", ip.src, u.sport, ip.dst, u.dport)

        elif pkt.haslayer(ICMP):
            return ("ICMP", ip.src, ip.dst)

    return ("OTHER",)


def get_proto(pkt):
    if pkt.haslayer(TCP):
        return "TCP"
    elif pkt.haslayer(UDP):
        return "UDP"
    elif pkt.haslayer(ICMP):
        return "ICMP"
    return "OTHER"


# =========================
# CAPTURE THREAD (tcpdump stdin)
# =========================

packet_queue = Queue(maxsize=2000)

def read_stream():
    reader = PcapReader(sys.stdin.buffer)

    for pkt in reader:
        if not packet_queue.full():
            packet_queue.put(pkt)


# =========================
# FLOW UPDATE
# =========================

def process_packet(pkt):
    fid = flow_id(pkt)
    proto = get_proto(pkt)

    if fid not in flows:
        angle = random.uniform(0, 2 * math.pi)
        flows[fid] = Flow(proto, angle)

    flows[fid].add_bytes(bytes(pkt))


# =========================
# PYGAME INIT
# =========================

pygame.init()
screen = pygame.display.set_mode((WIDTH, HEIGHT))
clock = pygame.time.Clock()
font = pygame.font.SysFont("consolas", 16)

# =========================
# START THREAD
# =========================

t = threading.Thread(target=read_stream, daemon=True)
t.start()

# =========================
# MAIN LOOP
# =========================

running = True

while running:
    screen.fill((0, 0, 0))

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

    # consume packets
    for _ in range(50):
        if not packet_queue.empty():
            pkt = packet_queue.get()
            process_packet(pkt)

    # update & draw flows
    for f in list(flows.values()):
        f.update()
        f.draw(screen, font)

        # cleanup expired flows
        if f.radius > MAX_RADIUS:
            del f

    pygame.display.flip()
    clock.tick(60)

pygame.quit()