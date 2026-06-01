import pygame
from game.constants import SCREEN_WIDTH, PLATFORM_COLOR


class Platform:
    """
    Single platform with passthrough-from-below collision.
    Only the top surface blocks; players can jump up through the floor.
    """
    _HIGHLIGHT_H = 5

    def __init__(self, x: int, y: int, width: int,
                 height: int = 16, color: tuple = PLATFORM_COLOR):
        self.rect  = pygame.Rect(x, y, width, height)
        self.color = color

    def draw(self, surface: pygame.Surface):
        pygame.draw.rect(surface, self.color, self.rect, border_radius=7)
        # Bright top-edge highlight
        top_rect = pygame.Rect(
            self.rect.x + 3, self.rect.y,
            self.rect.width - 6, self._HIGHLIGHT_H,
        )
        pygame.draw.rect(surface, (155, 155, 205), top_rect, border_radius=4)


class Stage:
    """
    Container for all platforms in the current stage (Battlefield layout).
    Extend this class to add new stages later.
    """

    def __init__(self):
        cx = SCREEN_WIDTH // 2
        self.platforms: list[Platform] = [
            Platform(cx - 340, 490, 680),      # main floor
            Platform(cx - 350, 340, 220),      # left ledge
            Platform(cx + 130, 340, 220),      # right ledge
            Platform(cx - 100, 240, 200),      # top-center
        ]

    def draw(self, surface: pygame.Surface):
        for p in self.platforms:
            p.draw(surface)

    def get_platforms(self) -> list[Platform]:
        return self.platforms
