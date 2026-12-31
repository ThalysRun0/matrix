import sys, re
from re import Match
import threading
import time
import random
import queue

import glyphes
from pygameMultiFontRenderer import MultiFontRenderer
import pygame

# from scapy.all import sniff, IP, TCP, UDP, ICMP

# ======================
# CONFIG
# ======================

DEBUG = False

IFACES = ['enp6s0', 'wlp5s0']
# IFACES = ['eth0', 'wlan0']
BUFFER_SIZE = 1000
MAX_STREAMS = 48

GLYPHS = (
    # glyphes.languages["hiragana"] + 
    # glyphes.languages["ascii"] + 
    # glyphes.languages["katakana"] + 
    # glyphes.languages["korean"] +
    # glyphes.languages["hebrew"] +
    # glyphes.languages["ascii"] + 
    glyphes.languages["digits"] +
    glyphes.languages["ascii"]
)

#%%

MAX_FLOW_LENGTH = 30
SCREEN_WIDTH = 800 #350
SCREEN_HEIGHT = 600
FONT_SIZE = 18
GRID_SEP = 1

cell_width = FONT_SIZE + GRID_SEP  # 20
num_cols = SCREEN_WIDTH // cell_width  # division entière
offset = ((SCREEN_WIDTH - (num_cols * cell_width)) // 2)+3
x_positions = [offset + (i * cell_width) for i in range(num_cols)]
num_rows = (SCREEN_HEIGHT + MAX_FLOW_LENGTH) // cell_width
y_positions = [(i) * cell_width for i in range(num_rows+MAX_FLOW_LENGTH)]
y_positions

#%%

usage = {x: 0 for x in x_positions}

def get_column():
    weights = [1 / (1 + usage[x]) for x in x_positions]
    choice = random.choices(x_positions, weights=weights)[0]
    usage[choice] += 1
    return choice

# ======================
# DATA STRUCTURES
# ======================

packet_queue = queue.Queue(maxsize=BUFFER_SIZE)

flows = {}
dots = {}
lock = threading.Lock()

# ---------- Font ----------
# IMPORTANT : utiliser une police qui supporte hiragana
font_paths = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    # "/usr/share/fonts/opentype/noto/NotoSansJP-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansHebrew-Regular.ttf",
]

# ---------- Init ----------
pygame.init()

screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
pygame.display.set_caption("Matrix Rain Code")
clock = pygame.time.Clock()

renderer = MultiFontRenderer(font_paths, size=FONT_SIZE)

class Dot:
    def __init__(self, key, x: int, y: int, glyph: pygame.surface, speed: float):
        self.key = key
        self.x = x
        self.y = y
        self.glyph = glyph
        self.speed = speed
        self.intensity = 255
        self.spawn_time = time.time()
        self.last_update = self.spawn_time
    
    def update(self):
        now = time.time()

        dt = now - self.last_update
        if dt >= self.speed:
            self.last_update = now
        intensity = 255 - ((255 // dt))


class Flow:
    def __init__(self, key, x:int | None = None, speed:float | None = None , text:str | None = None):
        self.key = key
        if len(key) == 9:
            src, dst, sport, dport, proto, length, x, text, speed = key
        elif len(key) == 6:
            src, dst, sport, dport, proto, length = key

        self.intensity = 255
        # self.speed = random.uniform(50, self.length % 200)
        self.speed = random.uniform(0.01, 0.1) if speed is None else speed
        self.length = length #random.randint(5, 20)
        # self.y = random.uniform(-SCREEN_HEIGHT, 0)
        self.y_iter = iter(y_positions)
        self.y = next(self.y_iter)
        self.x = get_column() + random.uniform((GRID_SEP // 2), (GRID_SEP * 2)) if x is None else x
        self.last_update = time.time()
        self.glyphs = [random.choice(GLYPHS) for _ in range(self.length)] if text is None else [*text]
        
        self.spawn_time = time.time()

        # contrôle du rafraîchissement des glyphes
        self.last_glyph_update = time.time()
        self.raise_destroy_event = False
        self.destroyable = False

    def update(self):
        now = time.time()
        # dt = min(now - self.last_update, 0.05)
        # self.intensity *= 0.97

        dt = now - self.last_update
        if dt >= self.speed:
            self.y = next(self.y_iter)
            self.last_update = now

        # rotation lente des glyphes
        if now - self.last_glyph_update >= 1:
            self.glyphs.insert(0, random.choice(GLYPHS))
            self.glyphs.pop(-1)
            self.last_glyph_update = now

        if self.y >= max(y_positions): # si on est arrivé en bas de l'écran
            self.raise_destroy_event = True
            self.destroyable = True

            # self.y = -self.length * FONT_SIZE  # on repart en haut de l'écran
            # self.intensity = 1.0

print(f"Generate and Cache Glyphs len({len(GLYPHS)})")
renderer.render_text(GLYPHS) # on charge en cache la totalité des glyphs avant de lancer le screen
print(f"Let's Go !{' '*50}")

# ======================
# FLOW AGGREGATION
# ======================
def aggregator():
    while True:
        try:
            new_key = packet_queue.get(timeout=1)
            # key = packet_queue.get_nowait()

            with lock:
                # print(new_key)
                if len(flows)>0:
                    # if len(flows) >= MAX_STREAMS:
                    #     oldest_key = min(flows, key=lambda k: flows[k].spawn_time)
                    #     flow: Flow = flows[oldest_key]
                    #     if flow.raise_destroy_event and flow.destroyable:
                    #         del flows[oldest_key]
                    #         if DEBUG:
                    #             print(f"Flow destroyed : {oldest_key}", end="\r")
                    #     else:
                    #         flow.raise_destroy_event = True
                    for key in list(flows.keys()):
                        flow: Flow = flows[key]
                        if flow.raise_destroy_event and flow.destroyable:
                            del flows[key]
                            # if DEBUG:
                            print(f"Flow destroyed : {key}{' '*50}", end="\r")

                if new_key not in list(flows.keys()):
                    if len(flows) < MAX_STREAMS:
                        flows[new_key] = Flow(new_key)
                        if DEBUG:
                            print(f"Flow captured : {new_key} - {x}{' '*50}", end="\r")
                else:
                    if DEBUG:
                        print(f"Key refused : {new_key} - {x}{' '*50}", end="\r")

        except queue.Empty:
            continue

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

# ======================
# NETWORK CAPTURE
# ======================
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

        # print(m.groupdict())
        message = m.groupdict()
        src = message.get('src', "")
        sport = message.get('sport', "0")
        dst = message.get('dst', "")
        dport = message.get('dport', "0")

        key = (src, dst, int(sport), int(dport), protocole, min(MAX_FLOW_LENGTH, len(line)))

        if not packet_queue.full():
            packet_queue.put(key, block=False)
            if DEBUG:
                print(m.groupdict())

def render():

    running = True
    while running:
        screen.fill((0, 0, 0))

        with lock:
            _index = 0
            while _index < len(flows):
                key = list(flows.keys())[_index]
                flow: Flow = flows[key]
                
                if flow.raise_destroy_event:
                    # del flows[key]
                    flows.pop(key)
                    continue

                flow.update()

                proto = key[4]
                if proto == "TCP":
                    color = (0, 255, 0)
                elif proto == "TCP6":
                    color = (0, 255, 128)
                elif proto == "ARP":
                    color = (128, 255, 0)
                else:
                    color = (128, 255, 128)

                for j in range(flow.length-1):
                    char = flow.glyphs[j]
                    # print(f"flow.y : {flow.y}")
                    # print(f"j : {j}")
                    y = flow.y - y_positions[flow.length-j]

                    # intensity = max(0, min(255, ((flow.intensity * 2) * (255 - j / (flow.length / FONT_SIZE)))))
                    intensity = 255 - ((255 // MAX_FLOW_LENGTH) * (flow.length-j))

                    if j == flow.length-2: # tête de flow
                        _color = (204, 255, 204, flow.intensity) # brillante
                        # glow = renderer.render_char(char, (0, 255, 0))
                        # glow.set_alpha(80)
                        # # dessiné sur surface glow
                        # glow_surface.blit(glow, (flow.x, y))

                    else:
                        _color = (*color, intensity)

                    surface = renderer.render_char(char)
                    surface = surface.copy()

                    dots[key+j] = Dot(flow.x, y)
                    tint = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
                    # color = (*color, intensity) if len(color)<4 else color
                    tint.fill(_color)

                    surface.blit(tint, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
                    screen.blit(surface, (flow.x, y))

                    # # downscale → upscale = blur cheap
                    # small = pygame.transform.smoothscale(glow_surface, (SCREEN_WIDTH//4, SCREEN_HEIGHT//4))
                    # blur = pygame.transform.smoothscale(small, (SCREEN_WIDTH, SCREEN_HEIGHT))
                    # screen.blit(blur, (0, 0), special_flags=pygame.BLEND_ADD)
            
                _index += 1

        if DEBUG:
            surface = renderer.render_text(str(len(flows)))
            screen.blit(surface, (10, 10))
            # if len(flows)>0:
            #     surface = renderer.render_text("00 "+str(round(flows[keys[0]].y)))
            #     screen.blit(surface, (10, 10+(FONT_SIZE*1)))
            #     surface = renderer.render_text(str("Destoy "+str(flows[keys[0]].raise_destroy_event)))
            #     screen.blit(surface, (10, 10+(FONT_SIZE*2)))

        pygame.display.flip()
        clock.tick(60)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

    pygame.quit()

# ======================
# MAIN
# ======================
if __name__ == "__main__":

    # print("-------------------------------------------------------------")
    # print(x_positions)
    for x in x_positions:
        speed, text = (0.01, "0"*len(y_positions))
        key = (x, 0, int(0), int(0), "TCP", min(MAX_FLOW_LENGTH, len(y_positions)), x, text, speed)
        # print(key)
        # flows[key] = Flow(key)
        if not packet_queue.full():
            packet_queue.put(key, block=False)
        # else:
            # print("full")

    # Start aggregator
    threading.Thread(target=aggregator, daemon=True).start()

    # # Start capture threads 
    # # sudo tcpdump -l -nn -tt
    # threading.Thread(target=stdin_reader, daemon=True).start()

    # glow_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    # glow_surface.fill((0, 0, 0, 0))

    # Start renderer
    render()

