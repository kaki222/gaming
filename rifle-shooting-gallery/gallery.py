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
  3) Range Mode     -- bullet drop + wind drift + zeroing. Targets sit
                       at real distances (50-400m). Point-of-aim is
                       NOT point-of-impact past your zero range -- you
                       must hold over/off using the BDC reticle marks,
                       same way a real first-focal-plane scope works.

Controls:
  Mouse move  = aim
  Left click  = fire
  R           = reload (if magazine empty)
  ESC         = quit
  (Range Mode zero select: LEFT/RIGHT to change, ENTER to confirm)
"""

import pygame
import random
import sys
import time
import math

pygame.init()

# ---------- config ----------
WIDTH, HEIGHT = 1024, 768
ROUND_SECONDS = 60
MAG_SIZE = 6
RELOAD_TIME = 1.2
TARGET_MIN_R, TARGET_MAX_R = 25, 55
TARGET_LIFETIME = (1.2, 2.4)  # seconds on screen before it despawns
SPAWN_INTERVAL = 0.7

# ---------- range mode config ----------
GRAVITY = 9.8                 # m/s^2
MUZZLE_VELOCITY = 820         # m/s, generic centerfire rifle
PX_PER_MRAD = 6               # reticle scale: constant regardless of range,
                               # exactly how a first-focal-plane (FFP) scope
                               # reticle behaves -- 1 mrad subtends the same
                               # number of reticle-pixels at any distance
WIND_DRIFT_K = 0.09           # tuning constant for the simplified drift model
RANGE_DISTANCES = (50, 100, 150, 200, 300, 400)   # meters, target spawn bands
ZERO_OPTIONS = (50, 100, 150, 200)                # meters, player-selectable
TARGET_PHYSICAL_DIAM = (0.25, 0.60)               # meters, real-world target size
RANGE_ROUND_SECONDS = 75
GUST_INTERVAL = 8.0           # seconds between wind changes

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


# =====================================================================
# RANGE MODE -- bullet drop, wind drift, zeroing
# =====================================================================

class RangeTarget:
    """
    A target that lives at a real distance (meters), not just a screen
    position. Apparent radius is derived from its physical size and
    distance via mrad, so far targets are correctly small on screen --
    same angular-size math a shooter reads through a scope.
    """
    def __init__(self):
        self.distance_m = random.choice(RANGE_DISTANCES)
        self.physical_diam = random.uniform(*TARGET_PHYSICAL_DIAM)
        angular_radius_mrad = (self.physical_diam / 2 / self.distance_m) * 1000
        self.r = max(8, int(angular_radius_mrad * PX_PER_MRAD))
        self.x = random.randint(self.r + 20, WIDTH - self.r - 20)
        self.y = random.randint(self.r + 40, HEIGHT - self.r - 100)
        self.spawn_time = time.time()
        self.lifetime = random.uniform(2.0, 3.6)  # more time to compute holdover
        # farther targets are harder to correct for -> worth more
        self.value = int(200 - self.distance_m * 0.3)

    def expired(self):
        return time.time() - self.spawn_time > self.lifetime

    def hit(self, impact_pos):
        dx = impact_pos[0] - self.x
        dy = impact_pos[1] - self.y
        return (dx * dx + dy * dy) ** 0.5 <= self.r

    def draw(self, surf):
        remaining = 1 - (time.time() - self.spawn_time) / self.lifetime
        color = RED if remaining > 0.35 else GOLD
        pygame.draw.circle(surf, color, (self.x, self.y), self.r)
        pygame.draw.circle(surf, WHITE, (self.x, self.y), self.r, 2)
        label = font_small.render(f"{self.distance_m}m", True, WHITE)
        surf.blit(label, (self.x - label.get_width() // 2, self.y + self.r + 4))


def _drop_mrad(distance_m, zero_m):
    """Net vertical holdover in mrad for a target at distance_m, given
    the rifle is zeroed at zero_m. Positive = bullet lands low, i.e.
    the reticle must be held that many mrad ABOVE the target."""
    t = distance_m / MUZZLE_VELOCITY
    drop_m = 0.5 * GRAVITY * t ** 2
    zero_t = zero_m / MUZZLE_VELOCITY
    zero_drop_m = 0.5 * GRAVITY * zero_t ** 2
    net_drop_m = drop_m - zero_drop_m * (distance_m / zero_m)
    return (net_drop_m / distance_m) * 1000


def compute_impact(aim_pos, distance_m, zero_m, wind_speed_mph, wind_dir_deg):
    """
    Where the bullet actually lands given aim_pos as point-of-aim.
    Drop/windage are computed in mrad (angle-based), then converted to
    pixels with ONE constant scale (PX_PER_MRAD) -- this is what makes
    a first-focal-plane reticle's holdover marks valid at any range.
    """
    drop_mrad = _drop_mrad(distance_m, zero_m)

    t = distance_m / MUZZLE_VELOCITY
    wind_mps = wind_speed_mph * 0.447
    wind_drift_m = wind_mps * t * WIND_DRIFT_K * math.sin(math.radians(wind_dir_deg))
    wind_mrad = (wind_drift_m / distance_m) * 1000

    impact_x = aim_pos[0] + wind_mrad * PX_PER_MRAD
    impact_y = aim_pos[1] + drop_mrad * PX_PER_MRAD
    return (impact_x, impact_y)


def draw_bdc_crosshair(surf, pos, zero_m):
    """Crosshair with bullet-drop-compensation ticks below center --
    each tick is where you'd hold the target for that distance,
    exactly like a real BDC/mil-dot reticle."""
    x, y = pos
    pygame.draw.line(surf, GREEN, (x - 18, y), (x + 18, y), 2)
    pygame.draw.line(surf, GREEN, (x, y - 18), (x, y + 18), 2)
    pygame.draw.circle(surf, GREEN, (x, y), 22, 2)

    for d in RANGE_DISTANCES:
        if d <= zero_m:
            continue
        drop_mrad = _drop_mrad(d, zero_m)
        tick_y = y + drop_mrad * PX_PER_MRAD
        if tick_y > HEIGHT - 40:
            continue
        pygame.draw.line(surf, GREEN, (x - 10, tick_y), (x + 10, tick_y), 1)
        tick_label = font_small.render(str(d), True, GREEN)
        surf.blit(tick_label, (x + 14, tick_y - 8))


def draw_range_hud(surf, score, ammo, reloading, time_left, zero_m, wind_speed, wind_dir_deg):
    surf.blit(font_med.render(f"Score: {score}", True, WHITE), (20, 15))
    ammo_text = "RELOADING" if reloading else "|" * ammo + "." * (MAG_SIZE - ammo)
    ammo_color = GOLD if reloading else WHITE
    surf.blit(font_med.render(f"Ammo: {ammo_text}", True, ammo_color), (20, 55))
    timer_str = f"{max(0, int(time_left))}s"
    t_surf = font_med.render(timer_str, True, WHITE)
    surf.blit(t_surf, (WIDTH - t_surf.get_width() - 20, 15))

    zero_surf = font_small.render(f"Zero: {zero_m}m", True, GOLD)
    surf.blit(zero_surf, (20, HEIGHT - 60))

    wind_surf = font_small.render(f"Wind: {wind_speed:.0f} mph @ {wind_dir_deg:.0f}deg", True, GOLD)
    surf.blit(wind_surf, (20, HEIGHT - 34))

    cx, cy = 230, HEIGHT - 47
    ang = math.radians(wind_dir_deg)
    ex, ey = cx + 24 * math.sin(ang), cy - 24 * math.cos(ang)
    pygame.draw.line(surf, GOLD, (cx, cy), (ex, ey), 2)
    pygame.draw.circle(surf, GOLD, (int(ex), int(ey)), 3)


def choose_zero():
    """Pre-round screen: player selects zero distance with LEFT/RIGHT."""
    idx = ZERO_OPTIONS.index(100) if 100 in ZERO_OPTIONS else 0
    while True:
        screen.fill(BLACK)
        title = font_big.render("SET YOUR ZERO", True, GOLD)
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, HEIGHT // 2 - 140))
        val = font_med.render(f"< {ZERO_OPTIONS[idx]}m >", True, WHITE)
        screen.blit(val, (WIDTH // 2 - val.get_width() // 2, HEIGHT // 2 - 40))
        hint = font_small.render("LEFT/RIGHT to change, ENTER to confirm", True, GREY)
        screen.blit(hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT // 2 + 30))
        pygame.display.flip()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    pygame.quit(); sys.exit()
                if event.key == pygame.K_LEFT:
                    idx = (idx - 1) % len(ZERO_OPTIONS)
                if event.key == pygame.K_RIGHT:
                    idx = (idx + 1) % len(ZERO_OPTIONS)
                if event.key == pygame.K_RETURN:
                    return ZERO_OPTIONS[idx]
        clock.tick(30)


def run_range_round(zero_m):
    """Runs one Range Mode round. Returns final score."""
    targets = []
    score = 0
    ammo = MAG_SIZE
    reloading = False
    reload_start = 0
    last_spawn = time.time()
    round_start = time.time()

    wind_speed = random.uniform(0, 15)
    wind_dir_deg = random.uniform(0, 360)
    last_gust = time.time()

    while True:
        now = time.time()
        elapsed = now - round_start
        time_left = RANGE_ROUND_SECONDS - elapsed
        if time_left <= 0:
            return score

        if now - last_gust >= GUST_INTERVAL:
            wind_speed = max(0, wind_speed + random.uniform(-4, 4))
            wind_dir_deg = (wind_dir_deg + random.uniform(-30, 30)) % 360
            last_gust = now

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
                aim_pos = pygame.mouse.get_pos()
                for t in list(targets):
                    impact = compute_impact(aim_pos, t.distance_m, zero_m,
                                             wind_speed, wind_dir_deg)
                    if t.hit(impact):
                        score += t.value
                        targets.remove(t)
                        break

        if reloading and now - reload_start >= RELOAD_TIME:
            reloading = False
            ammo = MAG_SIZE

        if now - last_spawn >= 1.1:
            targets.append(RangeTarget())
            last_spawn = now

        targets = [t for t in targets if not t.expired()]

        screen.fill(BLACK)
        for t in targets:
            t.draw(screen)
        draw_range_hud(screen, score, ammo, reloading, time_left,
                        zero_m, wind_speed, wind_dir_deg)
        label_surf = font_small.render("RANGE MODE", True, GREY)
        screen.blit(label_surf, (WIDTH // 2 - label_surf.get_width() // 2, 15))
        draw_bdc_crosshair(screen, pygame.mouse.get_pos(), zero_m)
        pygame.display.flip()
        clock.tick(60)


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
        ("3 - Range Mode (drop + wind + zero)", font_med, WHITE),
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
                if event.key == pygame.K_3:
                    return "range"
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

        elif mode == "range":
            zero_m = choose_zero()
            show_message([
                ("Get Ready...", font_big, WHITE),
                (f"Zeroed at {zero_m}m -- hold over past that range", font_small, GREY),
            ], wait_for_key=False)
            pygame.time.wait(1200)
            score = run_range_round(zero_m)
            show_message([
                ("ROUND OVER", font_big, GOLD),
                (f"Score: {score}", font_med, WHITE),
                ("Press any key for menu", font_small, GREY),
            ])


if __name__ == "__main__":
    main()
