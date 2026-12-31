import sys
import math
import pygame
import random
import threading
from queue import Queue
from scapy.all import PcapReader, sniff, rdpcap, TCP, UDP, ICMP

# --- CONFIG ---
WIDTH, HEIGHT = 800, 800
CENTER = (WIDTH // 2, HEIGHT // 2)
MAX_RADIUS = 400

USE_LIVE = True  # switch live / pcap
PCAP_FILE = "capture.pcap"

# --- VISUAL MAPPING ---

PROTO_GLYPHS = {
    "TCP": "T",
    "UDP": "U",
    "ICMP": "I",
    "OTHER": "*"
}

PROTO_COLORS = {
    "TCP": (0, 255, 0),
    "UDP": (0, 200, 255),
    "ICMP": (255, 100, 100),
    "OTHER": (180, 180, 180)
}

# --- QUEUE ---
packet_queue = Queue(maxsize=10000)

def read_tcpdump_stream():
    reader = PcapReader(sys.stdin.buffer)

    for pkt in reader:
        if not packet_queue.full():
            packet_queue.put(pkt)

# --- PROTO DETECTION ---
def get_proto(pkt):
    if TCP in pkt:
        return "TCP"
    elif UDP in pkt:
        return "UDP"
    elif ICMP in pkt:
        return "ICMP"
    else:
        return "OTHER"

# --- SNIFFER THREAD ---
def sniff_packets():
    def process(pkt):
        if not packet_queue.full():
            packet_queue.put(pkt)

    # sniff(prn=process, store=False)
    # sniff(iface="wlp5s0", prn=process, store=False)
    t = threading.Thread(target=read_tcpdump_stream, daemon=True)
    t.start()

# --- PCAP LOADER (fallback) ---
def load_pcap():
    packets = rdpcap(PCAP_FILE)
    for pkt in packets:
        packet_queue.put(pkt)

# --- VISUAL OBJECT ---
class Signal:
    def __init__(self, proto, angle):
        self.proto = proto
        self.angle = angle
        self.radius = 0
        self.speed = random.uniform(0.5, 2.0)

    def update(self):
        self.radius += self.speed

    def draw(self, screen, font):
        if self.radius > MAX_RADIUS:
            return

        x = CENTER[0] + self.radius * math.cos(self.angle)
        y = CENTER[1] + self.radius * math.sin(self.angle)

        glyph = PROTO_GLYPHS[self.proto]
        color = PROTO_COLORS[self.proto]

        text = font.render(glyph, True, color)
        screen.blit(text, (x, y))

# --- INIT ---
pygame.init()
screen = pygame.display.set_mode((WIDTH, HEIGHT))
clock = pygame.time.Clock()
font = pygame.font.SysFont("consolas", 16)

signals = []

# --- START CAPTURE ---
if USE_LIVE:
    t = threading.Thread(target=sniff_packets, daemon=True)
    t.start()
else:
    load_pcap()

# --- MAIN LOOP ---
running = True
while running:
    screen.fill((0, 0, 0))

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

    # inject packets from queue
    for _ in range(20):  # contrôle du débit visuel
        if not packet_queue.empty():
            pkt = packet_queue.get()
            proto = get_proto(pkt)

            angle = random.uniform(0, 2 * math.pi)
            signals.append(Signal(proto, angle))

    # update & draw
    for s in signals:
        s.update()
        s.draw(screen, font)

    # cleanup
    signals = [s for s in signals if s.radius < MAX_RADIUS]

    pygame.display.flip()
    clock.tick(60)

pygame.quit()