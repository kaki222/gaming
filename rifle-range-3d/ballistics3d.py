"""
ballistics3d.py -- pure physics, no rendering dependencies.

Real 3D ballistic simulation, as opposed to the 2D game's flat-screen
mrad approximation. The key physical fact this models: a scope sits
some height ABOVE the bore (the barrel). Since the sight line is
straight but the bullet's path is a gravity-bent parabola launched
from a lower, slightly-upward-angled point, the two lines cross at
exactly one distance -- the zero range. Point-of-aim only equals
point-of-impact there. This is why real rifles need zeroing, and it's
the same reason `run_range_round`'s BDC reticle worked in 2D -- here
we get to simulate it directly.

Coordinate convention: everything is expressed relative to the
SIGHT LINE (the straight line from the shooter's eye through the
reticle to infinity) -- i.e. the camera's forward/right/up axes at
the moment of firing:
  - forward_dist : meters along the sight line (~ meters along bore,
                    since the boresight angle is tiny)
  - vertical      : meters above(+)/below(-) the sight line
  - lateral       : meters right(+)/left(-) of the sight line
"""
import math

GRAVITY = 9.8              # m/s^2
MUZZLE_VELOCITY = 820.0    # m/s, generic centerfire rifle
SCOPE_HEIGHT_M = 0.05      # meters, scope optical axis above bore axis
WIND_K = 0.14              # tuning constant, simplified linear drift model


def boresight_angle(zero_m, v0=MUZZLE_VELOCITY, g=GRAVITY, h0=SCOPE_HEIGHT_M):
    """
    Angle (radians) the bore must be elevated above the sight line so
    the bullet's path crosses back through the sight line exactly at
    zero_m. Small-angle approximation (valid for rifle-scale angles).
    """
    t_zero = zero_m / v0
    return (h0 + 0.5 * g * t_zero ** 2) / (v0 * t_zero)


def trajectory_vertical(t, theta, v0=MUZZLE_VELOCITY, g=GRAVITY, h0=SCOPE_HEIGHT_M):
    """
    Vertical position (meters) of the bullet relative to the sight
    line at time t after firing, given boresight angle theta.
    At t=0 this is -h0 (bullet starts below the sight line, at the
    bore) since the scope sits above the barrel.
    """
    return -h0 + theta * v0 * t - 0.5 * g * t ** 2


def trajectory_lateral(t, wind_speed_mps, wind_dir_rad, k=WIND_K):
    """
    Lateral position (meters) relative to the sight line at time t,
    due to a simplified constant crosswind. Positive = drifts right.
    wind_dir_rad = 0 means wind blowing directly left-to-right
    across the shooter's position (full sideways push); use sin()
    so a headwind/tailwind (0 or pi) contributes no lateral drift.
    """
    return wind_speed_mps * math.sin(wind_dir_rad) * t * k


def simulate_shot(targets, zero_m, wind_speed_mps=0.0, wind_dir_rad=0.0,
                   v0=MUZZLE_VELOCITY, g=GRAVITY, h0=SCOPE_HEIGHT_M,
                   max_range_m=500.0, dt=0.002):
    """
    Steps a bullet forward in small time increments along the bore
    axis, applying gravity drop and wind drift, and checks for a
    collision with each target's true 3D position.

    targets: list of dicts, each with:
        'id'          -- anything identifying the target
        'distance_m'  -- meters along the sight line
        'lateral_m'   -- meters right(+)/left(-) of sight line
        'height_m'    -- meters above(+)/below(-) sight line
        'radius_m'    -- collision radius, meters

    Returns the 'id' of the first target hit, or None if the bullet
    reaches max_range_m without hitting anything.
    """
    theta = boresight_angle(zero_m, v0, g, h0)
    t = 0.0
    step_dist = v0 * dt
    while True:
        forward_dist = v0 * t
        if forward_dist > max_range_m:
            return None
        vert = trajectory_vertical(t, theta, v0, g, h0)
        lat = trajectory_lateral(t, wind_speed_mps, wind_dir_rad)
        for tg in targets:
            if abs(forward_dist - tg['distance_m']) <= step_dist:
                dy = vert - tg['height_m']
                dx = lat - tg['lateral_m']
                if (dx * dx + dy * dy) ** 0.5 <= tg['radius_m']:
                    return tg['id']
        t += dt
