import glyphes
from pygameMultiFontRenderer import MultiFontRenderer
import pygame

SCREEN_WIDTH = 1200
SCREEN_HEIGHT = 800

# ---------- Font ----------
# IMPORTANT : utiliser une police qui supporte hiragana
font_paths = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    # "/usr/share/fonts/opentype/noto/NotoSansJP-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansHebrew-Regular.ttf",
]

# ---------- Init ----------
pygame.init()

screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
pygame.display.set_caption("Text Rendering (pygame)")

clock = pygame.time.Clock()

pygame.init()
screen = pygame.display.set_mode((800, 200))

renderer = MultiFontRenderer(font_paths, 36)

text = "Hello Привет こんにちは 안녕하세요  ارحبم ולשם "
# text = "A こんに"
# text = "A"

running = True
while running:
    screen.fill((30, 30, 30))

    surf = renderer.render_text(text)
    screen.blit(surf, (50,50))

    # surface = renderer.render_text(text)
    # # print(surface.get_size())
    # screen.blit(surface, (20, 80))

    # font = pygame.freetype.Font(font_paths[2], 32)
    # surf, rect = font.render("A", (255, 255, 255))
    # screen.blit(surf, (50, 50))

    pygame.display.flip()

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

pygame.quit()