"""
Rifle Range 3D
--------------
Native Python 3D shooting range, built on Ursina (Panda3D). Ports the
2D game's zero/wind/drop concept into a true 3D bullet simulation --
see ballistics3d.py, which is the physics core and is unit-tested
independently of this rendering layer.

The player stands at a fixed firing position and looks around with
the mouse (yaw/pitch only, no movement -- this is a range, not an
open-world shooter). Targets are placed at real distances downrange.
Point-of-aim only equals point-of-impact at your chosen zero distance;
beyond it you must hold the reticle up (and off to the side, in wind)
to compensate, same as a real zeroed rifle.

Controls:
  Mouse move   = look / aim
  Left click   = fire
  R            = reload
  Z            = open zero-select screen (only between rounds)
  ESC          = quit
"""
import sys
import time
import random
import math

from ursina import (
    Ursina, Entity, Text, Sky, DirectionalLight, AmbientLight,
    color, camera, mouse, held_keys, application, destroy, Vec3,
    invoke, window,
)

import ballistics3d as bl

# ---------- config ----------
MAG_SIZE = 6
RELOAD_TIME = 1.2
ROUND_SECONDS = 75
GUST_INTERVAL = 8.0
ZERO_OPTIONS = (50, 100, 150, 200)
DISTANCE_BANDS = (50, 100, 150, 200, 300, 400)
TARGET_PHYSICAL_DIAM = (0.25, 0.60)   # meters
TARGET_LIFETIME = (2.4, 4.0)          # seconds visible
SPAWN_INTERVAL = 1.3
LANE_HALF_WIDTH = 3.0                 # meters, how far left/right targets can sit
LANE_HEIGHT_SPAN = 1.5                # meters, how far up/down targets can sit

app = Ursina(borderless=False)
window.title = "Rifle Range 3D"

Sky()
DirectionalLight(y=10, z=5, rotation=(45, -45, 0), shadows=False)
AmbientLight(color=color.rgba(120, 120, 130, 0.5))

ground = Entity(model='plane', scale=(200, 1, 500), y=-1,
                 color=color.rgb(60, 90, 55), collider=None)

camera.position = (0, 1.6, 0)   # eye height, at the firing line
camera.rotation = (0, 0, 0)

reticle = Text(text='+', origin=(0, 0), scale=2, color=color.lime,
                position=(0, 0), background=False)

hud_score = Text(text='Score: 0', position=(-0.85, 0.46), scale=1.3, color=color.white)
hud_ammo = Text(text='Ammo: ||||||', position=(-0.85, 0.40), scale=1.3, color=color.white)
hud_timer = Text(text='75s', position=(0.75, 0.46), scale=1.3, color=color.white)
hud_zero = Text(text='Zero: 100m', position=(-0.85, -0.46), scale=1.1, color=color.gold)
hud_wind = Text(text='Wind: 0 mph', position=(-0.85, -0.40), scale=1.1, color=color.gold)
mode_label = Text(text='', position=(-0.15, 0.46), scale=1.1, color=color.gray)


class Target3D(Entity):
    """
    A live 3D target downrange. Position is expressed both as a real
    Ursina world position (for rendering) AND, at spawn time, cached
    as (distance_m, lateral_m, height_m) relative to the ORIGIN/sight
    axis -- since that's the coordinate frame simulate_shot() expects.
    Because the player only rotates (never moves), the firing-line
    origin stays fixed at (0, 1.6, 0) for the whole round, so caching
    these once at spawn is valid and avoids recomputing per shot.
    """
    def __init__(self, tid):
        self.tid = tid
        self.distance_m = random.choice(DISTANCE_BANDS)
        self.physical_diam = random.uniform(*TARGET_PHYSICAL_DIAM)
        self.lateral_m = random.uniform(-LANE_HALF_WIDTH, LANE_HALF_WIDTH)
        self.height_m = random.uniform(-LANE_HEIGHT_SPAN, LANE_HEIGHT_SPAN)
        self.spawn_time = time.time()
        self.lifetime = random.uniform(*TARGET_LIFETIME)
        self.value = int(200 - self.distance_m * 0.3)

        world_pos = (self.lateral_m, 1.6 + self.height_m, self.distance_m)
        super().__init__(
            model='circle', double_sided=True,
            scale=self.physical_diam,
            position=world_pos,
            color=color.red,
            billboard=False,
        )
        # targets face the firing line by default (Ursina circles face
        # +z toward the camera at 0,0,0); explicit rotation not needed
        # since all targets sit along the same forward axis.

    def expired(self):
        return time.time() - self.spawn_time > self.lifetime

    def as_ballistics_dict(self):
        return {
            'id': self.tid,
            'distance_m': self.distance_m,
            'lateral_m': self.lateral_m,
            'height_m': self.height_m,
            'radius_m': self.physical_diam / 2,
        }

    def refresh_color(self):
        remaining = 1 - (time.time() - self.spawn_time) / self.lifetime
        self.color = color.red if remaining > 0.35 else color.gold


class RangeState:
    """Holds all mutable round state so update() has a single place to read/write."""
    def __init__(self):
        self.active = False
        self.awaiting_zero = True
        self.zero_idx = ZERO_OPTIONS.index(100)
        self.zero_m = ZERO_OPTIONS[self.zero_idx]
        self.targets = []
        self.score = 0
        self.ammo = MAG_SIZE
        self.reloading = False
        self.reload_start = 0.0
        self.last_spawn = 0.0
        self.round_start = 0.0
        self.wind_speed_mps = 0.0
        self.wind_dir_rad = 0.0
        self.last_gust = 0.0


state = RangeState()
zero_prompt = Text(
    text='SET YOUR ZERO\n\nLEFT/RIGHT to change, ENTER to confirm\n\nZero: 100m',
    origin=(0, 0), scale=1.5, position=(0, 0), color=color.gold,
)


def start_round():
    state.targets.clear()
    state.score = 0
    state.ammo = MAG_SIZE
    state.reloading = False
    state.last_spawn = time.time()
    state.round_start = time.time()
    state.wind_speed_mps = random.uniform(0, 6.7)   # ~0-15mph in m/s
    state.wind_dir_rad = random.uniform(0, 2 * math.pi)
    state.last_gust = time.time()
    state.active = True
    state.awaiting_zero = False
    zero_prompt.enabled = False
    mode_label.text = 'RANGE MODE'


def end_round():
    state.active = False
    for t in state.targets:
        destroy(t)
    state.targets.clear()
    mode_label.text = f'ROUND OVER -- Score: {state.score}  (press Z to set zero and fire again)'
    state.awaiting_zero = True
    zero_prompt.text = f'ROUND OVER\n\nScore: {state.score}\n\nLEFT/RIGHT to change zero, ENTER to start\n\nZero: {state.zero_m}m'
    zero_prompt.enabled = True


def fire():
    if state.reloading or not state.active:
        return
    if state.ammo <= 0:
        state.reloading = True
        state.reload_start = time.time()
        return
    state.ammo -= 1
    targets_data = [t.as_ballistics_dict() for t in state.targets]
    hit_id = bl.simulate_shot(
        targets_data, zero_m=state.zero_m,
        wind_speed_mps=state.wind_speed_mps,
        wind_dir_rad=state.wind_dir_rad,
    )
    if hit_id is not None:
        for t in list(state.targets):
            if t.tid == hit_id:
                state.score += t.value
                state.targets.remove(t)
                destroy(t)
                break


def input(key):
    if key == 'escape':
        application.quit()
        sys.exit()
    if state.awaiting_zero:
        if key == 'left arrow':
            state.zero_idx = (state.zero_idx - 1) % len(ZERO_OPTIONS)
            state.zero_m = ZERO_OPTIONS[state.zero_idx]
            zero_prompt.text = zero_prompt.text.rsplit('Zero:', 1)[0] + f'Zero: {state.zero_m}m'
        elif key == 'right arrow':
            state.zero_idx = (state.zero_idx + 1) % len(ZERO_OPTIONS)
            state.zero_m = ZERO_OPTIONS[state.zero_idx]
            zero_prompt.text = zero_prompt.text.rsplit('Zero:', 1)[0] + f'Zero: {state.zero_m}m'
        elif key == 'enter':
            start_round()
        return

    if key == 'left mouse down':
        fire()
    if key == 'r' and state.ammo < MAG_SIZE and not state.reloading:
        state.reloading = True
        state.reload_start = time.time()


def update():
    # first-person look: yaw/pitch from mouse, no movement (this is a range)
    camera.rotation_y += mouse.velocity[0] * 40
    camera.rotation_x -= mouse.velocity[1] * 40
    camera.rotation_x = max(-80, min(80, camera.rotation_x))

    if not state.active:
        return

    now = time.time()
    elapsed = now - state.round_start
    time_left = ROUND_SECONDS - elapsed
    if time_left <= 0:
        end_round()
        return

    if now - state.last_gust >= GUST_INTERVAL:
        state.wind_speed_mps = max(0.0, state.wind_speed_mps + random.uniform(-1.8, 1.8))
        state.wind_dir_rad = (state.wind_dir_rad + random.uniform(-0.5, 0.5)) % (2 * math.pi)
        state.last_gust = now

    if state.reloading and now - state.reload_start >= RELOAD_TIME:
        state.reloading = False
        state.ammo = MAG_SIZE

    if now - state.last_spawn >= SPAWN_INTERVAL:
        state.targets.append(Target3D(tid=id(object())))
        state.last_spawn = now

    for t in list(state.targets):
        if t.expired():
            state.targets.remove(t)
            destroy(t)
        else:
            t.refresh_color()

    hud_score.text = f'Score: {state.score}'
    ammo_str = 'RELOADING' if state.reloading else '|' * state.ammo + '.' * (MAG_SIZE - state.ammo)
    hud_ammo.text = f'Ammo: {ammo_str}'
    hud_timer.text = f'{max(0, int(time_left))}s'
    hud_zero.text = f'Zero: {state.zero_m}m'
    wind_mph = state.wind_speed_mps / 0.447
    wind_deg = math.degrees(state.wind_dir_rad)
    hud_wind.text = f'Wind: {wind_mph:.0f} mph @ {wind_deg:.0f} deg'


if __name__ == '__main__':
    app.run()
