import math
import random
import pygame


class Particle:
    __slots__ = ('x', 'y', 'vx', 'vy', 'color', 'size',
                 'lifetime', 'max_life', 'gravity', 'alive')

    def __init__(self, x, y, vx, vy, color, size, lifetime, gravity=False):
        self.x        = float(x)
        self.y        = float(y)
        self.vx       = vx
        self.vy       = vy
        self.color    = color
        self.size     = size
        self.lifetime = lifetime
        self.max_life = lifetime
        self.gravity  = gravity
        self.alive    = True

    def update(self):
        self.x  += self.vx
        self.y  += self.vy
        self.vx *= 0.91
        if self.gravity:
            self.vy += 0.25
        self.lifetime -= 1
        if self.lifetime <= 0:
            self.alive = False

    def draw(self, surface: pygame.Surface, offset=(0, 0)):
        if not self.alive:
            return
        ratio = self.lifetime / self.max_life
        size  = max(1, int(self.size * ratio))
        color = tuple(max(0, int(c * ratio)) for c in self.color)
        x     = int(self.x) + offset[0]
        y     = int(self.y) + offset[1]
        pygame.draw.circle(surface, color, (x, y), size)


class ParticleSystem:
    def __init__(self):
        self._particles: list[Particle] = []

    # ── Emitters ──────────────────────────────────────────────────────────────

    def emit_hit_sparks(self, x: int, y: int, facing: int, damage: float):
        count = 8 if damage >= 10 else 6
        base_color = (255, 80, 0) if damage < 10 else (255, 200, 0)
        for _ in range(count):
            angle = random.uniform(-math.pi, math.pi)
            speed = random.uniform(3.0, 7.0 + damage * 0.15)
            vx    = math.cos(angle) * speed
            vy    = math.sin(angle) * speed
            size  = random.randint(3, 6)
            life  = random.randint(12, 22)
            self._particles.append(Particle(x, y, vx, vy, base_color, size, life))

        # A few white "core" sparks
        for _ in range(3):
            angle = random.uniform(-0.5, 0.5) - math.pi * 0.5 * (1 - facing * 0.5)
            speed = random.uniform(5.0, 10.0)
            self._particles.append(
                Particle(x, y, math.cos(angle) * speed, math.sin(angle) * speed,
                         (255, 255, 220), random.randint(2, 4), random.randint(8, 14))
            )

    def emit_landing_dust(self, x: int, y: int):
        for _ in range(6):
            vx   = random.uniform(-2.5, 2.5)
            vy   = random.uniform(-1.5, -0.2)
            size = random.randint(3, 6)
            life = random.randint(10, 18)
            gray = random.randint(140, 190)
            self._particles.append(
                Particle(x + random.randint(-14, 14), y, vx, vy,
                         (gray, gray, gray), size, life, gravity=True)
            )

    def emit_respawn_aura(self, x: int, y: int, color: tuple):
        for i in range(12):
            angle = (2 * math.pi / 12) * i
            speed = random.uniform(2.5, 5.0)
            vx    = math.cos(angle) * speed
            vy    = math.sin(angle) * speed
            size  = random.randint(4, 7)
            life  = random.randint(20, 35)
            self._particles.append(Particle(x, y, vx, vy, color, size, life))

    def emit_shield_break(self, x: int, y: int, color: tuple):
        for _ in range(18):
            angle = random.uniform(-math.pi, math.pi)
            speed = random.uniform(4.0, 12.0)
            vx    = math.cos(angle) * speed
            vy    = math.sin(angle) * speed - 3
            size  = random.randint(4, 8)
            life  = random.randint(25, 45)
            self._particles.append(Particle(x, y, vx, vy, color, size, life))

    # ── Update / Draw ─────────────────────────────────────────────────────────

    def update(self):
        for p in self._particles:
            p.update()
        self._particles = [p for p in self._particles if p.alive]

    def draw(self, surface: pygame.Surface, offset=(0, 0)):
        for p in self._particles:
            p.draw(surface, offset)
