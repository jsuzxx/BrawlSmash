import math
import pygame
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

from game.constants import (
    PLAYER_WIDTH, PLAYER_HEIGHT,
    WALK_SPEED, WALK_ACCEL, RUN_SPEED, RUN_ACCEL, WALK_TO_RUN_FRAMES,
    GROUND_FRICTION, AIR_FRICTION, HITSTUN_FRICTION,
    GRAVITY, MAX_FALL_SPEED, FAST_FALL_SPEED,
    JUMP_FORCE, DOUBLE_JUMP_FORCE,
    BLAST_LEFT, BLAST_RIGHT, BLAST_TOP, BLAST_BOTTOM,
    RESPAWN_INVINCIBILITY_FRAMES, PLATFORM_PASS_FRAMES,
    SHIELD_MAX_HP, SHIELD_DEPLETE, SHIELD_REGEN, SHIELD_BREAK_STUN,
)
from game.hitbox import Hitbox, Hurtbox


# ── State machine ─────────────────────────────────────────────────────────────

class PlayerState(Enum):
    IDLE       = auto()
    WALKING    = auto()
    RUNNING    = auto()
    AIRBORNE   = auto()
    ATTACKING  = auto()   # grounded attack
    AIR_ATTACK = auto()   # aerial attack
    SHIELDING  = auto()
    HITSTUN    = auto()
    DEAD       = auto()


# ── Attack frame data ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AttackDef:
    name:        str
    startup:     int    # frames before hitbox appears
    active:      int    # frames hitbox is live
    recovery:    int    # frames after hitbox (no action)
    hb_offset_x: int    # hitbox center X relative to owner (×facing)
    hb_offset_y: int    # hitbox center Y relative to owner center
    hb_w:        int
    hb_h:        int
    damage:      float
    base_kb:     float
    kb_angle:    float  # degrees: 0=right, 90=up, 270=down
    reverse_kb:  bool = False   # flip horizontal knockback direction (bair)

    @property
    def total_frames(self) -> int:
        return self.startup + self.active + self.recovery


# 9-move library ───────────────────────────────────────────────────────────────
ATTACK_LIBRARY: dict[str, AttackDef] = {
    # ── Ground ────────────────────────────────────────────────────────────────
    "jab": AttackDef(
        "jab", startup=3, active=5, recovery=8,
        hb_offset_x=44, hb_offset_y=0, hb_w=48, hb_h=36,
        damage=5.0, base_kb=4.0, kb_angle=40,
    ),
    "ftilt": AttackDef(
        "ftilt", startup=7, active=5, recovery=12,
        hb_offset_x=52, hb_offset_y=-5, hb_w=58, hb_h=42,
        damage=9.0, base_kb=7.0, kb_angle=38,
    ),
    "utilt": AttackDef(
        "utilt", startup=5, active=5, recovery=12,
        hb_offset_x=0, hb_offset_y=-52, hb_w=44, hb_h=56,
        damage=10.0, base_kb=10.0, kb_angle=88,
    ),
    "dtilt": AttackDef(
        "dtilt", startup=6, active=7, recovery=14,
        hb_offset_x=36, hb_offset_y=24, hb_w=60, hb_h=34,
        damage=8.0, base_kb=7.0, kb_angle=28,
    ),
    "dash_atk": AttackDef(
        "dash_atk", startup=5, active=8, recovery=16,
        hb_offset_x=50, hb_offset_y=-8, hb_w=58, hb_h=50,
        damage=11.0, base_kb=9.0, kb_angle=35,
    ),
    # ── Aerials ───────────────────────────────────────────────────────────────
    "nair": AttackDef(
        "nair", startup=4, active=10, recovery=8,
        hb_offset_x=0, hb_offset_y=0, hb_w=60, hb_h=64,
        damage=7.0, base_kb=6.0, kb_angle=45,
    ),
    "fair": AttackDef(
        "fair", startup=6, active=6, recovery=14,
        hb_offset_x=50, hb_offset_y=5, hb_w=54, hb_h=44,
        damage=10.0, base_kb=8.0, kb_angle=40,
    ),
    "bair": AttackDef(
        "bair", startup=5, active=7, recovery=12,
        hb_offset_x=-50, hb_offset_y=0, hb_w=52, hb_h=42,
        damage=11.0, base_kb=9.0, kb_angle=42,
        reverse_kb=True,
    ),
    "uair": AttackDef(
        "uair", startup=5, active=6, recovery=16,
        hb_offset_x=0, hb_offset_y=-54, hb_w=46, hb_h=56,
        damage=10.0, base_kb=10.0, kb_angle=88,
    ),
    "dair": AttackDef(
        "dair", startup=12, active=5, recovery=20,
        hb_offset_x=0, hb_offset_y=44, hb_w=44, hb_h=40,
        damage=14.0, base_kb=9.0, kb_angle=270,   # meteor spike
    ),
}


# ── Player ────────────────────────────────────────────────────────────────────

class Player:
    def __init__(
        self,
        x: int, y: int,
        color: tuple,
        controls: dict,
        name: str = "P?",
        weight: float = 1.0,
        respawn_pos: Optional[tuple] = None,
    ):
        self.name        = name
        self.color       = color
        self.weight      = weight
        self.respawn_pos = respawn_pos or (x, y)
        self.controls    = controls

        # Sub-pixel positions (rect derived each frame)
        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(x, y, PLAYER_WIDTH, PLAYER_HEIGHT)

        self.vx: float = 0.0
        self.vy: float = 0.0
        self.facing: int = 1

        self.on_ground       = False
        self.jumps_remaining = 2
        self.just_landed     = False   # True for 1 frame after touching ground

        # Combat
        self.damage_percent   = 0.0
        self.hurtbox          = Hurtbox(self)
        self.active_hitboxes: list[Hitbox] = []

        # Attack
        self._atk_def:   Optional[AttackDef] = None
        self._atk_frame: int = 0

        # Timers
        self._hitstun_frames    = 0
        self._invincible_frames = 0
        self._platform_pass     = 0   # frames to ignore platform tops

        # Shield
        self._shield_hp   = SHIELD_MAX_HP
        self._shield_broken = False

        # Run state
        self._dir_streak = 0    # consecutive frames holding same horizontal direction
        self._prev_h_dir = 0

        # Match integration
        self.pending_death = False

        # State
        self.state = PlayerState.AIRBORNE

        # Previous key states (edge detection)
        self._prev: dict[int, bool] = {}

    # ── Public API ────────────────────────────────────────────────────────────

    def handle_input(self, keys):
        c = self.controls

        def just(key) -> bool:
            return bool(keys[key]) and not self._prev.get(key, False)

        jump_jp   = just(c['jump'])
        attack_jp = just(c['attack'])
        down_jp   = just(c['down'])

        shield_held = bool(keys[c['shield']])

        blocked   = self.state in (PlayerState.HITSTUN, PlayerState.DEAD)
        in_attack = self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK)

        # Update prev keys FIRST so repeated calls in same frame are idempotent
        for k in c.values():
            self._prev[k] = bool(keys[k])

        if blocked:
            return

        # ── Shield (takes priority over movement & attack) ────────────────────
        if shield_held and self.on_ground and not in_attack and not self._shield_broken:
            self.state    = PlayerState.SHIELDING
            self._shield_hp = max(0.0, self._shield_hp - SHIELD_DEPLETE)
            if self._shield_hp <= 0:
                self._trigger_shield_break()
            return   # no other input processed while shielding
        elif self.state == PlayerState.SHIELDING:
            self.state = PlayerState.IDLE

        # ── Horizontal movement ───────────────────────────────────────────────
        if not in_attack:
            h_dir = 0
            if keys[c['left']]:
                h_dir = -1
            elif keys[c['right']]:
                h_dir = 1

            if h_dir == self._prev_h_dir and h_dir != 0:
                self._dir_streak = min(self._dir_streak + 1, WALK_TO_RUN_FRAMES + 1)
            else:
                self._dir_streak = 0
            self._prev_h_dir = h_dir

            is_running = (self._dir_streak >= WALK_TO_RUN_FRAMES and self.on_ground)
            speed = RUN_SPEED if is_running else WALK_SPEED
            accel = RUN_ACCEL if is_running else WALK_ACCEL

            if h_dir == -1:
                if self.vx > -speed:
                    self.vx = max(self.vx - accel, -speed)
                self.facing = -1
            elif h_dir == 1:
                if self.vx < speed:
                    self.vx = min(self.vx + accel, speed)
                self.facing = 1
        else:
            self._dir_streak = 0
            self._prev_h_dir = 0

        # ── Fast fall ─────────────────────────────────────────────────────────
        if down_jp and not self.on_ground and self.vy >= 0:
            self.vy = FAST_FALL_SPEED

        # ── Platform drop ─────────────────────────────────────────────────────
        if down_jp and self.on_ground:
            self._platform_pass = PLATFORM_PASS_FRAMES

        # ── Jump ──────────────────────────────────────────────────────────────
        jumped = False
        if jump_jp and self.jumps_remaining > 0:
            is_double = self.jumps_remaining < 2
            force     = DOUBLE_JUMP_FORCE if is_double else JUMP_FORCE
            self.vy   = force
            self.jumps_remaining -= 1
            self.on_ground = False
            self._platform_pass = 0
            jumped = True
            # sound callback set by Game
            if hasattr(self, '_sfx_jump'):
                self._sfx_jump(is_double)

        # ── Attack ────────────────────────────────────────────────────────────
        if attack_jp and not jumped and not in_attack:
            self._select_attack(keys, c)

    def update(self, platforms):
        prev_ground = self.on_ground
        self._update_physics(platforms)
        self.just_landed = self.on_ground and not prev_ground
        self._update_combat()
        self._update_state()
        self._check_blast_zones()

    def receive_hit(self, hitbox: Hitbox) -> bool:
        """Returns True if the hit connected (not shielded/invincible)."""
        if self._invincible_frames > 0 or self.state == PlayerState.DEAD:
            return False

        # Shield absorbs
        if self.state == PlayerState.SHIELDING:
            self._shield_hp -= hitbox.damage * 2.5
            if self._shield_hp <= 0:
                self._trigger_shield_break()
            if hasattr(self, '_sfx_shield'):
                self._sfx_shield()
            return False

        self.damage_percent += hitbox.damage

        kb        = self._compute_kb(hitbox.damage, hitbox.base_kb)
        angle_rad = math.radians(hitbox.kb_angle)
        h_dir     = -hitbox.owner.facing if hitbox.reverse_kb else hitbox.owner.facing
        self.vx   =  math.cos(angle_rad) * kb * h_dir
        self.vy   = -math.sin(angle_rad) * kb    # negative = upward

        self._hitstun_frames = max(8, int(kb * 0.65))
        self.state     = PlayerState.HITSTUN
        self.on_ground = False
        return True

    def respawn(self):
        rx, ry = self.respawn_pos
        self.x, self.y = float(rx), float(ry)
        self.rect.topleft = (rx, ry)
        self.vx = self.vy = 0.0
        self.damage_percent  = 0.0
        self.on_ground       = False
        self.jumps_remaining = 2
        self._hitstun_frames = 0
        self._platform_pass  = 0
        self._shield_hp      = SHIELD_MAX_HP
        self._shield_broken  = False
        self.active_hitboxes.clear()
        self._atk_def   = None
        self._atk_frame = 0
        self.pending_death = False
        self.state = PlayerState.AIRBORNE
        self._invincible_frames = RESPAWN_INVINCIBILITY_FRAMES
        self._dir_streak = 0
        self._prev_h_dir = 0

    def full_reset(self):
        """Used by Match.reset() — calls respawn then resets damage."""
        self.respawn()

    def draw(self, surface: pygame.Surface, debug: bool = False):
        if self.state == PlayerState.DEAD and not self.pending_death:
            return

        flickering = (self._invincible_frames > 0
                      and (self._invincible_frames // 4) % 2 == 1)
        col = (200, 200, 225) if flickering else self.color

        # Shield bubble (behind character)
        if self.state == PlayerState.SHIELDING:
            self._draw_shield(surface)

        self._draw_body(surface, col)
        self._draw_head(surface, col)

        # Hitstun red tint overlay
        if self.state == PlayerState.HITSTUN:
            ov = pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
            ov.fill((255, 0, 0, 55))
            surface.blit(ov, self.rect.topleft)

        if debug:
            self.hurtbox.draw(surface)
        for hb in self.active_hitboxes:
            hb.draw(surface)

    # ── Private: input ────────────────────────────────────────────────────────

    def _select_attack(self, keys, c):
        up   = keys[c['up']]
        down = keys[c['down']]
        left = keys[c['left']]
        right = keys[c['right']]

        if self.on_ground:
            is_running = (self._dir_streak >= WALK_TO_RUN_FRAMES
                          and self.state == PlayerState.RUNNING)
            if is_running:
                name = "dash_atk"
            elif up:
                name = "utilt"
            elif down:
                name = "dtilt"
            elif right:
                self.facing = 1
                name = "ftilt"
            elif left:
                self.facing = -1
                name = "ftilt"
            else:
                name = "jab"
        else:
            fwd  = (right and self.facing == 1) or (left and self.facing == -1)
            back = (right and self.facing == -1) or (left and self.facing == 1)
            if up:
                name = "uair"
            elif down:
                name = "dair"
            elif back:
                name = "bair"
            elif fwd:
                name = "fair"
            else:
                name = "nair"

        self._start_attack(name)

    def _start_attack(self, name: str):
        atk = ATTACK_LIBRARY.get(name)
        if atk is None:
            return
        self._atk_def   = atk
        self._atk_frame = 0
        self.state = PlayerState.ATTACKING if self.on_ground else PlayerState.AIR_ATTACK

    # ── Private: combat ───────────────────────────────────────────────────────

    def _compute_kb(self, damage: float, base_kb: float) -> float:
        """BrawlSmash knockback: KB = B + ((D × P × W) / 10)"""
        return min(base_kb + (damage * self.damage_percent * self.weight) / 10.0, 55.0)

    def _trigger_shield_break(self):
        self._shield_hp    = 0.0
        self._shield_broken = True
        self.vy            = -18.0
        self.vx            = 0.0
        self._hitstun_frames = SHIELD_BREAK_STUN
        self.state         = PlayerState.HITSTUN
        self.on_ground     = False
        if hasattr(self, '_sfx_shield_break'):
            self._sfx_shield_break()

    def _tick_attack(self):
        if self._atk_def is None:
            return
        atk = self._atk_def
        self._atk_frame += 1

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
                reverse_kb=atk.reverse_kb,
            ))

        if self._atk_frame >= atk.total_frames:
            self._atk_def   = None
            self._atk_frame = 0

    # ── Private: physics ──────────────────────────────────────────────────────

    def _update_physics(self, platforms):
        if not self.on_ground:
            self.vy = min(self.vy + GRAVITY, MAX_FALL_SPEED)

        if self.state == PlayerState.HITSTUN:
            self.vx *= HITSTUN_FRICTION
        elif self.state == PlayerState.SHIELDING:
            self.vx *= 0.60   # near-stop while shielding
        elif self.on_ground:
            self.vx *= GROUND_FRICTION
        else:
            self.vx *= AIR_FRICTION

        # X movement
        self.x += self.vx
        self.rect.x = int(self.x)

        # Y movement + collision
        old_bottom     = self.rect.bottom
        self.y        += self.vy
        self.rect.y    = int(self.y)
        self.on_ground = False

        if self._platform_pass > 0:
            self._platform_pass -= 1
        else:
            self._resolve_platforms(platforms, old_bottom)

        # Restore subpixel y if snapped
        if self.on_ground:
            self.y = float(self.rect.y)

    def _resolve_platforms(self, platforms, old_bottom: int):
        for plat in platforms:
            if not (
                self.vy >= 0
                and old_bottom <= plat.rect.top + 2
                and self.rect.bottom > plat.rect.top
                and self.rect.right  > plat.rect.left
                and self.rect.left   < plat.rect.right
            ):
                continue
            self.rect.bottom = plat.rect.top
            self.y           = float(self.rect.y)
            self.vy          = 0.0
            self.on_ground   = True
            self.jumps_remaining = 2
            self._shield_broken  = False   # reset on landing

    # ── Private: update passes ────────────────────────────────────────────────

    def _update_combat(self):
        self.active_hitboxes = [hb for hb in self.active_hitboxes if hb.active]
        for hb in self.active_hitboxes:
            hb.update()

        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            self._tick_attack()

        if self.state == PlayerState.HITSTUN:
            self._hitstun_frames -= 1
            self._hitstun_frames = max(0, self._hitstun_frames)

        if self._invincible_frames > 0:
            self._invincible_frames -= 1

        # Shield regeneration when not shielding
        if self.state != PlayerState.SHIELDING and not self._shield_broken:
            self._shield_hp = min(SHIELD_MAX_HP, self._shield_hp + SHIELD_REGEN)

    def _update_state(self):
        if self.state == PlayerState.DEAD:
            return

        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            if self._atk_def is not None:
                return   # still animating

        if self.state == PlayerState.HITSTUN:
            if self._hitstun_frames > 0:
                return

        if self.state == PlayerState.SHIELDING:
            return   # released shield → IDLE set by handle_input

        if self.on_ground:
            running = (self._dir_streak >= WALK_TO_RUN_FRAMES and abs(self.vx) > 0.3)
            if running:
                self.state = PlayerState.RUNNING
            elif abs(self.vx) > 0.3:
                self.state = PlayerState.WALKING
            else:
                self.state = PlayerState.IDLE
        else:
            self.state = PlayerState.AIRBORNE

    def _check_blast_zones(self):
        if (
            self.rect.x      < BLAST_LEFT   or
            self.rect.right  > BLAST_RIGHT  or
            self.rect.y      < BLAST_TOP    or
            self.rect.bottom > BLAST_BOTTOM
        ):
            self.state         = PlayerState.DEAD
            self.pending_death = True
            self.active_hitboxes.clear()

    # ── Private: draw helpers ─────────────────────────────────────────────────

    def _draw_body(self, surface: pygame.Surface, color: tuple):
        body = pygame.Rect(self.rect.x + 7, self.rect.y + 26,
                           self.rect.width - 14, self.rect.height - 26)
        pygame.draw.rect(surface, color, body, border_radius=6)
        dark = tuple(max(0, c - 45) for c in color)
        pygame.draw.rect(surface, dark, body, 2, border_radius=6)

        # Legs
        leg_y = self.rect.bottom - 8
        leg_w = 10
        for off in (-9, 9):
            leg = pygame.Rect(self.rect.centerx + off - leg_w // 2, leg_y, leg_w, 8)
            pygame.draw.rect(surface, dark, leg, border_radius=4)

    def _draw_head(self, surface: pygame.Surface, color: tuple):
        cx   = self.rect.centerx
        cy   = self.rect.y + 14
        dark = tuple(max(0, c - 45) for c in color)
        pygame.draw.circle(surface, color, (cx, cy), 15)
        pygame.draw.circle(surface, dark,  (cx, cy), 15, 2)

        # Eye
        ex = cx + 8 * self.facing
        ey = cy - 2
        pygame.draw.circle(surface, (255, 255, 255), (ex, ey), 5)
        pygame.draw.circle(surface, (20, 20, 20), (ex + 2 * self.facing, ey), 3)

    def _draw_shield(self, surface: pygame.Surface):
        ratio  = max(0.1, self._shield_hp / SHIELD_MAX_HP)
        radius = int(36 * ratio + 6)
        cx, cy = self.rect.center
        ov = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
        alpha  = int(180 * ratio)
        pygame.draw.circle(ov, (100, 180, 255, alpha),
                           (radius + 2, radius + 2), radius)
        pygame.draw.circle(ov, (180, 220, 255, min(255, alpha + 60)),
                           (radius + 2, radius + 2), radius, 3)
        surface.blit(ov, (cx - radius - 2, cy - radius - 2))
