# Rifle Shooting Gallery

Mouse-driven target practice game, built to accept a real USB light gun
later with zero code changes (light guns like AimTrak/Sinden emulate a
standard mouse: aim = cursor position, trigger = left click).

## Requirements

```bash
sudo apt install -y python3-pygame
```

## Run

```bash
python3 gallery.py
```

Needs a real X11/Wayland display session (XFCE or similar) -- will not
run from a raw console/tty.

## Controls

- Mouse move = aim
- Left click = fire
- R = reload (once magazine is empty)
- ESC = quit

## Modes

1. **Solo Practice** -- 60 second free-fire round, score tracked
2. **Rival Mode** -- two players each get a 60s round, higher score wins

## Roadmap

- [ ] Physical light gun support (should work automatically -- untested)
- [ ] Difficulty levels (target speed/spawn rate)
- [ ] Sound effects
- [ ] Persistent high-score leaderboard
