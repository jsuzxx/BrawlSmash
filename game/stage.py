"""
Stage: platforms + pre-rendered night-city background.
The background is generated once and cached as a Surface for zero runtime cost.
"""
import random
import pygame
from game.constants import SCREEN_WIDTH, SCREEN_HEIGHT, PLATFORM_COLOR


# ── Platform ──────────────────────────────────────────────────────────────────

class Platform:
    _TOP_H   = 5
    _GLOW_H  = 18

    def __init__(self, x: int, y: int, width: int,
                 height: int = 16, color: tuple = PLATFORM_COLOR):
        self.rect   = pygame.Rect(x, y, width, height)
        self.color  = color
        # Pre-render glow surface
        self._glow  = self._make_glow(width)

    @staticmethod
    def _make_glow(w: int) -> pygame.Surface:
        glow = pygame.Surface((w, Platform._GLOW_H), pygame.SRCALPHA)
        for i in range(Platform._GLOW_H):
            alpha = int(55 * (1 - i / Platform._GLOW_H))
            pygame.draw.line(glow, (160, 160, 255, alpha), (0, i), (w, i))
        return glow

    def draw(self, surface: pygame.Surface):
        # Glow above platform
        surface.blit(self._glow,
                     (self.rect.x, self.rect.y - self._GLOW_H))
        # Body
        pygame.draw.rect(surface, self.color, self.rect, border_radius=7)
        # Bright top-edge highlight
        top = pygame.Rect(self.rect.x + 3, self.rect.y,
                          self.rect.width - 6, self._TOP_H)
        pygame.draw.rect(surface, (175, 175, 225), top, border_radius=4)
        # Subtle bottom shadow
        bot = pygame.Rect(self.rect.x + 3, self.rect.bottom - 4,
                          self.rect.width - 6, 4)
        pygame.draw.rect(surface, (40, 40, 65), bot, border_radius=3)


# ── Background ────────────────────────────────────────────────────────────────

class _StageBackground:
    """
    Pre-rendered night-city backdrop.
    Fixed seed ensures a deterministic layout every run.
    """
    def __init__(self):
        self._surf = self._generate()

    @staticmethod
    def _generate() -> pygame.Surface:
        rng  = random.Random(1337)
        surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))

        # ── Sky gradient ──────────────────────────────────────────────────────
        for y in range(SCREEN_HEIGHT):
            t = y / SCREEN_HEIGHT
            r = int(8  + 14 * t)
            g = int(6  +  8 * t)
            b = int(30 + 20 * t)
            pygame.draw.line(surf, (r, g, b), (0, y), (SCREEN_WIDTH, y))

        # ── Moon (crescent) ───────────────────────────────────────────────────
        pygame.draw.circle(surf, (220, 225, 235), (190, 110), 46)
        pygame.draw.circle(surf, (15, 12, 42),    (168,  95), 44)  # cutout

        # ── Stars ─────────────────────────────────────────────────────────────
        for _ in range(180):
            sx = rng.randint(0, SCREEN_WIDTH)
            sy = rng.randint(0, 340)
            sr = rng.choice([1, 1, 1, 2])
            br = rng.randint(140, 255)
            pygame.draw.circle(surf, (br, br, min(255, br + 20)), (sx, sy), sr)

        # ── Back-layer buildings (lighter, smaller) ───────────────────────────
        bx = 0
        while bx < SCREEN_WIDTH:
            bw  = rng.randint(55, 110)
            bh  = rng.randint(80, 240)
            by  = SCREEN_HEIGHT - bh
            col = (rng.randint(18, 28), rng.randint(12, 22), rng.randint(38, 55))
            pygame.draw.rect(surf, col, pygame.Rect(bx, by, bw, bh))
            # Windows
            for wx in range(bx + 6, bx + bw - 6, 14):
                for wy in range(by + 10, SCREEN_HEIGHT - 8, 18):
                    if rng.random() > 0.45:
                        wc = (rng.randint(160, 220), rng.randint(140, 190), rng.randint(50, 100))
                        pygame.draw.rect(surf, wc, pygame.Rect(wx, wy, 7, 9))
            bx += bw + rng.randint(0, 18)

        # ── Front-layer buildings (darker, taller) ────────────────────────────
        bx = -rng.randint(0, 60)
        while bx < SCREEN_WIDTH + 60:
            bw  = rng.randint(70, 160)
            bh  = rng.randint(140, 370)
            by  = SCREEN_HEIGHT - bh
            col = (rng.randint(8, 16), rng.randint(6, 12), rng.randint(20, 35))
            pygame.draw.rect(surf, col, pygame.Rect(bx, by, bw, bh))
            for wx in range(bx + 8, bx + bw - 8, 16):
                for wy in range(by + 14, SCREEN_HEIGHT - 6, 20):
                    if rng.random() > 0.55:
                        wc = (rng.randint(150, 210), rng.randint(130, 180), rng.randint(40, 90))
                        pygame.draw.rect(surf, wc, pygame.Rect(wx, wy, 6, 8))
            # Antenna
            if rng.random() > 0.5:
                ax = bx + bw // 2
                pygame.draw.line(surf, col, (ax, by), (ax, by - rng.randint(15, 40)), 2)
                pygame.draw.circle(surf, (255, 60, 60), (ax, by - rng.randint(15, 40)), 3)

            bx += bw + rng.randint(0, 25)

        # ── Ground fog / ambient glow ─────────────────────────────────────────
        fog = pygame.Surface((SCREEN_WIDTH, 90), pygame.SRCALPHA)
        for fy in range(90):
            alpha = int(35 * (1 - fy / 90))
            pygame.draw.line(fog, (60, 60, 120, alpha), (0, fy), (SCREEN_WIDTH, fy))
        surf.blit(fog, (0, SCREEN_HEIGHT - 90))

        return surf

    def draw(self, surface: pygame.Surface):
        surface.blit(self._surf, (0, 0))


# ── Stage ─────────────────────────────────────────────────────────────────────

class Stage:
    """Battlefield layout: 1 main floor + 3 elevated platforms."""

    def __init__(self):
        cx = SCREEN_WIDTH // 2
        self.platforms: list[Platform] = [
            Platform(cx - 340, 490, 680),   # main floor
            Platform(cx - 350, 340, 220),   # left ledge
            Platform(cx + 130, 340, 220),   # right ledge
            Platform(cx - 100, 240, 200),   # top-center
        ]
        self._bg = _StageBackground()

    def draw(self, surface: pygame.Surface):
        self._bg.draw(surface)
        for p in self.platforms:
            p.draw(surface)

    def get_platforms(self) -> list[Platform]:
        return self.platforms
