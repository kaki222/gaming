"""
shared.py -- constants and wire protocol shared by server.py and client.py.
Keeping these in one place means the server's hit detection and the
client's rendering can never silently disagree about arena size,
player hitbox radius, etc.
"""
import json
import socket

# ---------- networking ----------
DEFAULT_PORT = 5566
TICK_RATE_HZ = 20
TICK_INTERVAL = 1.0 / TICK_RATE_HZ

# ---------- arena ----------
ARENA_HALF_SIZE = 20.0          # meters, arena is a square from -20..20
PLAYER_RADIUS = 0.5             # meters, hitbox radius for shot detection
PLAYER_HEIGHT = 1.8             # meters, for avatar scale / eye height /
                                 # capsule hitbox height above ground
MOVE_SPEED = 6.0                # meters/sec
SPAWN_POINTS = [
    (-15.0, 0.0, -15.0), (15.0, 0.0, -15.0),
    (-15.0, 0.0, 15.0), (15.0, 0.0, 15.0),
    (0.0, 0.0, -18.0), (0.0, 0.0, 18.0),
]

# simple box obstacles for cover: (center_x, center_z, half_width, half_depth, half_height)
ARENA_WALLS = [
    (0.0, 0.0, 1.5, 1.5, 1.5),
    (-8.0, 6.0, 1.0, 3.0, 1.5),
    (8.0, -6.0, 1.0, 3.0, 1.5),
    (-8.0, -6.0, 3.0, 1.0, 1.5),
    (8.0, 6.0, 3.0, 1.0, 1.5),
]

# ---------- combat ----------
MAX_HEALTH = 100
DAMAGE_PER_HIT = 25
RESPAWN_DELAY = 2.0              # seconds
FIRE_COOLDOWN = 0.22             # seconds between shots (~270 rpm)

# ---------- wire protocol ----------
# Every message is a JSON object, one per line, newline-delimited.
# Client -> Server:
#   {"type": "join", "name": str}
#   {"type": "input", "pos": [x,y,z], "yaw": float}
#   {"type": "shoot", "origin": [x,y,z], "dir": [x,y,z]}
#   {"type": "leave"}
# Server -> Client:
#   {"type": "welcome", "pid": int}
#   {"type": "state", "players": {pid: {"pos":[..], "yaw":.., "health":.., "score":.., "alive":bool, "name":str}}}
#   {"type": "hit", "shooter_id": int, "target_id": int, "damage": int, "target_health_after": int}
#   {"type": "death", "target_id": int, "shooter_id": int}
#   {"type": "respawn", "pid": int, "pos": [x,y,z]}


def send_json(sock, obj):
    """Send one JSON message, newline-delimited. Raises on socket errors."""
    data = (json.dumps(obj) + "\n").encode("utf-8")
    sock.sendall(data)


def make_line_reader(sock):
    """
    Returns a generator that yields parsed JSON objects from a socket,
    buffering partial reads until a full newline-delimited message is
    available. Yields None on a clean disconnect (recv returns b'').
    """
    buf = b""
    while True:
        try:
            chunk = sock.recv(4096)
        except OSError:
            yield None
            return
        if not chunk:
            yield None
            return
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if not line.strip():
                continue
            try:
                yield json.loads(line.decode("utf-8"))
            except json.JSONDecodeError:
                continue


def clamp_to_arena(x, z):
    x = max(-ARENA_HALF_SIZE, min(ARENA_HALF_SIZE, x))
    z = max(-ARENA_HALF_SIZE, min(ARENA_HALF_SIZE, z))
    return x, z
