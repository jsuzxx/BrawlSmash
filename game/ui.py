"""
HUD, overlays, countdown, KO announcer, combo counter, blast-zone indicators.
"""
import math
import pygame
from game.constants import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    WHITE, YELLOW, ORANGE, DARK_PANEL,
    DEFAULT_STOCKS, BLAST_LEFT, BLAST_RIGHT, BLAST_TOP, BLAST_BOTTOM,
)


def _cx(surf: pygame.Surface, ref: int = SCREEN_WIDTH) -> int:
    return ref // 2 - surf.get_width() // 2


# ── HUD ───────────────────────────────────────────────────────────────────────

class HUD:
    _STRIP_H   = 128
    _PANEL_W   = 430
    _STOCK_R   = 9
    _STOCK_GAP = 24

    def __init__(self, players):
        self.players = players

        self._f_title   = pygame.font.SysFont("arial", 22, bold=True)
        self._f_name    = pygame.font.SysFont("arial", 20, bold=True)
        self._f_pct     = pygame.font.SysFont("arial", 66, bold=True)
        self._f_small   = pygame.font.SysFont("arial", 14)
        self._f_combo   = pygame.font.SysFont("arial", 44, bold=True)
        self._f_win     = pygame.font.SysFont("arial", 80, bold=True)
        self._f_sub     = pygame.font.SysFont("arial", 26)
        self._f_fps     = pygame.font.SysFont("arial", 16)
        self._f_cdwn    = pygame.font.SysFont("arial", 120, bold=True)
        self._f_cdwn_sm = pygame.font.SysFont("arial", 50, bold=True)
        self._f_ko      = pygame.font.SysFont("arial", 56, bold=True)

        self._strip_bg  = self._make_strip()
        self._portraits = [self._make_portrait(p.color) for p in players]
        self._ko_text: list = []   # list of (text, color, alpha, frame)

    # ── Main draw calls ───────────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface, stocks: dict,
             fps: float = 0.0, debug: bool = False,
             combo: dict = None, pct_shake: list = None,
             max_stocks: int = DEFAULT_STOCKS):
        self._draw_blast_indicators(surface)
        self._draw_strip(surface, stocks,
                         pct_shake or [0] * len(self.players),
                         max_stocks)
        if combo:
            self._draw_combo(surface, combo)
        self._draw_ko_texts(surface)
        if debug:
            self._draw_fps(surface, fps)

    def draw_countdown(self, surface: pygame.Surface, label: str, phase: int):
        """Render 3/2/1/FIGHT! countdown centered on screen."""
        if not label:
            return
        is_go = label == "FIGHT!"
        font  = self._f_cdwn_sm if is_go else self._f_cdwn
        color = (80, 220, 80) if is_go else WHITE

        # Pulsing scale based on time within phase (approximated by label)
        sh = font.render(label, True, (0, 0, 0))
        s  = font.render(label, True, color)
        cx = SCREEN_WIDTH  // 2 - s.get_width()  // 2
        cy = SCREEN_HEIGHT // 2 - s.get_height() // 2

        # Glow overlay
        glow = pygame.Surface((s.get_width() + 60, s.get_height() + 40), pygame.SRCALPHA)
        glow.fill((0, 0, 0, 100))
        surface.blit(glow, (cx - 30, cy - 20))

        surface.blit(sh, (cx + 5, cy + 5))
        surface.blit(s,  (cx, cy))

    def draw_game_over(self, surface: pygame.Surface, winner):
        ov = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 190))
        surface.blit(ov, (0, 0))

        text, color = (f"{winner.name}  WINS!", winner.color) if winner else ("DRAW!", WHITE)
        sh = self._f_win.render(text, True, (0, 0, 0))
        s  = self._f_win.render(text, True, color)
        cx = _cx(s)
        cy = SCREEN_HEIGHT // 2 - s.get_height() // 2 - 28
        surface.blit(sh, (cx + 4, cy + 4))
        surface.blit(s,  (cx, cy))

        sub = self._f_sub.render("R → Rematch          ESC → Menu", True, (190, 190, 200))
        surface.blit(sub, (_cx(sub), cy + s.get_height() + 22))

    def draw_pause(self, surface: pygame.Surface):
        ov = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 150))
        surface.blit(ov, (0, 0))
        s = self._f_win.render("PAUSED", True, WHITE)
        surface.blit(s, (_cx(s), SCREEN_HEIGHT // 2 - s.get_height() // 2))

    def push_ko_text(self, player):
        """Queue a 'BLAST!' KO announcement for this player."""
        self._ko_text.append([player.name + " OUT!", player.color, 255, 90])

    # ── Strip ─────────────────────────────────────────────────────────────────

    @staticmethod
    def _make_strip() -> pygame.Surface:
        surf = pygame.Surface((SCREEN_WIDTH, HUD._STRIP_H), pygame.SRCALPHA)
        for y in range(HUD._STRIP_H):
            alpha = int(205 + 50 * y / HUD._STRIP_H)
            pygame.draw.line(surf, (10, 10, 20, alpha), (0, y), (SCREEN_WIDTH, y))
        pygame.draw.line(surf, (55, 55, 95, 190), (0, 0), (SCREEN_WIDTH, 0), 2)
        return surf

    @staticmethod
    def _make_portrait(color: tuple) -> pygame.Surface:
        size = 58
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        cx, cy, r = size // 2, size // 2, size // 2 - 2
        # Hexagon
        pts = [(cx + r * math.cos(math.radians(60*i - 30)),
                cy + r * math.sin(math.radians(60*i - 30))) for i in range(6)]
        pygame.draw.polygon(surf, color, pts)
        dark  = tuple(max(0, c - 55) for c in color)
        light = tuple(min(255, c + 45) for c in color)
        pygame.draw.polygon(surf, dark, pts, 3)
        inner = [(cx + (r-9) * math.cos(math.radians(60*i-30)),
                  cy + (r-9) * math.sin(math.radians(60*i-30))) for i in range(6)]
        pygame.draw.polygon(surf, light, inner, 2)
        return surf

    def _draw_strip(self, surface: pygame.Surface, stocks: dict, pct_shake: list,
                    max_stocks: int):
        sy = SCREEN_HEIGHT - self._STRIP_H
        surface.blit(self._strip_bg, (0, sy))

        title = self._f_title.render("BRAWLSMASH", True, (130, 130, 195))
        surface.blit(title, (_cx(title), sy + 8))

        for i, player in enumerate(self.players):
            self._draw_panel(surface, player, i, stocks.get(player, 0),
                             sy, pct_shake[i], max_stocks)

    def _draw_panel(self, surface, player, idx, stock_count, sy, shake,
                    max_stocks):
        is_left = idx == 0
        px = 8 if is_left else SCREEN_WIDTH - self._PANEL_W - 8

        # Color tint panel
        panel = pygame.Surface((self._PANEL_W, self._STRIP_H - 4), pygame.SRCALPHA)
        panel.fill((*player.color, 24))
        surface.blit(panel, (px, sy + 2))
        pygame.draw.line(surface, player.color,
                         (px, sy + 2), (px + self._PANEL_W, sy + 2), 3)

        # Portrait
        portrait = self._portraits[idx]
        pox = px + 10 if is_left else px + self._PANEL_W - 10 - portrait.get_width()
        surface.blit(portrait, (pox, sy + 10))

        # Name
        name_s = self._f_name.render(player.name, True, player.color)
        nx = (pox + portrait.get_width() + 10 if is_left
              else pox - 10 - name_s.get_width())
        surface.blit(name_s, (nx, sy + 14))

        # Damage %
        pct_text  = f"{int(player.damage_percent)}%"
        pct_color = self._pct_color(player.damage_percent)
        pct_surf  = self._f_pct.render(pct_text, True, pct_color)
        pct_x = (px + self._PANEL_W - pct_surf.get_width() - 12 if is_left
                 else px + 12)
        pct_y = sy + self._STRIP_H // 2 - pct_surf.get_height() // 2 + 6
        # Shadow
        sh = self._f_pct.render(pct_text, True, (0, 0, 0))
        surface.blit(sh, (pct_x + shake + 2, pct_y + 2))
        surface.blit(pct_surf, (pct_x + shake, pct_y))

        # Stocks
        by = sy + self._STRIP_H - 20
        for i in range(max_stocks):
            cx = (px + 12 + self._STOCK_R + i * self._STOCK_GAP if is_left
                  else px + self._PANEL_W - 12 - self._STOCK_R - i * self._STOCK_GAP)
            alive = i < stock_count
            col = player.color if alive else (30, 30, 48)
            bdr = (200, 210, 230) if alive else (55, 55, 75)
            pygame.draw.circle(surface, col, (cx, by), self._STOCK_R)
            pygame.draw.circle(surface, bdr, (cx, by), self._STOCK_R, 2)

    @staticmethod
    def _pct_color(pct: float) -> tuple:
        if pct < 60:   return WHITE
        if pct < 100:  return YELLOW
        if pct < 150:  return ORANGE
        return (230, 55, 55)

    # ── KO text ───────────────────────────────────────────────────────────────

    def _draw_ko_texts(self, surface: pygame.Surface):
        for entry in self._ko_text:
            text, color, alpha, frames = entry
            s = self._f_ko.render(text, True, color)
            sh = self._f_ko.render(text, True, (0, 0, 0))
            s.set_alpha(alpha); sh.set_alpha(alpha // 2)
            cx = _cx(s)
            cy = SCREEN_HEIGHT // 2 - s.get_height() // 2 - 80
            surface.blit(sh, (cx + 3, cy + 3))
            surface.blit(s, (cx, cy))
            entry[2] = max(0, alpha - 4)   # fade
            entry[3] -= 1

        self._ko_text = [e for e in self._ko_text if e[3] > 0]

    # ── Combo counter ─────────────────────────────────────────────────────────

    def _draw_combo(self, surface: pygame.Surface, combo: dict):
        for player, (count, alpha) in combo.items():
            if count < 2 or alpha <= 0:
                continue
            text = f"{count} HIT COMBO!"
            s  = self._f_combo.render(text, True, player.color)
            sh = self._f_combo.render(text, True, (0, 0, 0))
            s.set_alpha(alpha); sh.set_alpha(alpha // 2)
            cx = _cx(s)
            cy = SCREEN_HEIGHT - self._STRIP_H - 68
            surface.blit(sh, (cx + 3, cy + 3))
            surface.blit(s, (cx, cy))

    # ── Blast zone edge glow ──────────────────────────────────────────────────

    def _draw_blast_indicators(self, surface: pygame.Surface):
        for player in self.players:
            rx = player.rect.centerx
            ry = player.rect.centery
            dl = max(0.0, 1.0 - (rx - BLAST_LEFT)   / (SCREEN_WIDTH  // 2))
            dr = max(0.0, 1.0 - (BLAST_RIGHT - rx)  / (SCREEN_WIDTH  // 2))
            dt = max(0.0, 1.0 - (ry - BLAST_TOP)    / (SCREEN_HEIGHT // 2))
            db = max(0.0, 1.0 - (BLAST_BOTTOM - ry) / (SCREEN_HEIGHT // 2))
            for danger, rect in (
                (dl, pygame.Rect(0, 0, 14, SCREEN_HEIGHT)),
                (dr, pygame.Rect(SCREEN_WIDTH - 14, 0, 14, SCREEN_HEIGHT)),
                (dt, pygame.Rect(0, 0, SCREEN_WIDTH, 14)),
                (db, pygame.Rect(0, SCREEN_HEIGHT - 14, SCREEN_WIDTH, 14)),
            ):
                if danger <= 0: continue
                ov = pygame.Surface(rect.size, pygame.SRCALPHA)
                ov.fill((220, 40, 40, int(min(200, danger * 240))))
                surface.blit(ov, rect.topleft)

    # ── Debug ─────────────────────────────────────────────────────────────────

    def _draw_fps(self, surface: pygame.Surface, fps: float):
        s = self._f_fps.render(f"FPS {fps:.0f}", True, (80, 230, 80))
        surface.blit(s, (_cx(s), 42))
