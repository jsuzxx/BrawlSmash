import pygame
from game.constants import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    WHITE, YELLOW, DARK_PANEL,
)


class HUD:
    """
    In-game overlay rendering damage percentages for each player,
    styled after the Smash Bros bottom-panel aesthetic.
    """

    _PANEL_W = 195
    _PANEL_H =  98
    _MARGIN  =  18

    def __init__(self, players):
        self.players = players
        self._font_name  = pygame.font.SysFont("arial", 22, bold=True)
        self._font_pct   = pygame.font.SysFont("arial", 58, bold=True)
        self._font_hint  = pygame.font.SysFont("arial", 15)
        self._font_fps   = pygame.font.SysFont("arial", 17)
        self._font_title = pygame.font.SysFont("arial", 26, bold=True)

    def draw(self, surface: pygame.Surface, fps: float = 0.0, debug: bool = False):
        self._draw_title(surface)
        self._draw_panels(surface)
        self._draw_hint(surface)
        if debug:
            self._draw_fps(surface, fps)

    # ── Private ───────────────────────────────────────────────────────────────

    def _panel_rect(self, index: int) -> pygame.Rect:
        y = SCREEN_HEIGHT - self._PANEL_H - self._MARGIN
        x = (self._MARGIN if index == 0
             else SCREEN_WIDTH - self._PANEL_W - self._MARGIN)
        return pygame.Rect(x, y, self._PANEL_W, self._PANEL_H)

    @staticmethod
    def _damage_color(pct: float) -> tuple:
        if pct < 60:
            return WHITE
        if pct < 100:
            return YELLOW
        if pct < 150:
            return (255, 140, 0)
        return (230, 55, 55)

    def _draw_panels(self, surface: pygame.Surface):
        for i, player in enumerate(self.players):
            rect = self._panel_rect(i)

            pygame.draw.rect(surface, DARK_PANEL, rect, border_radius=11)
            pygame.draw.rect(surface, player.color, rect, 3, border_radius=11)

            # Player name
            name_surf = self._font_name.render(player.name, True, player.color)
            surface.blit(name_surf, (rect.x + 12, rect.y + 10))

            # Damage % (right-aligned inside panel, vertically centered)
            pct_text = f"{int(player.damage_percent)}%"
            pct_surf = self._font_pct.render(
                pct_text, True, self._damage_color(player.damage_percent)
            )
            px = rect.right  - pct_surf.get_width()  - 10
            py = rect.centery - pct_surf.get_height() // 2 + 8
            surface.blit(pct_surf, (px, py))

    def _draw_title(self, surface: pygame.Surface):
        surf = self._font_title.render("BrawlSmash", True, (160, 160, 210))
        x = SCREEN_WIDTH  // 2 - surf.get_width()  // 2
        surface.blit(surf, (x, 8))

    def _draw_hint(self, surface: pygame.Surface):
        surf = self._font_hint.render("F1 → debug hitboxes", True, (70, 70, 100))
        x = SCREEN_WIDTH  // 2 - surf.get_width()  // 2
        surface.blit(surf, (x, SCREEN_HEIGHT - 20))

    def _draw_fps(self, surface: pygame.Surface, fps: float):
        surf = self._font_fps.render(f"FPS {fps:.0f}", True, (80, 220, 80))
        surface.blit(surf, (SCREEN_WIDTH // 2 - surf.get_width() // 2, 36))
