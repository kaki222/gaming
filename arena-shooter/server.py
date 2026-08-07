"""
server.py -- authoritative multiplayer game server.

Runs the real game state: every player's position/health/score lives
here, not on any client. Clients report their own movement (trusted,
for simplicity -- see note in receive_loop) and report WHEN they
fired, but the server alone decides whether a shot landed, using
hitscan.find_closest_hit() against its own copy of player positions.
This is what makes it genuine multiplayer rather than two clients
politely agreeing with each other.

Run standalone:
    python3 server.py [port]
"""
import socket
import sys
import threading
import time
import random

import shared
import hitscan


class Player:
    def __init__(self, pid, conn, addr, name):
        self.pid = pid
        self.conn = conn
        self.addr = addr
        self.name = name
        x, y, z = random.choice(shared.SPAWN_POINTS)
        self.pos = [x, y, z]
        self.yaw = 0.0
        self.health = shared.MAX_HEALTH
        self.score = 0
        self.alive = True
        self.last_shot_time = 0.0
        self.lock = threading.Lock()

    def to_state_dict(self):
        with self.lock:
            return {
                "pos": list(self.pos),
                "yaw": self.yaw,
                "health": self.health,
                "score": self.score,
                "alive": self.alive,
                "name": self.name,
            }


class GameServer:
    def __init__(self, port=shared.DEFAULT_PORT):
        self.port = port
        self.players = {}          # pid -> Player
        self.next_pid = 1
        self.players_lock = threading.Lock()
        self.running = False
        self.sock = None

    # ---------------- connection handling ----------------

    def start(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("0.0.0.0", self.port))
        self.sock.listen(8)
        self.running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()
        threading.Thread(target=self._tick_loop, daemon=True).start()

    def stop(self):
        self.running = False
        try:
            self.sock.close()
        except OSError:
            pass
        with self.players_lock:
            for p in self.players.values():
                try:
                    p.conn.close()
                except OSError:
                    pass

    def _accept_loop(self):
        while self.running:
            try:
                conn, addr = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._handle_client, args=(conn, addr), daemon=True).start()

    def _handle_client(self, conn, addr):
        reader = shared.make_line_reader(conn)
        pid = None
        try:
            first = next(reader)
            if first is None or first.get("type") != "join":
                conn.close()
                return
            name = str(first.get("name", "player"))[:24]

            with self.players_lock:
                pid = self.next_pid
                self.next_pid += 1
                player = Player(pid, conn, addr, name)
                self.players[pid] = player

            shared.send_json(conn, {"type": "welcome", "pid": pid})

            for msg in reader:
                if msg is None:
                    break
                self._handle_message(pid, msg)
        except (OSError, StopIteration):
            pass
        finally:
            with self.players_lock:
                self.players.pop(pid, None)
            try:
                conn.close()
            except OSError:
                pass

    def _handle_message(self, pid, msg):
        with self.players_lock:
            player = self.players.get(pid)
        if player is None:
            return

        mtype = msg.get("type")

        if mtype == "input":
            # NOTE: client-authoritative movement, trusted as-is.
            # A hardened version would validate speed/collision
            # server-side too; flagged here rather than silently
            # pretending this is anti-cheat-proof.
            pos = msg.get("pos")
            yaw = msg.get("yaw")
            if isinstance(pos, list) and len(pos) == 3:
                x, z = shared.clamp_to_arena(pos[0], pos[2])
                with player.lock:
                    if player.alive:
                        player.pos = [x, pos[1], z]
                        player.yaw = float(yaw) if yaw is not None else player.yaw

        elif mtype == "shoot":
            self._handle_shoot(pid, msg)

        elif mtype == "leave":
            with self.players_lock:
                self.players.pop(pid, None)

    def _handle_shoot(self, shooter_id, msg):
        with self.players_lock:
            shooter = self.players.get(shooter_id)
        if shooter is None or not shooter.alive:
            return

        now = time.time()
        with shooter.lock:
            if now - shooter.last_shot_time < shared.FIRE_COOLDOWN:
                return
            shooter.last_shot_time = now

        origin = msg.get("origin")
        direction = msg.get("dir")
        if not (isinstance(origin, list) and isinstance(direction, list)):
            return

        with self.players_lock:
            candidates = {
                pid: tuple(p.pos) for pid, p in self.players.items()
                if p.alive and pid != shooter_id
            }

        target_id, _dist = hitscan.find_closest_hit(
            tuple(origin), tuple(direction), candidates,
            radius=shared.PLAYER_RADIUS, height=shared.PLAYER_HEIGHT,
            exclude_id=shooter_id,
        )
        if target_id is None:
            return

        with self.players_lock:
            target = self.players.get(target_id)
        if target is None:
            return

        with target.lock:
            if not target.alive:
                return
            target.health -= shared.DAMAGE_PER_HIT
            health_after = target.health
            died = target.health <= 0
            if died:
                target.alive = False

        self._broadcast({
            "type": "hit", "shooter_id": shooter_id, "target_id": target_id,
            "damage": shared.DAMAGE_PER_HIT, "target_health_after": health_after,
        })

        if died:
            with shooter.lock:
                shooter.score += 1
            self._broadcast({"type": "death", "target_id": target_id, "shooter_id": shooter_id})
            threading.Timer(shared.RESPAWN_DELAY, self._respawn, args=(target_id,)).start()

    def _respawn(self, pid):
        with self.players_lock:
            player = self.players.get(pid)
        if player is None:
            return
        x, y, z = random.choice(shared.SPAWN_POINTS)
        with player.lock:
            player.pos = [x, y, z]
            player.health = shared.MAX_HEALTH
            player.alive = True
        self._broadcast({"type": "respawn", "pid": pid, "pos": [x, y, z]})

    # ---------------- broadcast / tick ----------------

    def _broadcast(self, msg):
        with self.players_lock:
            targets = list(self.players.values())
        for p in targets:
            try:
                shared.send_json(p.conn, msg)
            except OSError:
                pass

    def _tick_loop(self):
        while self.running:
            with self.players_lock:
                state = {pid: p.to_state_dict() for pid, p in self.players.items()}
            self._broadcast({"type": "state", "players": state})
            time.sleep(shared.TICK_INTERVAL)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else shared.DEFAULT_PORT
    server = GameServer(port)
    server.start()
    print(f"Server listening on port {port}. Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        server.stop()
