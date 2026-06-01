"""Minimal UI widget library: Button and Slider."""
import pygame


class Button:
    def __init__(self, x: int, y: int, w: int, h: int, label: str,
                 font: pygame.font.Font,
                 color=(55, 55, 85), hover_color=(85, 85, 130),
                 text_color=(220, 220, 235), border_radius=10):
        self.rect         = pygame.Rect(x, y, w, h)
        self.label        = label
        self.font         = font
        self.color        = color
        self.hover_color  = hover_color
        self.text_color   = text_color
        self.border_radius = border_radius
        self.hovered      = False

    def handle_event(self, event) -> bool:
        """Returns True on left-click."""
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                return True
        return False

    def draw(self, surface: pygame.Surface):
        col = self.hover_color if self.hovered else self.color
        pygame.draw.rect(surface, col, self.rect, border_radius=self.border_radius)
        pygame.draw.rect(surface, (100, 100, 155), self.rect, 2,
                         border_radius=self.border_radius)
        s = self.font.render(self.label, True, self.text_color)
        surface.blit(s, (self.rect.centerx - s.get_width()  // 2,
                         self.rect.centery - s.get_height() // 2))


class Slider:
    def __init__(self, x: int, y: int, w: int, label: str,
                 font: pygame.font.Font,
                 min_val: float = 0.0, max_val: float = 1.0,
                 value: float = 0.5):
        self.rect     = pygame.Rect(x, y, w, 30)
        self.label    = label
        self.font     = font
        self.min_val  = min_val
        self.max_val  = max_val
        self.value    = value
        self._drag    = False

    def handle_event(self, event) -> bool:
        """Returns True if value changed."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self._drag = True
                self._set(event.pos[0])
                return True
        if event.type == pygame.MOUSEBUTTONUP:
            self._drag = False
        if event.type == pygame.MOUSEMOTION and self._drag:
            self._set(event.pos[0])
            return True
        return False

    def _set(self, mx: int):
        r = (mx - self.rect.x) / self.rect.width
        self.value = self.min_val + (self.max_val - self.min_val) * max(0.0, min(1.0, r))

    def draw(self, surface: pygame.Surface):
        lbl = self.font.render(self.label, True, (170, 170, 210))
        surface.blit(lbl, (self.rect.x, self.rect.y - 24))

        # Track
        tr = pygame.Rect(self.rect.x, self.rect.centery - 4, self.rect.width, 8)
        pygame.draw.rect(surface, (35, 35, 55), tr, border_radius=4)

        # Fill
        ratio = (self.value - self.min_val) / (self.max_val - self.min_val)
        fw = int(ratio * self.rect.width)
        if fw > 0:
            pygame.draw.rect(surface,
                             (70, 120, 200),
                             pygame.Rect(self.rect.x, self.rect.centery - 4, fw, 8),
                             border_radius=4)

        # Handle
        hx = self.rect.x + fw
        pygame.draw.circle(surface, (170, 200, 255), (hx, self.rect.centery), 12)
        pygame.draw.circle(surface, (210, 230, 255), (hx, self.rect.centery), 12, 2)

        # Percentage
        pct = self.font.render(f"{int(ratio * 100)}%", True, (190, 190, 220))
        surface.blit(pct, (self.rect.right + 14,
                           self.rect.centery - pct.get_height() // 2))
