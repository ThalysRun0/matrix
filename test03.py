import pygame
import sys
from scapy.all import PcapReader, TCP, UDP, ICMP

WIDTH, HEIGHT = 800, 600

def bytes_to_bits(data):
    return ''.join(f'{b:08b}' for b in data)

def get_proto(pkt):
    if TCP in pkt:
        return "TCP"
    if UDP in pkt:
        return "UDP"
    if ICMP in pkt:
        return "ICMP"
    return "OTHER"

class Column:
    def __init__(self, x):
        self.x = x
        self.buffer = ""
        self.y = 0
        self.speed = 2

    def add_bits(self, bits):
        self.buffer += bits

    def draw(self, screen, font):
        if not self.buffer:
            return

        bit = self.buffer[0]
        self.buffer = self.buffer[1:]

        color = (0, 255, 0)

        text = font.render(bit, True, color)
        screen.blit(text, (self.x, self.y))

        self.y += self.speed
        if self.y > HEIGHT:
            self.y = 0

pygame.init()
screen = pygame.display.set_mode((WIDTH, HEIGHT))
font = pygame.font.SysFont("consolas", 14)
clock = pygame.time.Clock()

columns = {
    "TCP": Column(100),
    "UDP": Column(300),
    "ICMP": Column(500),
    "OTHER": Column(700)
}

reader = PcapReader(sys.stdin.buffer)

running = True

while running:
    screen.fill((0, 0, 0))

    for _ in range(10):
        try:
            pkt = next(reader)
        except StopIteration:
            continue

        proto = get_proto(pkt)
        data = bytes(pkt)

        bits = bytes_to_bits(data)

        columns[proto].add_bits(bits)

    for col in columns.values():
        col.draw(screen, font)

    pygame.display.flip()
    clock.tick(60)

pygame.quit()