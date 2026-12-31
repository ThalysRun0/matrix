import sys
import random
import pygame
from scapy.all import PcapReader, TCP, UDP, ICMP

# =========================
# CONFIGURATION (TUNING)
# =========================

WIDTH, HEIGHT = 1200, 400

# nombre de paquets traités par frame
PACKETS_PER_FRAME = 5

# probabilité de garder un paquet (sampling)
PACKET_SAMPLING = 0.3  # 0.0 → rien, 1.0 → tout

# compression des bits (1 sur N)
BIT_STRIDE = 2  # 1 = tous les bits, 2 = moitié, 4 = quart

# taille max buffer par colonne
MAX_BUFFER_SIZE = 2000

# vitesse chute
DROP_SPEED = 2

# =========================
# UTILS
# =========================

def bytes_to_bits(data):
    return ''.join(f'{b:08b}' for b in data)

def compress_bits(bits):
    return bits[::BIT_STRIDE]

def get_proto(pkt):
    if TCP in pkt:
        return "TCP"
    if UDP in pkt:
        return "UDP"
    if ICMP in pkt:
        return "ICMP"
    return "OTHER"

# =========================
# COLUMN CLASS
# =========================

class Column:
    def __init__(self, x, color):
        self.x = x
        self.buffer = ""
        self.y = 0
        self.speed = DROP_SPEED
        self.color = color

    def add_bits(self, bits):
        self.buffer += bits

        # limitation mémoire
        if len(self.buffer) > MAX_BUFFER_SIZE:
            self.buffer = self.buffer[-MAX_BUFFER_SIZE:]

    def draw(self, screen, font):
        if not self.buffer:
            return

        bit = self.buffer[0]
        self.buffer = self.buffer[1:]

        text = font.render(bit, True, self.color)
        screen.blit(text, (self.x, self.y))

        self.y += self.speed
        if self.y > HEIGHT:
            self.y = 0

# =========================
# INIT PYGAME
# =========================

pygame.init()
screen = pygame.display.set_mode((WIDTH, HEIGHT))
font = pygame.font.SysFont("consolas", 14)
clock = pygame.time.Clock()

# =========================
# COLUMNS (par protocole)
# =========================

columns = {
    "TCP": Column(100, (0, 255, 0)),
    "UDP": Column(300, (0, 200, 255)),
    "ICMP": Column(500, (255, 120, 120)),
    "OTHER": Column(700, (180, 180, 180))
}

# =========================
# STREAM PCAP (stdin)
# =========================

reader = PcapReader(sys.stdin.buffer)

# =========================
# MAIN LOOP
# =========================

running = True

while running:
    screen.fill((0, 0, 0))

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

    # --- ingestion contrôlée ---
    for _ in range(PACKETS_PER_FRAME):
        try:
            pkt = next(reader)
        except StopIteration:
            break

        # sampling
        if random.random() > PACKET_SAMPLING:
            continue

        proto = get_proto(pkt)

        raw = bytes(pkt)
        bits = bytes_to_bits(raw)
        bits = compress_bits(bits)

        columns[proto].add_bits(bits)

    # --- rendu ---
    for col in columns.values():
        col.draw(screen, font)

    pygame.display.flip()
    clock.tick(60)

pygame.quit()