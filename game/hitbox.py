import pygame


class Hitbox:
    """
    Active hitbox emitted by a player during an attack.
    Position is computed each frame relative to the owner's center + facing direction,
    so the box tracks the character correctly even during movement.
    """

    def __init__(
        self,
        owner,
        offset_x: int,   # horizontal offset from center, positive = in front
        offset_y: int,   # vertical offset from center, positive = downward
        width: int,
        height: int,
        damage: float,
        base_kb: float,  # B in the knockback formula
        kb_angle: float, # degrees: 0 = right, 90 = straight up
        duration: int,   # frames the hitbox stays active
    ):
        self.owner     = owner
        self.offset_x  = offset_x
        self.offset_y  = offset_y
        self.width     = width
        self.height    = height
        self.damage    = damage
        self.base_kb   = base_kb
        self.kb_angle  = kb_angle
        self.duration  = duration
        self._frame    = 0
        self.active    = True
        self.hit_targets: set[int] = set()   # ids of targets already hit this swing

    def get_rect(self) -> pygame.Rect:
        cx = self.owner.rect.centerx + int(self.offset_x * self.owner.facing)
        cy = self.owner.rect.centery + self.offset_y
        return pygame.Rect(
            cx - self.width  // 2,
            cy - self.height // 2,
            self.width,
            self.height,
        )

    def update(self):
        self._frame += 1
        if self._frame >= self.duration:
            self.active = False

    def draw(self, surface: pygame.Surface):
        rect    = self.get_rect()
        overlay = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        overlay.fill((255, 100, 0, 115))
        surface.blit(overlay, rect.topleft)
        pygame.draw.rect(surface, (255, 190, 0), rect, 2)


class Hurtbox:
    """
    Passive collision volume that receives damage.
    Slightly inset from the player rect to prevent edge-pixel false positives.
    """

    def __init__(self, owner):
        self.owner = owner

    def get_rect(self) -> pygame.Rect:
        return self.owner.rect.inflate(-8, -6)

    def draw(self, surface: pygame.Surface):
        rect    = self.get_rect()
        overlay = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        overlay.fill((0, 180, 255, 55))
        surface.blit(overlay, rect.topleft)
        pygame.draw.rect(surface, (0, 210, 255), rect, 1)
