import pygame
from game.constants import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    WHITE, YELLOW, ORANGE, DARK_PANEL,
    DEFAULT_STOCKS,
)


class HUD:
    """
    In-game overlay: damage %, stock icons, title, debug info.
    Also renders the win screen and pause overlay.
    """

    _PANEL_W = 200
    _PANEL_H = 105
    _MARGIN  =  18

    def __init__(self, players):
        self.players = players
        self._f_name  = pygame.font.SysFont("arial", 22, bold=True)
        self._f_pct   = pygame.font.SysFont("arial", 60, bold=True)
        self._f_hint  = pygame.font.SysFont("arial", 15)
        self._f_fps   = pygame.font.SysFont("arial", 17)
        self._f_title = pygame.font.SysFont("arial", 28, bold=True)
        self._f_win   = pygame.font.SysFont("arial", 72, bold=True)
        self._f_sub   = pygame.font.SysFont("arial", 26)

    # ── Main draw calls ───────────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface, stocks: dict,
             fps: float = 0.0, debug: bool = False):
        self._draw_title(surface)
        self._draw_panels(surface, stocks)
        self._draw_hint(surface)
        if debug:
            self._draw_fps(surface, fps)

    def draw_game_over(self, surface: pygame.Surface, winner):
        ov = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 185))
        surface.blit(ov, (0, 0))

        if winner:
            text  = f"{winner.name}  WINS!"
            color = winner.color
        else:
            text  = "DRAW!"
            color = WHITE

        win_surf = self._f_win.render(text, True, color)
        surface.blit(win_surf, (
            SCREEN_WIDTH  // 2 - win_surf.get_width()  // 2,
            SCREEN_HEIGHT // 2 - win_surf.get_height() // 2 - 30,
        ))

        sub_surf = self._f_sub.render("R → Rematch      ESC → Quit", True, (200, 200, 200))
        surface.blit(sub_surf, (
            SCREEN_WIDTH  // 2 - sub_surf.get_width()  // 2,
            SCREEN_HEIGHT // 2 + 50,
        ))

    def draw_pause(self, surface: pygame.Surface):
        ov = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 140))
        surface.blit(ov, (0, 0))
        s = self._f_win.render("PAUSED", True, WHITE)
        surface.blit(s, (SCREEN_WIDTH // 2 - s.get_width() // 2,
                         SCREEN_HEIGHT // 2 - s.get_height() // 2))

    # ── Private ───────────────────────────────────────────────────────────────

    def _panel_rect(self, i: int) -> pygame.Rect:
        y = SCREEN_HEIGHT - self._PANEL_H - self._MARGIN
        x = (self._MARGIN if i == 0
             else SCREEN_WIDTH - self._PANEL_W - self._MARGIN)
        return pygame.Rect(x, y, self._PANEL_W, self._PANEL_H)

    @staticmethod
    def _pct_color(pct: float) -> tuple:
        if pct < 60:
            return WHITE
        if pct < 100:
            return YELLOW
        if pct < 150:
            return ORANGE
        return (230, 55, 55)

    def _draw_panels(self, surface: pygame.Surface, stocks: dict):
        for i, player in enumerate(self.players):
            rect = self._panel_rect(i)
            pygame.draw.rect(surface, DARK_PANEL, rect, border_radius=11)
            pygame.draw.rect(surface, player.color, rect, 3, border_radius=11)

            # Name
            name_s = self._f_name.render(player.name, True, player.color)
            surface.blit(name_s, (rect.x + 12, rect.y + 8))

            # Damage %
            pct_s = self._f_pct.render(
                f"{int(player.damage_percent)}%", True,
                self._pct_color(player.damage_percent),
            )
            surface.blit(pct_s, (
                rect.right - pct_s.get_width() - 10,
                rect.centery - pct_s.get_height() // 2 + 8,
            ))

            # Stock icons
            n_stocks = stocks.get(player, 0)
            self._draw_stocks(surface, player, rect.x + 12,
                              rect.bottom - 18, n_stocks)

    def _draw_stocks(self, surface: pygame.Surface, player,
                     x: int, y: int, remaining: int):
        for i in range(DEFAULT_STOCKS):
            cx = x + i * 24 + 10
            if i < remaining:
                pygame.draw.circle(surface, player.color, (cx, y), 8)
                pygame.draw.circle(surface, (255, 255, 255), (cx, y), 8, 1)
            else:
                pygame.draw.circle(surface, (40, 40, 55), (cx, y), 8)
                pygame.draw.circle(surface, (70, 70, 90), (cx, y), 8, 1)

    def _draw_title(self, surface: pygame.Surface):
        s = self._f_title.render("BrawlSmash", True, (155, 155, 210))
        surface.blit(s, (SCREEN_WIDTH // 2 - s.get_width() // 2, 8))

    def _draw_hint(self, surface: pygame.Surface):
        hints = "A/D+W+G  vs  ←/→+↑+L      F1 hitboxes · P pause"
        s = self._f_hint.render(hints, True, (65, 65, 95))
        surface.blit(s, (SCREEN_WIDTH // 2 - s.get_width() // 2,
                         SCREEN_HEIGHT - 20))

    def _draw_fps(self, surface: pygame.Surface, fps: float):
        s = self._f_fps.render(f"FPS {fps:.0f}", True, (80, 220, 80))
        surface.blit(s, (SCREEN_WIDTH // 2 - s.get_width() // 2, 38))
