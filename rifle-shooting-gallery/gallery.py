"""
Rifle Shooting Gallery
-----------------------
Mouse-driven target practice game. Designed so a USB light gun
(e.g. AimTrak, Sinden) can be swapped in later with ZERO code
changes -- those devices emulate a standard mouse, so aim = cursor
position, trigger = left click, exactly like this build already expects.

Modes:
  1) Solo Practice  -- 60s free-fire, high score tracked
  2) Rival Mode     -- two players take turns, same 60s round,
                       higher score wins

Controls:
  Mouse move  = aim
  Left click  = fire
  R           = reload (if magazine empty)
  ESC         = quit
"""

import pygame
import random
import sys
import time

pygame.init()

# ---------- config ----------
WIDTH, HEIGHT = 1024, 768
ROUND_SECONDS = 60
MAG_SIZE = 6
RELOAD_TIME = 1.2
TARGET_MIN_R, TARGET_MAX_R = 25, 55
TARGET_LIFETIME = (1.2, 2.4)  # seconds on screen before it despawns
SPAWN_INTERVAL = 0.7

WHITE = (240, 240, 240)
BLACK = (15, 15, 15)
RED = (200, 40, 40)
GOLD = (230, 180, 40)
GREY = (90, 90, 90)
GREEN = (60, 180, 90)

screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Rifle Shooting Gallery")
clock = pygame.time.Clock()
font_big = pygame.font.SysFont("Arial", 64, bold=True)
font_med = pygame.font.SysFont("Arial", 32)
font_small = pygame.font.SysFont("Arial", 22)

pygame.mouse.set_visible(False)


class Target:
    def __init__(self):
        self.r = random.randint(TARGET_MIN_R, TARGET_MAX_R)
        self.x = random.randint(self.r + 20, WIDTH - self.r - 20)
        self.y = random.randint(self.r + 20, HEIGHT - self.r - 20)
        self.spawn_time = time.time()
        self.lifetime = random.uniform(*TARGET_LIFETIME)
        # smaller targets worth more points
        self.value = int(150 - self.r)

    def expired(self):
        return time.time() - self.spawn_time > self.lifetime

    def hit(self, pos):
        dx = pos[0] - self.x
        dy = pos[1] - self.y
        return (dx * dx + dy * dy) ** 0.5 <= self.r

    def draw(self, surf):
        remaining = 1 - (time.time() - self.spawn_time) / self.lifetime
        color = RED if remaining > 0.35 else GOLD
        pygame.draw.circle(surf, color, (self.x, self.y), self.r)
        pygame.draw.circle(surf, WHITE, (self.x, self.y), self.r, 3)
        pygame.draw.circle(surf, WHITE, (self.x, self.y), max(4, self.r // 4))


def draw_crosshair(surf, pos):
    x, y = pos
    pygame.draw.line(surf, GREEN, (x - 18, y), (x + 18, y), 2)
    pygame.draw.line(surf, GREEN, (x, y - 18), (x, y + 18), 2)
    pygame.draw.circle(surf, GREEN, (x, y), 22, 2)


def draw_hud(surf, score, ammo, reloading, time_left):
    surf.blit(font_med.render(f"Score: {score}", True, WHITE), (20, 15))
    ammo_text = "RELOADING" if reloading else "|" * ammo + "." * (MAG_SIZE - ammo)
    ammo_color = GOLD if reloading else WHITE
    surf.blit(font_med.render(f"Ammo: {ammo_text}", True, ammo_color), (20, 55))
    timer_str = f"{max(0, int(time_left))}s"
    t_surf = font_med.render(timer_str, True, WHITE)
    surf.blit(t_surf, (WIDTH - t_surf.get_width() - 20, 15))


def run_round(player_label):
    """Runs one 60s round. Returns final score."""
    targets = []
    score = 0
    ammo = MAG_SIZE
    reloading = False
    reload_start = 0
    last_spawn = time.time()
    round_start = time.time()

    while True:
        now = time.time()
        elapsed = now - round_start
        time_left = ROUND_SECONDS - elapsed
        if time_left <= 0:
            return score

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    pygame.quit(); sys.exit()
                if event.key == pygame.K_r and ammo < MAG_SIZE and not reloading:
                    reloading = True
                    reload_start = now
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if reloading:
                    continue
                if ammo <= 0:
                    reloading = True
                    reload_start = now
                    continue
                ammo -= 1
                pos = pygame.mouse.get_pos()
                for t in list(targets):
                    if t.hit(pos):
                        score += t.value
                        targets.remove(t)
                        break  # one shot, one target

        if reloading and now - reload_start >= RELOAD_TIME:
            reloading = False
            ammo = MAG_SIZE

        if now - last_spawn >= SPAWN_INTERVAL:
            targets.append(Target())
            last_spawn = now

        targets = [t for t in targets if not t.expired()]

        screen.fill(BLACK)
        for t in targets:
            t.draw(screen)
        draw_hud(screen, score, ammo, reloading, time_left)
        label_surf = font_small.render(player_label, True, GREY)
        screen.blit(label_surf, (WIDTH // 2 - label_surf.get_width() // 2, 15))
        draw_crosshair(screen, pygame.mouse.get_pos())
        pygame.display.flip()
        clock.tick(60)


def show_message(lines, wait_for_key=True):
    screen.fill(BLACK)
    y = HEIGHT // 2 - (len(lines) * 40) // 2
    for line, f, c in lines:
        surf = f.render(line, True, c)
        screen.blit(surf, (WIDTH // 2 - surf.get_width() // 2, y))
        y += f.get_height() + 10
    pygame.display.flip()
    if wait_for_key:
        waiting = True
        while waiting:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                    waiting = False


def main_menu():
    show_message([
        ("RIFLE SHOOTING GALLERY", font_big, GOLD),
        ("1 - Solo Practice", font_med, WHITE),
        ("2 - Rival Mode (2 players)", font_med, WHITE),
        ("ESC - Quit", font_small, GREY),
    ], wait_for_key=False)

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_1:
                    return "solo"
                if event.key == pygame.K_2:
                    return "rival"
                if event.key == pygame.K_ESCAPE:
                    pygame.quit(); sys.exit()
        clock.tick(30)


def main():
    while True:
        mode = main_menu()

        if mode == "solo":
            show_message([("Get Ready...", font_big, WHITE)], wait_for_key=False)
            pygame.time.wait(1000)
            score = run_round("SOLO PRACTICE")
            show_message([
                ("ROUND OVER", font_big, GOLD),
                (f"Score: {score}", font_med, WHITE),
                ("Press any key for menu", font_small, GREY),
            ])

        elif mode == "rival":
            show_message([("Player 1 -- Get Ready...", font_big, WHITE)], wait_for_key=False)
            pygame.time.wait(1000)
            p1_score = run_round("PLAYER 1")

            show_message([
                ("Player 1 Score:", font_med, WHITE),
                (str(p1_score), font_big, GOLD),
                ("Player 2 -- press any key when ready", font_small, GREY),
            ])
            pygame.time.wait(500)
            p2_score = run_round("PLAYER 2")

            if p1_score > p2_score:
                winner = "PLAYER 1 WINS"
            elif p2_score > p1_score:
                winner = "PLAYER 2 WINS"
            else:
                winner = "TIE GAME"

            show_message([
                (winner, font_big, GOLD),
                (f"P1: {p1_score}    P2: {p2_score}", font_med, WHITE),
                ("Press any key for menu", font_small, GREY),
            ])


if __name__ == "__main__":
    main()
