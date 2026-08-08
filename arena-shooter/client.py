"""
client.py -- Ursina multiplayer arena client.

Connects to a running server.py over TCP, sends this player's own
movement/shots, and renders the authoritative world state broadcast
back by the server -- including every other connected player as a
blocky avatar. The server, not this client, decides who's hit.

Run:
    python3 client.py <server_ip> [port] [player_name]
"""
import sys
import socket
import threading
import time
import math

from ursina import (
    Ursina, Entity, Text, Sky, DirectionalLight, AmbientLight,
    color, camera, mouse, held_keys, application, destroy, window,
)

import shared
import avatar


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 client.py <server_ip> [port] [player_name]")
        sys.exit(1)
    server_ip = sys.argv[1]
    port = int(sys.argv[2]) if len(sys.argv) > 2 else shared.DEFAULT_PORT
    player_name = sys.argv[3] if len(sys.argv) > 3 else "Player"

    sock = socket.create_connection((server_ip, port), timeout=5)
    shared.send_json(sock, {"type": "join", "name": player_name})
    reader = shared.make_line_reader(sock)
    welcome = next(reader)
    if welcome is None or welcome.get("type") != "welcome":
        print("Failed to join server.")
        sys.exit(1)
    my_pid = welcome["pid"]
    print(f"Connected as pid {my_pid}")

    # shared mutable state, updated by the network thread, read by update()
    net_state = {"players": {}, "lock": threading.Lock()}
    incoming_events = []       # (type, payload) tuples, drained each frame
    events_lock = threading.Lock()

    def network_loop():
        for msg in reader:
            if msg is None:
                break
            mtype = msg.get("type")
            if mtype == "state":
                with net_state["lock"]:
                    net_state["players"] = msg["players"]
            else:
                with events_lock:
                    incoming_events.append(msg)

    threading.Thread(target=network_loop, daemon=True).start()

    # ---------------- Ursina scene setup ----------------
    app = Ursina(borderless=False)
    window.title = f"Arena Shooter -- {player_name}"

    Sky()
    DirectionalLight(y=10, z=5, rotation=(45, -45, 0), shadows=False)
    AmbientLight(color=color.rgba(120, 120, 130, 0.6))

    Entity(model='plane', scale=(shared.ARENA_HALF_SIZE * 2, 1, shared.ARENA_HALF_SIZE * 2),
           y=0, color=color.rgb(70, 100, 65))

    for cx, cz, hw, hd, hh in shared.ARENA_WALLS:
        Entity(model='cube', position=(cx, hh, cz), scale=(hw * 2, hh * 2, hd * 2),
               color=color.rgb(120, 115, 110))

    reticle = Text(text='+', origin=(0, 0), scale=2, color=color.lime, position=(0, 0))
    hud_health = Text(text='Health: 100', position=(-0.85, 0.46), scale=1.3, color=color.white)
    hud_score = Text(text='Score: 0', position=(-0.85, 0.40), scale=1.3, color=color.white)
    hud_players = Text(text='', position=(0.6, 0.46), scale=0.9, color=color.gray)
    hud_status = Text(text='', origin=(0, 0), position=(0, 0.15), scale=2, color=color.red)

    camera.position = (0, shared.PLAYER_HEIGHT, 0)
    mouse.locked = True     # grabs input focus immediately on launch --
                             # without this, GNOME (and most window
                             # managers) won't route keyboard/mouse
                             # events to the window until the user
                             # manually clicks inside it first
    my_pos = [0.0, 0.0, 0.0]
    my_alive = [True]
    my_health = [shared.MAX_HEALTH]
    my_score = [0]

    avatars = {}   # pid -> avatar root entity

    last_input_send = [0.0]
    last_fire_time = [0.0]

    def send_input():
        try:
            shared.send_json(sock, {
                "type": "input",
                "pos": [my_pos[0], my_pos[1], my_pos[2]],
                "yaw": camera.rotation_y,
            })
        except OSError:
            pass

    def fire():
        now = time.time()
        if now - last_fire_time[0] < shared.FIRE_COOLDOWN:
            return
        last_fire_time[0] = now
        yaw_rad = math.radians(camera.rotation_y)
        pitch_rad = math.radians(camera.rotation_x)
        direction = [
            math.sin(yaw_rad) * math.cos(pitch_rad),
            -math.sin(pitch_rad),
            math.cos(yaw_rad) * math.cos(pitch_rad),
        ]
        origin = [my_pos[0], my_pos[1] + shared.PLAYER_HEIGHT * 0.9, my_pos[2]]
        try:
            shared.send_json(sock, {"type": "shoot", "origin": origin, "dir": direction})
        except OSError:
            pass

    def input(key):
        if key == 'escape':
            try:
                shared.send_json(sock, {"type": "leave"})
            except OSError:
                pass
            application.quit()
            sys.exit()
        if key == 'left mouse down' and my_alive[0]:
            fire()

    def update():
        camera.rotation_y += mouse.velocity[0] * 40
        camera.rotation_x -= mouse.velocity[1] * 40
        camera.rotation_x = max(-80, min(80, camera.rotation_x))

        if my_alive[0]:
            yaw_rad = math.radians(camera.rotation_y)
            move_x = move_z = 0.0
            if held_keys['w']:
                move_x += math.sin(yaw_rad); move_z += math.cos(yaw_rad)
            if held_keys['s']:
                move_x -= math.sin(yaw_rad); move_z -= math.cos(yaw_rad)
            if held_keys['a']:
                move_x -= math.cos(yaw_rad); move_z += math.sin(yaw_rad)
            if held_keys['d']:
                move_x += math.cos(yaw_rad); move_z -= math.sin(yaw_rad)
            norm = math.hypot(move_x, move_z)
            if norm > 0:
                dt = time.dt if hasattr(time, 'dt') else 1 / 60
                my_pos[0] += (move_x / norm) * shared.MOVE_SPEED * dt
                my_pos[2] += (move_z / norm) * shared.MOVE_SPEED * dt
                my_pos[0], my_pos[2] = shared.clamp_to_arena(my_pos[0], my_pos[2])
            camera.position = (my_pos[0], shared.PLAYER_HEIGHT, my_pos[2])

        now = time.time()
        if now - last_input_send[0] > 0.05:  # 20Hz input send
            send_input()
            last_input_send[0] = now

        # drain events (hit/death/respawn) received since last frame
        with events_lock:
            events = incoming_events[:]
            incoming_events.clear()
        for msg in events:
            mtype = msg.get("type")
            if mtype == "hit" and msg.get("target_id") == my_pid:
                my_health[0] = msg.get("target_health_after", my_health[0])
            if mtype == "hit" and msg.get("shooter_id") == my_pid:
                my_score[0] += 0  # score updates via state broadcast (name/score), not here
            if mtype == "death" and msg.get("target_id") == my_pid:
                my_alive[0] = False
                hud_status.text = 'YOU DIED'
            if mtype == "respawn" and msg.get("pid") == my_pid:
                my_alive[0] = True
                my_health[0] = shared.MAX_HEALTH
                my_pos[0], my_pos[1], my_pos[2] = msg["pos"]
                hud_status.text = ''

        # sync avatars for all OTHER players from the latest state broadcast
        with net_state["lock"]:
            players_snapshot = dict(net_state["players"])

        seen_pids = set()
        for pid_str, pdata in players_snapshot.items():
            pid = int(pid_str)
            seen_pids.add(pid)
            if pid == my_pid:
                my_score[0] = pdata.get("score", my_score[0])
                continue
            if pid not in avatars:
                avatars[pid] = avatar.make_avatar(avatar.color_for_pid(pid))
            root = avatars[pid]
            px, py, pz = pdata["pos"]
            root.position = (px, py, pz)
            root.rotation_y = pdata.get("yaw", 0)
            root.enabled = pdata.get("alive", True)

        for pid in list(avatars.keys()):
            if pid not in seen_pids:
                destroy(avatars[pid])
                del avatars[pid]

        hud_health.text = f'Health: {max(0, my_health[0])}'
        hud_score.text = f'Score: {my_score[0]}'
        names = [f'{d.get("name","?")}: {d.get("score",0)}' for d in players_snapshot.values()]
        hud_players.text = '\n'.join(names)

    app.run()


if __name__ == "__main__":
    main()
