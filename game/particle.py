"""
Particle system: hit sparks, landing dust, respawn aura, shockwave rings,
floating damage numbers, and shield-break burst.
"""
import math
import random
import pygame


# ── Base particle ─────────────────────────────────────────────────────────────

class Particle:
    __slots__ = ('x', 'y', 'vx', 'vy', 'color', 'size',
                 'lifetime', 'max_life', 'gravity', 'alive')

    def __init__(self, x, y, vx, vy, color, size, lifetime, gravity=False):
        self.x = float(x); self.y = float(y)
        self.vx = vx;      self.vy = vy
        self.color = color; self.size = size
        self.lifetime = lifetime; self.max_life = lifetime
        self.gravity = gravity; self.alive = True

    def update(self):
        self.x += self.vx; self.y += self.vy
        self.vx *= 0.91
        if self.gravity: self.vy += 0.25
        self.lifetime -= 1
        if self.lifetime <= 0: self.alive = False

    def draw(self, surface: pygame.Surface, offset=(0, 0)):
        if not self.alive: return
        r = self.lifetime / self.max_life
        sz  = max(1, int(self.size * r))
        col = tuple(max(0, int(c * r)) for c in self.color)
        pygame.draw.circle(surface, col,
                           (int(self.x) + offset[0], int(self.y) + offset[1]), sz)


# ── Shockwave ring ────────────────────────────────────────────────────────────

class _Shockwave:
    """Expanding translucent ring on impact."""
    __slots__ = ('x', 'y', 'color', 'radius', 'max_r', 'lifetime', 'max_life', 'alive')

    def __init__(self, x, y, color, max_radius=55, lifetime=18):
        self.x = x; self.y = y; self.color = color
        self.radius = 4; self.max_r = max_radius
        self.lifetime = lifetime; self.max_life = lifetime; self.alive = True

    def update(self):
        t = 1 - self.lifetime / self.max_life
        self.radius = int(4 + (self.max_r - 4) * t)
        self.lifetime -= 1
        if self.lifetime <= 0: self.alive = False

    def draw(self, surface: pygame.Surface, offset=(0, 0)):
        if not self.alive: return
        alpha = int(220 * (self.lifetime / self.max_life))
        cx = int(self.x) + offset[0]
        cy = int(self.y) + offset[1]
        # Draw with SRCALPHA on a temp surface
        diam = self.radius * 2 + 6
        ov = pygame.Surface((diam, diam), pygame.SRCALPHA)
        pygame.draw.circle(ov, (*self.color, alpha),
                           (diam // 2, diam // 2), self.radius, 3)
        surface.blit(ov, (cx - diam // 2, cy - diam // 2))


# ── Floating text (damage numbers) ───────────────────────────────────────────

class _FloatingText:
    """Damage percentage number that floats up and fades."""
    _fonts: dict[int, pygame.font.Font] = {}

    def __init__(self, x, y, text, color, size=26, lifetime=65):
        self.x = float(x); self.y = float(y)
        self.text = text; self.color = color
        self.lifetime = lifetime; self.max_life = lifetime
        self.vy = -1.8; self.alive = True
        if size not in _FloatingText._fonts:
            _FloatingText._fonts[size] = pygame.font.SysFont("arial", size, bold=True)
        self._font = _FloatingText._fonts[size]

    def update(self):
        self.y  += self.vy
        self.vy *= 0.94
        self.lifetime -= 1
        if self.lifetime <= 0: self.alive = False

    def draw(self, surface: pygame.Surface, offset=(0, 0)):
        if not self.alive: return
        alpha = int(255 * (self.lifetime / self.max_life))
        surf  = self._font.render(self.text, True, self.color)
        surf.set_alpha(alpha)
        x = int(self.x) + offset[0] - surf.get_width()  // 2
        y = int(self.y) + offset[1] - surf.get_height() // 2
        # Shadow
        sh = self._font.render(self.text, True, (0, 0, 0))
        sh.set_alpha(alpha // 2)
        surface.blit(sh, (x + 2, y + 2))
        surface.blit(surf, (x, y))


# ── System ────────────────────────────────────────────────────────────────────

class ParticleSystem:
    def __init__(self):
        self._particles:  list[Particle]      = []
        self._shockwaves: list[_Shockwave]    = []
        self._texts:      list[_FloatingText] = []

    # ── Emitters ──────────────────────────────────────────────────────────────

    def emit_hit_sparks(self, x: int, y: int, facing: int, damage: float):
        count = 8 if damage >= 10 else 6
        base  = (255, 80, 0) if damage < 10 else (255, 200, 0)
        for _ in range(count):
            angle = random.uniform(-math.pi, math.pi)
            speed = random.uniform(3.0, 7.0 + damage * 0.15)
            self._particles.append(Particle(
                x, y, math.cos(angle) * speed, math.sin(angle) * speed,
                base, random.randint(3, 6), random.randint(12, 22)))
        # White core sparks
        for _ in range(3):
            angle = random.uniform(-0.6, 0.6) - math.pi * 0.5 * (1 - facing * 0.5)
            speed = random.uniform(5.0, 10.0)
            self._particles.append(Particle(
                x, y, math.cos(angle) * speed, math.sin(angle) * speed,
                (255, 255, 220), random.randint(2, 4), random.randint(8, 14)))

    def emit_shockwave(self, x: int, y: int, color: tuple, damage: float):
        max_r = int(30 + damage * 1.5)
        self._shockwaves.append(_Shockwave(x, y, color, max_r, 20))

    def emit_landing_dust(self, x: int, y: int):
        for _ in range(6):
            vx   = random.uniform(-2.5, 2.5)
            vy   = random.uniform(-1.5, -0.2)
            gray = random.randint(140, 190)
            self._particles.append(Particle(
                x + random.randint(-14, 14), y, vx, vy,
                (gray, gray, gray), random.randint(3, 6),
                random.randint(10, 18), gravity=True))

    def emit_run_dust(self, x: int, y: int, facing: int):
        """Small puff kicked up while running."""
        for _ in range(2):
            vx   = -facing * random.uniform(0.5, 1.8)
            vy   = random.uniform(-0.8, 0.1)
            gray = random.randint(120, 160)
            self._particles.append(Particle(
                x + random.randint(-6, 6), y, vx, vy,
                (gray, gray, gray), random.randint(2, 4),
                random.randint(6, 12), gravity=False))

    def emit_respawn_aura(self, x: int, y: int, color: tuple):
        for i in range(12):
            angle = (2 * math.pi / 12) * i
            speed = random.uniform(2.5, 5.0)
            self._particles.append(Particle(
                x, y, math.cos(angle) * speed, math.sin(angle) * speed,
                color, random.randint(4, 7), random.randint(20, 35)))

    def emit_shield_break(self, x: int, y: int, color: tuple):
        for _ in range(20):
            angle = random.uniform(-math.pi, math.pi)
            speed = random.uniform(4.0, 13.0)
            self._particles.append(Particle(
                x, y, math.cos(angle) * speed, math.sin(angle) * speed - 3,
                color, random.randint(4, 8), random.randint(25, 45)))

    def emit_damage_number(self, x: int, y: int, damage: float, color: tuple):
        """Floating '+X%' above the defender when hit."""
        text = f"+{int(damage)}%"
        self._texts.append(_FloatingText(x, y - 20, text, color, size=28, lifetime=70))

    # ── Update / Draw ─────────────────────────────────────────────────────────

    def clear(self):
        """Remove every live effect (used when starting a rematch)."""
        self._particles.clear()
        self._shockwaves.clear()
        self._texts.clear()

    def update(self):
        for p in self._particles:   p.update()
        for s in self._shockwaves:  s.update()
        for t in self._texts:       t.update()
        self._particles  = [p for p in self._particles  if p.alive]
        self._shockwaves = [s for s in self._shockwaves if s.alive]
        self._texts      = [t for t in self._texts      if t.alive]

    def draw(self, surface: pygame.Surface, offset=(0, 0)):
        for p in self._particles:  p.draw(surface, offset)
        for s in self._shockwaves: s.draw(surface, offset)
        for t in self._texts:      t.draw(surface, offset)
