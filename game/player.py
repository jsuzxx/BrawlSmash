import math
import pygame
from dataclasses import dataclass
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
    ATTACKING  = auto()
    AIR_ATTACK = auto()
    SHIELDING  = auto()
    HITSTUN    = auto()
    DEAD       = auto()


# ── Attack frame data ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AttackDef:
    """Frame data for one attack. All timings in frames (1/60 s)."""
    name:         str
    startup:      int     # frames before hitbox appears
    active:       int     # frames hitbox is live
    recovery:     int     # frames after hitbox (no action allowed)
    hb_offset_x:  int     # hitbox center X relative to owner (×facing)
    hb_offset_y:  int     # hitbox center Y relative to owner center
    hb_w:         int
    hb_h:         int
    damage:       float
    base_kb:      float   # B in KB = B + (D×P×W/10)
    kb_angle:     float   # degrees: 0=right, 90=up, 270=down
    reverse_kb:   bool  = False   # invert horizontal KB direction (bair)
    combo_follow: str   = ""      # name of attack that combos from this one
    combo_window: int   = 0       # recovery frames where combo input is valid

    @property
    def total_frames(self) -> int:
        return self.startup + self.active + self.recovery


# ── Attack library ────────────────────────────────────────────────────────────
#
# LIGHT attacks  (key: 'light')  — fast, combo-able, low KB
# HEAVY attacks  (key: 'heavy')  — slow, standalone, kills stocks
#
ATTACK_LIBRARY: dict[str, AttackDef] = {

    # ── Ground lights ─────────────────────────────────────────────────────────
    # Jab 3-hit combo: jab1 → jab2 → jab3
    "jab1": AttackDef(
        "jab1", startup=3, active=4, recovery=8,
        hb_offset_x=42, hb_offset_y=0, hb_w=46, hb_h=34,
        damage=4.0, base_kb=3.0, kb_angle=38,
        combo_follow="jab2", combo_window=14,
    ),
    "jab2": AttackDef(
        "jab2", startup=3, active=4, recovery=10,
        hb_offset_x=44, hb_offset_y=-5, hb_w=44, hb_h=32,
        damage=3.5, base_kb=2.5, kb_angle=40,
        combo_follow="jab3", combo_window=14,
    ),
    "jab3": AttackDef(
        "jab3", startup=4, active=5, recovery=14,
        hb_offset_x=46, hb_offset_y=0, hb_w=50, hb_h=38,
        damage=7.0, base_kb=7.0, kb_angle=38,
    ),

    # Forward tilt (hold → + light, ground) — chains into up-tilt
    "ftilt": AttackDef(
        "ftilt", startup=7, active=5, recovery=12,
        hb_offset_x=52, hb_offset_y=-4, hb_w=56, hb_h=40,
        damage=8.0, base_kb=6.5, kb_angle=36,
        combo_follow="utilt", combo_window=10,
    ),

    # Up tilt (hold ↑ + light, ground)
    "utilt": AttackDef(
        "utilt", startup=5, active=5, recovery=12,
        hb_offset_x=0, hb_offset_y=-52, hb_w=44, hb_h=56,
        damage=9.0, base_kb=9.5, kb_angle=88,
    ),

    # Down tilt (hold ↓ + light, ground)
    "dtilt": AttackDef(
        "dtilt", startup=5, active=7, recovery=13,
        hb_offset_x=34, hb_offset_y=24, hb_w=58, hb_h=34,
        damage=7.0, base_kb=6.0, kb_angle=28,
    ),

    # Dash light (light while running, ground)
    "dash_l": AttackDef(
        "dash_l", startup=4, active=8, recovery=14,
        hb_offset_x=50, hb_offset_y=-6, hb_w=58, hb_h=48,
        damage=9.0, base_kb=8.0, kb_angle=33,
        combo_follow="uair", combo_window=8,
    ),

    # ── Aerial lights ─────────────────────────────────────────────────────────
    # Neutral air (no direction, air)  — wide hitbox around body
    "nair": AttackDef(
        "nair", startup=4, active=10, recovery=7,
        hb_offset_x=0, hb_offset_y=0, hb_w=62, hb_h=66,
        damage=6.0, base_kb=5.5, kb_angle=45,
        combo_follow="fair", combo_window=12,
    ),

    # Forward air (hold → + light, air)
    "fair": AttackDef(
        "fair", startup=6, active=6, recovery=13,
        hb_offset_x=50, hb_offset_y=5, hb_w=54, hb_h=44,
        damage=9.0, base_kb=7.5, kb_angle=38,
    ),

    # Back air (hold ← (opposite facing) + light, air)  — reverse KB
    "bair": AttackDef(
        "bair", startup=5, active=7, recovery=11,
        hb_offset_x=-50, hb_offset_y=0, hb_w=52, hb_h=42,
        damage=10.0, base_kb=8.5, kb_angle=42,
        reverse_kb=True,
    ),

    # Up air (hold ↑ + light, air)
    "uair": AttackDef(
        "uair", startup=5, active=6, recovery=14,
        hb_offset_x=0, hb_offset_y=-54, hb_w=46, hb_h=56,
        damage=9.0, base_kb=9.5, kb_angle=88,
    ),

    # Down air light (hold ↓ + light, air)  — weak downward
    "dair_l": AttackDef(
        "dair_l", startup=8, active=6, recovery=14,
        hb_offset_x=0, hb_offset_y=44, hb_w=44, hb_h=36,
        damage=8.0, base_kb=6.0, kb_angle=280,
    ),

    # ── Ground heavies ────────────────────────────────────────────────────────
    # Neutral heavy (no direction + heavy, ground)
    "heavy_n": AttackDef(
        "heavy_n", startup=16, active=5, recovery=20,
        hb_offset_x=48, hb_offset_y=-2, hb_w=60, hb_h=52,
        damage=18.0, base_kb=14.0, kb_angle=40,
    ),

    # Forward heavy (hold → + heavy, ground)
    "heavy_f": AttackDef(
        "heavy_f", startup=18, active=4, recovery=24,
        hb_offset_x=56, hb_offset_y=-4, hb_w=66, hb_h=50,
        damage=22.0, base_kb=17.0, kb_angle=36,
    ),

    # Up heavy (hold ↑ + heavy, ground) — vertical launcher
    "heavy_u": AttackDef(
        "heavy_u", startup=14, active=5, recovery=22,
        hb_offset_x=0, hb_offset_y=-56, hb_w=48, hb_h=60,
        damage=16.0, base_kb=15.0, kb_angle=90,
    ),

    # Down heavy (hold ↓ + heavy, ground) — low spike
    "heavy_d": AttackDef(
        "heavy_d", startup=12, active=6, recovery=20,
        hb_offset_x=36, hb_offset_y=26, hb_w=64, hb_h=38,
        damage=15.0, base_kb=11.0, kb_angle=25,
    ),

    # Dash heavy (heavy while running, ground)
    "dash_h": AttackDef(
        "dash_h", startup=8, active=6, recovery=22,
        hb_offset_x=52, hb_offset_y=-8, hb_w=62, hb_h=54,
        damage=14.0, base_kb=12.0, kb_angle=34,
    ),

    # ── Aerial heavies ────────────────────────────────────────────────────────
    # Down air heavy — meteor spike
    "dair_h": AttackDef(
        "dair_h", startup=14, active=4, recovery=22,
        hb_offset_x=0, hb_offset_y=46, hb_w=46, hb_h=42,
        damage=20.0, base_kb=13.0, kb_angle=270,
    ),

    # Forward air heavy — powerful forward
    "fair_h": AttackDef(
        "fair_h", startup=14, active=5, recovery=20,
        hb_offset_x=52, hb_offset_y=4, hb_w=60, hb_h=50,
        damage=18.0, base_kb=14.0, kb_angle=36,
    ),

    # Up air heavy — powerful vertical
    "uair_h": AttackDef(
        "uair_h", startup=12, active=5, recovery=22,
        hb_offset_x=0, hb_offset_y=-56, hb_w=50, hb_h=60,
        damage=16.0, base_kb=15.0, kb_angle=90,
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
        self.controls    = controls   # must have: left,right,up,down,jump,light,heavy,shield

        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(x, y, PLAYER_WIDTH, PLAYER_HEIGHT)

        self.vx: float = 0.0
        self.vy: float = 0.0
        self.facing: int = 1

        self.on_ground       = False
        self.jumps_remaining = 2
        self.just_landed     = False   # True for exactly 1 frame after landing

        self.damage_percent   = 0.0
        self.hurtbox          = Hurtbox(self)
        self.active_hitboxes: list[Hitbox] = []

        # Attack
        self._atk_def:   Optional[AttackDef] = None
        self._atk_frame: int = 0

        # Combo system
        self._combo_next:      str = ""   # attack that can follow current one
        self._combo_remaining: int = 0    # frames left to input combo follow-up

        # Timers
        self._hitstun_frames    = 0
        self._invincible_frames = 0
        self._platform_pass     = 0

        # Shield
        self._shield_hp     = SHIELD_MAX_HP
        self._shield_broken = False

        # Run streak
        self._dir_streak = 0
        self._prev_h_dir = 0

        # Match hook
        self.pending_death = False

        self.state = PlayerState.AIRBORNE

        # Previous key edge-detection
        self._prev: dict[int, bool] = {}

    # ── Public API ────────────────────────────────────────────────────────────

    def handle_input(self, keys):
        c = self.controls

        def just(key) -> bool:
            return bool(keys[key]) and not self._prev.get(key, False)

        jump_jp   = just(c['jump'])
        light_jp  = just(c['light'])
        heavy_jp  = just(c['heavy'])
        down_jp   = just(c['down'])
        shield_held = bool(keys[c['shield']])

        for k in c.values():
            self._prev[k] = bool(keys[k])

        blocked   = self.state in (PlayerState.HITSTUN, PlayerState.DEAD)
        in_attack = self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK)

        if blocked:
            return

        # ── Shield ───────────────────────────────────────────────────────────
        if shield_held and self.on_ground and not in_attack and not self._shield_broken:
            self.state    = PlayerState.SHIELDING
            self._shield_hp = max(0.0, self._shield_hp - SHIELD_DEPLETE)
            if self._shield_hp <= 0:
                self._trigger_shield_break()
            return
        elif self.state == PlayerState.SHIELDING:
            self.state = PlayerState.IDLE

        # ── Horizontal movement ───────────────────────────────────────────────
        if not in_attack:
            h_dir = (-1 if keys[c['left']] else (1 if keys[c['right']] else 0))
            self._dir_streak = (
                min(self._dir_streak + 1, WALK_TO_RUN_FRAMES + 1)
                if h_dir == self._prev_h_dir and h_dir != 0
                else 0
            )
            self._prev_h_dir = h_dir

            is_running = self._dir_streak >= WALK_TO_RUN_FRAMES and self.on_ground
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

        # ── Fast fall / Platform drop ─────────────────────────────────────────
        if down_jp:
            if not self.on_ground and self.vy >= 0:
                self.vy = FAST_FALL_SPEED
            elif self.on_ground:
                self._platform_pass = PLATFORM_PASS_FRAMES

        # ── Jump ──────────────────────────────────────────────────────────────
        jumped = False
        if jump_jp and self.jumps_remaining > 0:
            is_dbl    = self.jumps_remaining < 2
            self.vy   = DOUBLE_JUMP_FORCE if is_dbl else JUMP_FORCE
            self.jumps_remaining -= 1
            self.on_ground = False
            self._platform_pass = 0
            jumped = True
            if hasattr(self, '_sfx_jump'):
                self._sfx_jump(is_dbl)

        # ── Combo cancel window ───────────────────────────────────────────────
        in_recovery = (
            in_attack
            and self._atk_def is not None
            and self._atk_frame > self._atk_def.startup + self._atk_def.active
        )
        can_combo = bool(self._combo_next) and self._combo_remaining > 0 and in_recovery

        # ── Light attack ──────────────────────────────────────────────────────
        if light_jp and not jumped:
            if can_combo:
                self._start_attack(self._combo_next)
                self._combo_next      = ""
                self._combo_remaining = 0
            elif not in_attack:
                self._select_attack(keys, c, heavy=False)

        # ── Heavy attack ──────────────────────────────────────────────────────
        if heavy_jp and not jumped and not in_attack:
            self._select_attack(keys, c, heavy=True)

    def update(self, platforms):
        prev_ground = self.on_ground
        self._update_physics(platforms)
        self.just_landed = self.on_ground and not prev_ground
        self._update_combat()
        self._update_state()
        self._check_blast_zones()

    def receive_hit(self, hitbox: Hitbox) -> bool:
        """Returns True if hit connected (not shielded / invincible)."""
        if self._invincible_frames > 0 or self.state == PlayerState.DEAD:
            return False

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
        self.vy   = -math.sin(angle_rad) * kb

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
        self._combo_next      = ""
        self._combo_remaining = 0
        self.pending_death = False
        self.state = PlayerState.AIRBORNE
        self._invincible_frames = RESPAWN_INVINCIBILITY_FRAMES
        self._dir_streak = 0
        self._prev_h_dir = 0

    def full_reset(self):
        self.respawn()

    def draw(self, surface: pygame.Surface, debug: bool = False):
        if self.state == PlayerState.DEAD and not self.pending_death:
            return

        flickering = (self._invincible_frames > 0
                      and (self._invincible_frames // 4) % 2 == 1)
        col = (200, 200, 225) if flickering else self.color

        if self.state == PlayerState.SHIELDING:
            self._draw_shield(surface)

        self._draw_body(surface, col)
        self._draw_head(surface, col)

        if self.state == PlayerState.HITSTUN:
            ov = pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
            ov.fill((255, 0, 0, 55))
            surface.blit(ov, self.rect.topleft)

        if debug:
            self.hurtbox.draw(surface)
        for hb in self.active_hitboxes:
            hb.draw(surface)

    # ── Private: input ────────────────────────────────────────────────────────

    def _select_attack(self, keys, c, heavy: bool):
        up    = keys[c['up']]
        down  = keys[c['down']]
        left  = keys[c['left']]
        right = keys[c['right']]

        if self.on_ground:
            is_running = (self._dir_streak >= WALK_TO_RUN_FRAMES
                          and self.state == PlayerState.RUNNING)
            if heavy:
                if is_running:
                    name = "dash_h"
                elif up:
                    name = "heavy_u"
                elif down:
                    name = "heavy_d"
                elif left or right:
                    if right:
                        self.facing = 1
                    else:
                        self.facing = -1
                    name = "heavy_f"
                else:
                    name = "heavy_n"
            else:
                if is_running:
                    name = "dash_l"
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
                    name = "jab1"
        else:
            fwd  = (right and self.facing == 1) or (left and self.facing == -1)
            back = (right and self.facing == -1) or (left and self.facing == 1)
            if heavy:
                if up:
                    name = "uair_h"
                elif down:
                    name = "dair_h"
                else:
                    name = "fair_h"
            else:
                if up:
                    name = "uair"
                elif down:
                    name = "dair_l"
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
        """KB = B + ((D × P × W) / 10), hard ceiling at 55."""
        return min(base_kb + (damage * self.damage_percent * self.weight) / 10.0, 55.0)

    def _trigger_shield_break(self):
        self._shield_hp     = 0.0
        self._shield_broken = True
        self.vy             = -18.0
        self.vx             = 0.0
        self._hitstun_frames = SHIELD_BREAK_STUN
        self.state          = PlayerState.HITSTUN
        self.on_ground      = False
        if hasattr(self, '_sfx_shield_break'):
            self._sfx_shield_break()

    def _tick_attack(self):
        if self._atk_def is None:
            return
        atk = self._atk_def
        self._atk_frame += 1

        # Spawn hitbox on first active frame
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

        # Open combo window at start of recovery phase
        if (self._atk_frame == atk.startup + atk.active + 1
                and atk.combo_follow and atk.combo_window > 0):
            self._combo_next      = atk.combo_follow
            self._combo_remaining = min(atk.combo_window, atk.recovery)

        # End attack
        if self._atk_frame >= atk.total_frames:
            self._atk_def   = None
            self._atk_frame = 0

    # ── Private: physics ──────────────────────────────────────────────────────

    def _update_physics(self, platforms):
        # Gravity only when not grounded (uses on_ground from PREVIOUS frame)
        if not self.on_ground:
            self.vy = min(self.vy + GRAVITY, MAX_FALL_SPEED)

        if self.state == PlayerState.HITSTUN:
            self.vx *= HITSTUN_FRICTION
        elif self.state == PlayerState.SHIELDING:
            self.vx *= 0.60
        elif self.on_ground:
            self.vx *= GROUND_FRICTION
        else:
            self.vx *= AIR_FRICTION

        # X
        self.x += self.vx
        self.rect.x = int(self.x)

        # Y — capture old_bottom BEFORE moving, then move, then resolve
        old_bottom     = self.rect.bottom
        self.y        += self.vy
        self.rect.y    = int(self.y)
        self.on_ground = False

        if self._platform_pass > 0:
            self._platform_pass -= 1
        else:
            self._resolve_platforms(platforms, old_bottom)

        if self.on_ground:
            self.y = float(self.rect.y)

    def _resolve_platforms(self, platforms, old_bottom: int):
        for plat in platforms:
            if not (
                self.vy >= 0
                and old_bottom <= plat.rect.top + 2
                # BUG FIX: use >= instead of > so the player doesn't oscillate
                # when already sitting on the platform (rect.bottom == plat.top).
                and self.rect.bottom >= plat.rect.top
                and self.rect.right  > plat.rect.left
                and self.rect.left   < plat.rect.right
            ):
                continue
            self.rect.bottom = plat.rect.top
            self.y           = float(self.rect.y)
            self.vy          = 0.0
            self.on_ground   = True
            self.jumps_remaining = 2
            self._shield_broken  = False

    # ── Private: update passes ────────────────────────────────────────────────

    def _update_combat(self):
        self.active_hitboxes = [hb for hb in self.active_hitboxes if hb.active]
        for hb in self.active_hitboxes:
            hb.update()

        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            self._tick_attack()

        # Combo window countdown
        if self._combo_remaining > 0:
            self._combo_remaining -= 1
            if self._combo_remaining == 0:
                self._combo_next = ""

        if self.state == PlayerState.HITSTUN:
            self._hitstun_frames = max(0, self._hitstun_frames - 1)

        if self._invincible_frames > 0:
            self._invincible_frames -= 1

        if self.state != PlayerState.SHIELDING and not self._shield_broken:
            self._shield_hp = min(SHIELD_MAX_HP, self._shield_hp + SHIELD_REGEN)

    def _update_state(self):
        if self.state == PlayerState.DEAD:
            return
        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            if self._atk_def is not None:
                return
        if self.state == PlayerState.HITSTUN:
            if self._hitstun_frames > 0:
                return
        if self.state == PlayerState.SHIELDING:
            return

        if self.on_ground:
            running = self._dir_streak >= WALK_TO_RUN_FRAMES and abs(self.vx) > 0.3
            if running:
                self.state = PlayerState.RUNNING
            elif abs(self.vx) > 0.3:
                self.state = PlayerState.WALKING
            else:
                self.state = PlayerState.IDLE
        else:
            self.state = PlayerState.AIRBORNE

    def _check_blast_zones(self):
        if (self.rect.x      < BLAST_LEFT   or
            self.rect.right  > BLAST_RIGHT  or
            self.rect.y      < BLAST_TOP    or
            self.rect.bottom > BLAST_BOTTOM):
            self.state         = PlayerState.DEAD
            self.pending_death = True
            self.active_hitboxes.clear()

    # ── Private: draw helpers ─────────────────────────────────────────────────

    def _draw_body(self, surface: pygame.Surface, color: tuple):
        body = pygame.Rect(self.rect.x + 7, self.rect.y + 26,
                           self.rect.width - 14, self.rect.height - 26)
        dark = tuple(max(0, c - 45) for c in color)
        pygame.draw.rect(surface, color, body, border_radius=6)
        pygame.draw.rect(surface, dark,  body, 2, border_radius=6)
        for off in (-9, 9):
            leg = pygame.Rect(self.rect.centerx + off - 5,
                              self.rect.bottom - 8, 10, 8)
            pygame.draw.rect(surface, dark, leg, border_radius=4)

    def _draw_head(self, surface: pygame.Surface, color: tuple):
        cx   = self.rect.centerx
        cy   = self.rect.y + 14
        dark = tuple(max(0, c - 45) for c in color)
        pygame.draw.circle(surface, color, (cx, cy), 15)
        pygame.draw.circle(surface, dark,  (cx, cy), 15, 2)
        ex = cx + 8 * self.facing
        ey = cy - 2
        pygame.draw.circle(surface, (255, 255, 255), (ex, ey), 5)
        pygame.draw.circle(surface, (20, 20, 20), (ex + 2 * self.facing, ey), 3)

    def _draw_shield(self, surface: pygame.Surface):
        ratio  = max(0.1, self._shield_hp / SHIELD_MAX_HP)
        radius = int(36 * ratio + 6)
        cx, cy = self.rect.center
        ov = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
        alpha = int(180 * ratio)
        pygame.draw.circle(ov, (100, 180, 255, alpha),
                           (radius + 2, radius + 2), radius)
        pygame.draw.circle(ov, (180, 220, 255, min(255, alpha + 60)),
                           (radius + 2, radius + 2), radius, 3)
        surface.blit(ov, (cx - radius - 2, cy - radius - 2))
