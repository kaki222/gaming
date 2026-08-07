# Arena Shooter

Real networked multiplayer PvP arena shooter, built on Ursina/Panda3D.
Blocky Roblox-style avatars, authoritative server (server decides every
hit, not the clients), capsule-shaped hit detection so shots register
correctly at any height (feet, chest, or headshots).

## Architecture

- `shared.py` -- constants + wire protocol, imported by both sides so
  server and client can never disagree about arena size, hitbox
  dimensions, etc.
- `hitscan.py` -- pure ray-vs-capsule hit math, no networking or
  rendering dependencies. Fully unit-testable in isolation.
- `server.py` -- authoritative game server. Tracks every player's real
  position/health/score, resolves every shot itself via `hitscan.py`.
  Clients report movement and "I fired," never "I hit."
- `avatar.py` -- procedural blocky humanoid (head/torso/arm/leg cubes),
  generic low-poly style.
- `client.py` -- Ursina renderer + input. Connects to a running server,
  sends this player's input/shots, renders every other connected
  player from the server's broadcasts.

## Running it

**1. Start the server** (on whichever machine will host):
```bash
pip install -r requirements.txt   # only needed on client machines for ursina;
                                   # server.py itself has no extra dependencies
python3 server.py            # defaults to port 5566
python3 server.py 5566       # or specify a port
```

**2. Start a client on each player's machine:**
```bash
pip install -r requirements.txt
python3 client.py <server_ip> [port] [your_name]

# same machine as the server:
python3 client.py 127.0.0.1 5566 Alice

# over LAN, from another machine:
python3 client.py 192.168.1.42 5566 Bob
```

Run as many clients as you want players -- each is an independent
connection.

## Controls

- Mouse: look/aim
- Left click: fire (rate-limited server-side, ~270rpm)
- WASD: move
- ESC: quit / leave

## Notes

- Movement is currently client-reported (trusted), while every hit is
  server-resolved (not trusted from clients). A hardened version would
  also validate movement speed/collision server-side -- flagged in
  `server.py` rather than silently pretending this is anti-cheat-proof.
- For play across the internet (not just LAN), the host needs to
  forward the chosen port, or use a relay/VPN (e.g. Tailscale, Hamachi).
