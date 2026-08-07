"""
avatar.py -- procedurally-built blocky humanoid, in the visual spirit
of Roblox's classic block-person silhouette (head cube, torso block,
rectangular limbs). This is a generic low-poly style, not a copy of
any specific copyrighted character model.
"""
from ursina import Entity, color


def make_avatar(base_color, position=(0, 0, 0)):
    """
    Returns a parent Entity with head/torso/arm/leg child cubes
    attached, sized to roughly PLAYER_HEIGHT. Moving/rotating the
    returned root moves the whole figure together.
    """
    root = Entity(position=position)

    Entity(parent=root, model='cube', color=base_color,
           scale=(0.5, 0.7, 0.3), position=(0, 1.15, 0))          # torso

    Entity(parent=root, model='cube', color=color.rgb(255, 213, 170),
           scale=(0.4, 0.4, 0.4), position=(0, 1.7, 0))            # head

    Entity(parent=root, model='cube', color=base_color,
           scale=(0.15, 0.7, 0.15), position=(-0.35, 1.15, 0))     # left arm
    Entity(parent=root, model='cube', color=base_color,
           scale=(0.15, 0.7, 0.15), position=(0.35, 1.15, 0))      # right arm

    Entity(parent=root, model='cube', color=color.rgb(60, 60, 90),
           scale=(0.2, 0.75, 0.2), position=(-0.13, 0.4, 0))       # left leg
    Entity(parent=root, model='cube', color=color.rgb(60, 60, 90),
           scale=(0.2, 0.75, 0.2), position=(0.13, 0.4, 0))        # right leg

    return root


AVATAR_COLORS = [
    color.rgb(220, 60, 60), color.rgb(60, 120, 220), color.rgb(60, 200, 100),
    color.rgb(230, 200, 40), color.rgb(190, 90, 220), color.rgb(240, 150, 40),
]


def color_for_pid(pid):
    return AVATAR_COLORS[pid % len(AVATAR_COLORS)]
