"""
HUD, win screen, pause overlay, combo counter, and blast-zone edge indicators.

Layout (bottom strip, 125 px tall):
  ┌────────────────────┬──────────────────┬────────────────────┐
  │  [portrait]  P1    │   BRAWLSMASH     │    P2  [portrait]  │
  │      127%          │                  │         0%         │
  │  ●●● stocks        │                  │        stocks ●●●  │
  └────────────────────┴──────────────────┴────────────────────┘
"""
import pygame
from game.constants import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    WHITE, YELLOW, ORANGE, DARK_PANEL,
    DEFAULT_STOCKS, BLAST_LEFT, BLAST_RIGHT, BLAST_TOP, BLAST_BOTTOM,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _lerp_color(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def _cx(surf: pygame.Surface, ref: int = SCREEN_WIDTH) -> int:
    return ref // 2 - surf.get_width() // 2


# ── HUD ───────────────────────────────────────────────────────────────────────

class HUD:
    _STRIP_H   = 130
    _PANEL_W   = 420
    _STOCK_R   = 9
    _STOCK_GAP = 24

    def __init__(self, players):
        self.players = players

        self._f_title  = pygame.font.SysFont("arial", 22, bold=True)
        self._f_name   = pygame.font.SysFont("arial", 20, bold=True)
        self._f_pct    = pygame.font.SysFont("arial", 68, bold=True)
        self._f_small  = pygame.font.SysFont("arial", 14)
        self._f_combo  = pygame.font.SysFont("arial", 44, bold=True)
        self._f_win    = pygame.font.SysFont("arial", 80, bold=True)
        self._f_sub    = pygame.font.SysFont("arial", 28)
        self._f_fps    = pygame.font.SysFont("arial", 16)

        # Pre-render static strip background
        self._strip_bg = self._make_strip()

        # Portrait icons per player (colored hexagons, pre-rendered)
        self._portraits = [self._make_portrait(p.color) for p in players]

        # Percentage shake offsets (x, y) reset each frame
        self._pct_shake: list[int] = [0] * len(players)

    # ── Main draw calls ───────────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface, stocks: dict,
             fps: float = 0.0, debug: bool = False,
             combo: dict = None, pct_shake: list = None):
        self._draw_blast_zone_indicators(surface)
        self._draw_strip(surface, stocks, pct_shake or [0] * len(self.players))
        if combo:
            self._draw_combo(surface, combo)
        if debug:
            self._draw_fps(surface, fps)

    def draw_game_over(self, surface: pygame.Surface, winner):
        ov = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 190))
        surface.blit(ov, (0, 0))

        if winner:
            text, color = f"{winner.name}  WINS!", winner.color
        else:
            text, color = "DRAW!", WHITE

        # Drop shadow
        sh = self._f_win.render(text, True, (0, 0, 0))
        ws = self._f_win.render(text, True, color)
        cx = _cx(ws)
        cy = SCREEN_HEIGHT // 2 - ws.get_height() // 2 - 24
        surface.blit(sh, (cx + 4, cy + 4))
        surface.blit(ws, (cx, cy))

        sub = self._f_sub.render("R → Rematch          ESC → Menu", True, (190, 190, 200))
        surface.blit(sub, (_cx(sub), cy + ws.get_height() + 20))

    def draw_pause(self, surface: pygame.Surface):
        ov = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 150))
        surface.blit(ov, (0, 0))
        s = self._f_win.render("PAUSED", True, WHITE)
        surface.blit(s, (_cx(s), SCREEN_HEIGHT // 2 - s.get_height() // 2))

    # ── Strip ─────────────────────────────────────────────────────────────────

    @staticmethod
    def _make_strip() -> pygame.Surface:
        surf = pygame.Surface((SCREEN_WIDTH, HUD._STRIP_H), pygame.SRCALPHA)
        # Dark gradient top to bottom
        for y in range(HUD._STRIP_H):
            alpha = int(200 + 55 * y / HUD._STRIP_H)
            pygame.draw.line(surf, (12, 12, 22, alpha), (0, y), (SCREEN_WIDTH, y))
        # Top border line
        pygame.draw.line(surf, (60, 60, 100, 180), (0, 0), (SCREEN_WIDTH, 0), 2)
        return surf

    @staticmethod
    def _make_portrait(color: tuple) -> pygame.Surface:
        size = 60
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        cx, cy = size // 2, size // 2
        r = size // 2 - 2
        # Hexagon points
        import math
        pts = [(cx + r * math.cos(math.radians(60 * i - 30)),
                cy + r * math.sin(math.radians(60 * i - 30))) for i in range(6)]
        pygame.draw.polygon(surf, color, pts)
        dark = tuple(max(0, c - 50) for c in color)
        pygame.draw.polygon(surf, dark, pts, 3)
        # Inner highlight
        inner_pts = [(cx + (r - 8) * math.cos(math.radians(60 * i - 30)),
                      cy + (r - 8) * math.sin(math.radians(60 * i - 30))) for i in range(6)]
        light = tuple(min(255, c + 40) for c in color)
        pygame.draw.polygon(surf, light, inner_pts, 2)
        return surf

    def _draw_strip(self, surface: pygame.Surface, stocks: dict, pct_shake: list):
        sy = SCREEN_HEIGHT - self._STRIP_H
        surface.blit(self._strip_bg, (0, sy))

        # Title center
        title = self._f_title.render("BRAWLSMASH", True, (140, 140, 195))
        surface.blit(title, (_cx(title), sy + 10))

        # Player panels
        for i, player in enumerate(self.players):
            self._draw_player_panel(surface, player, i, stocks.get(player, 0),
                                    sy, pct_shake[i])

    def _draw_player_panel(self, surface: pygame.Surface, player, idx: int,
                            stock_count: int, sy: int, shake: int):
        is_left = idx == 0
        px = 10 if is_left else SCREEN_WIDTH - self._PANEL_W - 10

        # Subtle panel tint matching player color
        panel = pygame.Surface((self._PANEL_W, self._STRIP_H - 4), pygame.SRCALPHA)
        col_t = (*player.color, 28)
        panel.fill(col_t)
        surface.blit(panel, (px, sy + 2))

        # Colored top border
        pygame.draw.line(surface, player.color,
                         (px, sy + 2), (px + self._PANEL_W, sy + 2), 3)

        # Portrait
        portrait = self._portraits[idx]
        if is_left:
            portrait_x = px + 12
        else:
            portrait_x = px + self._PANEL_W - 12 - portrait.get_width()
        surface.blit(portrait, (portrait_x, sy + 10))

        # Name
        name_s = self._f_name.render(player.name, True, player.color)
        if is_left:
            name_x = portrait_x + portrait.get_width() + 10
        else:
            name_x = portrait_x - 10 - name_s.get_width()
        surface.blit(name_s, (name_x, sy + 14))

        # Damage % — color-coded + optional shake
        pct_text  = f"{int(player.damage_percent)}%"
        pct_color = self._pct_color(player.damage_percent)
        pct_surf  = self._f_pct.render(pct_text, True, pct_color)

        if is_left:
            pct_x = px + self._PANEL_W - pct_surf.get_width() - 16
        else:
            pct_x = px + 16
        pct_y = sy + self._STRIP_H // 2 - pct_surf.get_height() // 2 + 6
        surface.blit(pct_surf, (pct_x + shake, pct_y))

        # Stock icons
        self._draw_stocks(surface, player, stock_count, px, is_left, sy)

    def _draw_stocks(self, surface: pygame.Surface, player, count: int,
                     px: int, is_left: bool, sy: int):
        by = sy + self._STRIP_H - 22
        for i in range(DEFAULT_STOCKS):
            if is_left:
                cx = px + 14 + self._STOCK_R + i * self._STOCK_GAP
            else:
                cx = px + self._PANEL_W - 14 - self._STOCK_R - i * self._STOCK_GAP
            alive = i < count
            col = player.color if alive else (35, 35, 50)
            pygame.draw.circle(surface, col, (cx, by), self._STOCK_R)
            border = (200, 200, 225) if alive else (60, 60, 80)
            pygame.draw.circle(surface, border, (cx, by), self._STOCK_R, 2)

    @staticmethod
    def _pct_color(pct: float) -> tuple:
        if pct < 60:
            return WHITE
        if pct < 100:
            return YELLOW
        if pct < 150:
            return ORANGE
        return (230, 55, 55)

    # ── Combo counter ─────────────────────────────────────────────────────────

    def _draw_combo(self, surface: pygame.Surface, combo: dict):
        """combo = {player: (count, alpha_0_to_255)}"""
        for player, (count, alpha) in combo.items():
            if count < 2 or alpha <= 0:
                continue
            text  = f"{count} HIT COMBO!"
            color = (*player.color, alpha)
            s = self._f_combo.render(text, True, player.color)
            # Fade using alpha surface
            fade = pygame.Surface(s.get_size(), pygame.SRCALPHA)
            fade.fill((0, 0, 0, 0))
            fade.blit(s, (0, 0))
            fade.set_alpha(alpha)
            x = SCREEN_WIDTH // 2 - s.get_width() // 2
            y = SCREEN_HEIGHT - self._STRIP_H - 70
            # Shadow
            sh = self._f_combo.render(text, True, (0, 0, 0))
            sh_fade = pygame.Surface(sh.get_size(), pygame.SRCALPHA)
            sh_fade.blit(sh, (0, 0))
            sh_fade.set_alpha(alpha)
            surface.blit(sh_fade, (x + 3, y + 3))
            surface.blit(fade, (x, y))

    # ── Blast zone edge glow ──────────────────────────────────────────────────

    def _draw_blast_zone_indicators(self, surface: pygame.Surface):
        """
        Faint red glow at screen edges that intensifies as any player
        approaches the blast zone.
        """
        players = self.players
        # Compute how close each player is to each blast zone (0=far, 1=at zone)
        for player in players:
            rx = player.rect.centerx
            ry = player.rect.centery

            danger_l = max(0.0, 1.0 - (rx - BLAST_LEFT)  / (SCREEN_WIDTH  // 2))
            danger_r = max(0.0, 1.0 - (BLAST_RIGHT - rx) / (SCREEN_WIDTH  // 2))
            danger_t = max(0.0, 1.0 - (ry - BLAST_TOP)   / (SCREEN_HEIGHT // 2))
            danger_b = max(0.0, 1.0 - (BLAST_BOTTOM - ry)/ (SCREEN_HEIGHT // 2))

            edges = [
                (danger_l, pygame.Rect(0, 0, 12, SCREEN_HEIGHT)),
                (danger_r, pygame.Rect(SCREEN_WIDTH - 12, 0, 12, SCREEN_HEIGHT)),
                (danger_t, pygame.Rect(0, 0, SCREEN_WIDTH, 12)),
                (danger_b, pygame.Rect(0, SCREEN_HEIGHT - 12, SCREEN_WIDTH, 12)),
            ]
            for danger, rect in edges:
                if danger <= 0:
                    continue
                alpha = int(min(180, danger * 230))
                glow  = pygame.Surface(rect.size, pygame.SRCALPHA)
                glow.fill((220, 40, 40, alpha))
                surface.blit(glow, rect.topleft)

    # ── Debug ─────────────────────────────────────────────────────────────────

    def _draw_fps(self, surface: pygame.Surface, fps: float):
        s = self._f_fps.render(f"FPS {fps:.0f}", True, (80, 230, 80))
        surface.blit(s, (SCREEN_WIDTH // 2 - s.get_width() // 2, 42))
