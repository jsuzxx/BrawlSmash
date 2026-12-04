"""Small test helpers."""


class Keys:
    """Stand-in for ``pygame.key.get_pressed()``.

    ``Keys([pygame.K_w])`` reports only W as held; every other key is False.
    """

    def __init__(self, pressed=()):
        self.pressed = set(pressed)

    def __getitem__(self, key):
        return key in self.pressed
