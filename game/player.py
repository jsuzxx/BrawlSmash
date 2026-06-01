import math
import pygame
from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional

from game.constants import (
    PLAYER_WIDTH, PLAYER_HEIGHT,
    WALK_SPEED, WALK_ACCEL,
    GROUND_FRICTION, AIR_FRICTION, HITSTUN_FRICTION,
    GRAVITY, MAX_FALL_SPEED,
    JUMP_FORCE, DOUBLE_JUMP_FORCE,
    BLAST_LEFT, BLAST_RIGHT, BLAST_TOP, BLAST_BOTTOM,
    RESPAWN_INVINCIBILITY_FRAMES,
)
from game.hitbox import Hitbox, Hurtbox


# ── State machine ─────────────────────────────────────────────────────────────

class PlayerState(Enum):
    IDLE       = auto()
    WALKING    = auto()
    AIRBORNE   = auto()
    ATTACKING  = auto()   # ground attack
    AIR_ATTACK = auto()   # aerial attack
    HITSTUN    = auto()
    DEAD       = auto()


# ── Attack definitions ────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AttackDef:
    """
    Frame data and properties for one attack.
    All timings are in frames (1 frame = 1/60 s).
    """
    name:        str
    startup:     int    # frames before the hitbox appears
    active:      int    # frames the hitbox is active
    recovery:    int    # frames after the hitbox disappears (no action)
    hb_offset_x: int    # hitbox center X offset (positive = in front)
    hb_offset_y: int    # hitbox center Y offset (positive = downward)
    hb_w:        int
    hb_h:        int
    damage:      float
    base_kb:     float  # B in the knockback formula
    kb_angle:    float  # degrees: 0 = right, 90 = straight up

    @property
    def total_frames(self) -> int:
        return self.startup + self.active + self.recovery


ATTACK_LIBRARY: dict[str, AttackDef] = {
    # Horizontal jab — quick poke
    "neutral": AttackDef(
        name="neutral",
        startup=4, active=6, recovery=10,
        hb_offset_x=46, hb_offset_y=0, hb_w=54, hb_h=38,
        damage=7.0, base_kb=6.0, kb_angle=38,
    ),
    # Up-tilt / up-air — vertical launcher
    "up": AttackDef(
        name="up",
        startup=5, active=5, recovery=12,
        hb_offset_x=0, hb_offset_y=-52, hb_w=40, hb_h=56,
        damage=10.0, base_kb=10.0, kb_angle=88,
    ),
    # Down-tilt — low-angle spike
    "down": AttackDef(
        name="down",
        startup=6, active=8, recovery=14,
        hb_offset_x=34, hb_offset_y=22, hb_w=62, hb_h=36,
        damage=12.0, base_kb=8.0, kb_angle=30,
    ),
}


# ── Player ────────────────────────────────────────────────────────────────────

class Player:
    def __init__(
        self,
        x: int,
        y: int,
        color: tuple,
        controls: dict,
        name: str = "P?",
        weight: float = 1.0,
        respawn_pos: Optional[tuple] = None,
    ):
        self.name        = name
        self.color       = color
        self.weight      = weight           # W in knockback formula
        self.respawn_pos = respawn_pos or (x, y)
        self.controls    = controls

        # Sub-pixel precision positions; rect is derived from these each frame
        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(x, y, PLAYER_WIDTH, PLAYER_HEIGHT)

        # Velocity (px / frame)
        self.vx: float = 0.0
        self.vy: float = 0.0
        self.facing: int = 1   # 1 = right, -1 = left

        # Ground / jump
        self.on_ground       = False
        self.jumps_remaining = 2

        # Combat
        self.damage_percent   = 0.0
        self.hurtbox          = Hurtbox(self)
        self.active_hitboxes: list[Hitbox] = []

        # Attack state
        self._atk_def:   Optional[AttackDef] = None
        self._atk_frame: int = 0

        # Timers
        self._hitstun_frames    = 0
        self._invincible_frames = 0

        # State machine
        self.state = PlayerState.AIRBORNE

        # Edge-detect jump / attack (avoid auto-repeat on held keys)
        self._prev_jump   = False
        self._prev_attack = False

    # ── Public API ────────────────────────────────────────────────────────────

    def handle_input(self, keys):
        """Process keyboard state for this frame. Call before update()."""
        c = self.controls

        jump_held   = bool(keys[c['jump']])
        attack_held = bool(keys[c['attack']])

        jump_just_pressed   = jump_held   and not self._prev_jump
        attack_just_pressed = attack_held and not self._prev_attack

        self._prev_jump   = jump_held
        self._prev_attack = attack_held

        if self.state in (PlayerState.HITSTUN, PlayerState.DEAD):
            return

        in_attack = self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK)

        # ── Horizontal movement ───────────────────────────────────────────────
        if not in_attack:
            if keys[c['left']]:
                if self.vx > -WALK_SPEED:
                    self.vx = max(self.vx - WALK_ACCEL, -WALK_SPEED)
                self.facing = -1
            elif keys[c['right']]:
                if self.vx < WALK_SPEED:
                    self.vx = min(self.vx + WALK_ACCEL, WALK_SPEED)
                self.facing = 1

        # ── Jump (edge-triggered; grab priority so up-air works) ──────────────
        jumped = False
        if jump_just_pressed and self.jumps_remaining > 0:
            force = JUMP_FORCE if self.jumps_remaining == 2 else DOUBLE_JUMP_FORCE
            self.vy = force
            self.jumps_remaining -= 1
            self.on_ground = False
            jumped = True

        # ── Attack ───────────────────────────────────────────────────────────
        # Directional modifier: holding 'up'/'down' when attack fires.
        # Because 'jump' and 'up' share the same key, the edge-detect above
        # ensures jump only fires on the FIRST frame the key is pressed.
        # On subsequent frames the key is "held", so pressing attack with it
        # still held correctly maps to an up-attack without re-triggering a jump.
        if attack_just_pressed and not jumped and not in_attack:
            if keys[c['up']]:
                self._start_attack("up")
            elif keys[c['down']]:
                self._start_attack("down")
            else:
                self._start_attack("neutral")

    def update(self, platforms):
        """Advance physics, combat, and state machine by one frame."""
        self._update_physics(platforms)
        self._update_combat()
        self._update_state()
        self._check_blast_zones()

    def receive_hit(self, hitbox: Hitbox):
        """Apply damage and knockback from an incoming hitbox."""
        if self._invincible_frames > 0 or self.state == PlayerState.DEAD:
            return

        self.damage_percent += hitbox.damage

        kb        = self._compute_knockback(hitbox.damage, hitbox.base_kb)
        angle_rad = math.radians(hitbox.kb_angle)
        self.vx   =  math.cos(angle_rad) * kb * hitbox.owner.facing
        self.vy   = -math.sin(angle_rad) * kb   # negative Y = upward

        self._hitstun_frames = max(6, int(kb * 0.65))
        self.state     = PlayerState.HITSTUN
        self.on_ground = False

    def draw(self, surface: pygame.Surface, debug: bool = False):
        # Flicker during invincibility (toggle every 4 frames)
        if self._invincible_frames > 0 and (self._invincible_frames // 4) % 2 == 1:
            color = (200, 200, 225)
        else:
            color = self.color

        pygame.draw.rect(surface, color, self.rect, border_radius=7)
        self._draw_face(surface)

        # Hitboxes always visible; hurtbox only in debug mode
        if debug:
            self.hurtbox.draw(surface)
        for hb in self.active_hitboxes:
            hb.draw(surface)

    # ── Private: combat ───────────────────────────────────────────────────────

    def _compute_knockback(self, damage: float, base_kb: float) -> float:
        """
        BrawlSmash knockback formula:
            KB = B + ((D × P × W) / 10)
        B = base knockback, D = attack damage,
        P = victim's current damage %, W = victim's weight factor.
        """
        kb = base_kb + ((damage * self.damage_percent * self.weight) / 10.0)
        return min(kb, 55.0)   # hard ceiling prevents escape-velocity bugs

    def _start_attack(self, name: str):
        atk = ATTACK_LIBRARY.get(name)
        if atk is None:
            return
        self._atk_def   = atk
        self._atk_frame = 0
        self.state = PlayerState.ATTACKING if self.on_ground else PlayerState.AIR_ATTACK

    def _tick_attack(self):
        if self._atk_def is None:
            return
        atk = self._atk_def
        self._atk_frame += 1

        # Spawn hitbox on the first active frame
        if self._atk_frame == atk.startup + 1:
            self.active_hitboxes.append(Hitbox(
                owner=self,
                offset_x=atk.hb_offset_x,
                offset_y=atk.hb_offset_y,
                width=atk.hb_w,
                height=atk.hb_h,
                damage=atk.damage,
                base_kb=atk.base_kb,
                kb_angle=atk.kb_angle,
                duration=atk.active,
            ))

        if self._atk_frame >= atk.total_frames:
            self._atk_def   = None
            self._atk_frame = 0

    # ── Private: physics ──────────────────────────────────────────────────────

    def _update_physics(self, platforms):
        # Gravity
        if not self.on_ground:
            self.vy = min(self.vy + GRAVITY, MAX_FALL_SPEED)

        # Friction (horizontal) — hitstun uses very slow decay to preserve knockback arc
        if self.state == PlayerState.HITSTUN:
            self.vx *= HITSTUN_FRICTION
        elif self.on_ground:
            self.vx *= GROUND_FRICTION
        else:
            self.vx *= AIR_FRICTION

        # Move X, then Y separately for clean collision resolution
        self.x += self.vx
        self.rect.x = int(self.x)

        old_bottom = self.rect.bottom
        self.y += self.vy
        self.rect.y = int(self.y)

        self.on_ground = False
        self._resolve_platforms(platforms, old_bottom)

    def _resolve_platforms(self, platforms, old_bottom: int):
        for platform in platforms:
            # Passthrough condition: player was above platform top last frame,
            # is falling (vy >= 0), and now overlaps the platform rect.
            if not (
                self.vy >= 0
                and old_bottom <= platform.rect.top + 2
                and self.rect.bottom > platform.rect.top
                and self.rect.right  > platform.rect.left
                and self.rect.left   < platform.rect.right
            ):
                continue
            self.rect.bottom = platform.rect.top
            self.y           = float(self.rect.y)
            self.vy          = 0.0
            self.on_ground   = True
            self.jumps_remaining = 2

    # ── Private: update passes ────────────────────────────────────────────────

    def _update_combat(self):
        # Expire dead hitboxes
        self.active_hitboxes = [hb for hb in self.active_hitboxes if hb.active]
        for hb in self.active_hitboxes:
            hb.update()

        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            self._tick_attack()

        if self.state == PlayerState.HITSTUN:
            self._hitstun_frames -= 1
            if self._hitstun_frames < 0:
                self._hitstun_frames = 0

        if self._invincible_frames > 0:
            self._invincible_frames -= 1

    def _update_state(self):
        if self.state == PlayerState.DEAD:
            return

        # Stay in attack until animation completes
        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            if self._atk_def is not None:
                return

        # Stay in hitstun until frames expire
        if self.state == PlayerState.HITSTUN:
            if self._hitstun_frames > 0:
                return

        # Derive state from physics
        if self.on_ground:
            self.state = PlayerState.WALKING if abs(self.vx) > 0.3 else PlayerState.IDLE
        else:
            self.state = PlayerState.AIRBORNE

    def _check_blast_zones(self):
        if (
            self.rect.x      < BLAST_LEFT   or
            self.rect.right  > BLAST_RIGHT  or
            self.rect.y      < BLAST_TOP    or
            self.rect.bottom > BLAST_BOTTOM
        ):
            self._respawn()

    def _respawn(self):
        rx, ry = self.respawn_pos
        self.x, self.y = float(rx), float(ry)
        self.rect.topleft = (rx, ry)
        self.vx = self.vy = 0.0
        self.damage_percent = 0.0
        self.on_ground      = False
        self.jumps_remaining = 2
        self._hitstun_frames = 0
        self.active_hitboxes.clear()
        self._atk_def   = None
        self._atk_frame = 0
        self.state = PlayerState.AIRBORNE
        self._invincible_frames = RESPAWN_INVINCIBILITY_FRAMES

    # ── Private: visuals ──────────────────────────────────────────────────────

    def _draw_face(self, surface: pygame.Surface):
        """Simple eye indicator for facing direction."""
        eye_x = self.rect.centerx + 14 * self.facing
        eye_y = self.rect.top + 18
        pygame.draw.circle(surface, (255, 255, 255), (eye_x, eye_y), 6)
        pygame.draw.circle(surface, (20, 20, 20),
                           (eye_x + 2 * self.facing, eye_y), 3)
