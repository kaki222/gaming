"""
hitscan.py -- pure ray-vs-sphere hit detection, no networking or
rendering dependencies. This is what the server calls to authoritatively
decide whether a shot connects -- the client never gets to declare a
hit itself, only report that it fired. That's what makes this "real"
PvP: the server is the single source of truth, so a client can't just
lie about landing a hit.
"""
import math


def normalize(v):
    length = math.sqrt(sum(c * c for c in v))
    if length == 0:
        return (0.0, 0.0, 0.0)
    return (v[0] / length, v[1] / length, v[2] / length)


def ray_sphere_hit(origin, direction, sphere_center, sphere_radius, max_dist=200.0):
    """
    Returns True if a ray from `origin` along normalized `direction`
    intersects a sphere at `sphere_center` with `sphere_radius`,
    within max_dist. Standard ray-sphere intersection via the
    quadratic formula, but we only need to know IF it hits, and at
    what distance, not the exact point.
    """
    ox, oy, oz = origin
    dx, dy, dz = direction
    cx, cy, cz = sphere_center

    # vector from ray origin to sphere center
    lx, ly, lz = cx - ox, cy - oy, cz - oz

    # projection of that vector onto the ray direction
    tca = lx * dx + ly * dy + lz * dz
    if tca < 0:
        return False, None  # sphere is behind the ray origin

    # squared distance from sphere center to the closest point on the ray
    d2 = (lx * lx + ly * ly + lz * lz) - tca * tca
    r2 = sphere_radius * sphere_radius
    if d2 > r2:
        return False, None  # ray passes outside the sphere

    thc = math.sqrt(r2 - d2)
    t0 = tca - thc  # first intersection distance
    if t0 < 0 or t0 > max_dist:
        return False, None

    return True, t0


def ray_capsule_hit(origin, direction, base_pos, height, radius, max_dist=200.0):
    """
    A player standing upright is much better represented as a vertical
    CAPSULE (a cylinder with rounded caps, running from base_pos up to
    base_pos + height) than as a single sphere -- a sphere either sits
    at the feet (missing head/chest shots) or at chest height (missing
    headshots and leg shots), whereas a capsule covers the whole body.

    base_pos: (x, y, z) at the BOTTOM of the player (ground level).
    height: vertical extent of the cylindrical part, meters.
    radius: capsule radius, meters.

    Returns (hit: bool, distance: float or None).
    """
    direction = normalize(direction)
    ox, oy, oz = origin
    dx, dy, dz = direction
    cx, cy, cz = base_pos

    ex, ez = ox - cx, oz - cz  # ray origin relative to the capsule's vertical axis

    horiz_d2 = dx * dx + dz * dz
    if horiz_d2 > 1e-9:
        # closest approach of the ray to the vertical axis line, ignoring y
        t_star = -(dx * ex + dz * ez) / horiz_d2
        t_star = max(0.0, t_star)
    else:
        # ray is (near-)vertical: horizontal position is constant, use t=0
        # as the reference point for the horizontal-distance check below
        t_star = 0.0

    rx = ex + t_star * dx
    rz = ez + t_star * dz
    horiz_dist = math.sqrt(rx * rx + rz * rz)

    if horiz_dist > radius:
        return False, None

    if horiz_d2 > 1e-9:
        # single closest-approach point in y; check it falls within the
        # capsule's vertical span (padded by radius for the rounded caps)
        y_at_t = oy + t_star * dy
        if (cy - radius) <= y_at_t <= (cy + height + radius) and 0 <= t_star <= max_dist:
            return True, t_star
        return False, None
    else:
        # near-vertical shot: horizontal distance is constant along the
        # whole ray, so find the range of t where y falls in the
        # capsule's vertical span, and report the nearest valid t
        if abs(dy) < 1e-9:
            return False, None  # direction is ~zero vector, degenerate
        y_lo, y_hi = cy - radius, cy + height + radius
        t_a = (y_lo - oy) / dy
        t_b = (y_hi - oy) / dy
        t_lo, t_hi = min(t_a, t_b), max(t_a, t_b)
        t_lo = max(t_lo, 0.0)
        if t_lo > t_hi or t_lo > max_dist:
            return False, None
        return True, t_lo


def find_closest_hit(origin, direction, candidates, radius, height, exclude_id=None, max_dist=200.0):
    """
    candidates: dict of {id: (x, y, z)} -- ground-level (feet) position
    of each currently-alive player. Returns (hit_id, distance) for the
    CLOSEST valid hit along the ray, or (None, None) if nothing was hit.
    exclude_id lets the shooter's own position be skipped.
    """
    direction = normalize(direction)
    best_id = None
    best_dist = None
    for cid, pos in candidates.items():
        if cid == exclude_id:
            continue
        hit, dist = ray_capsule_hit(origin, direction, pos, height, radius, max_dist)
        if hit and (best_dist is None or dist < best_dist):
            best_id = cid
            best_dist = dist
    return best_id, best_dist
