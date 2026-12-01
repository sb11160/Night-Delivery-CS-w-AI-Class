"""
Shared drawing for the menus (the home screen and the garage)
=============================================================
Neon writing and neon frames, to match the glowing signs in the city at night.
"""

import pygame

from renderer3d import shade


def on_black(font, words, color):
    """Writing on a black background, as a full-color picture (so it can be smoothly resized)."""
    text = font.render(words, True, color, (0, 0, 0))
    image = pygame.Surface(text.get_size())
    image.blit(text, (0, 0))
    return image


def neon_text(font, words, color, glow=2, glow_color=None):
    """Bright writing with a soft glow round it (add it to the screen with BLEND_RGB_ADD).
    glow says how strong the glow is; glow_color can make it a different (e.g. darker) color."""
    text = on_black(font, words, color)
    w, h = text.get_size()
    image = pygame.Surface((w + 40, h + 24))
    image.fill((0, 0, 0))
    halo = on_black(font, words, glow_color) if glow_color else text
    blur = pygame.transform.smoothscale(pygame.transform.smoothscale(halo, (w // 8, h // 8)), (w, h))
    for _ in range(glow):
        image.blit(blur, (20, 12), special_flags=pygame.BLEND_RGB_ADD)
    image.blit(text, (20, 12), special_flags=pygame.BLEND_RGB_ADD)
    return image


def neon_frame(screen, rect, color, radius):
    """A glowing neon tube round a rectangle: a bright line with fainter ones outside it."""
    for grow, strength in ((8, 0.12), (5, 0.25), (2, 0.5)):
        pygame.draw.rect(screen, shade(color, strength), rect.inflate(grow * 2, grow * 2), 3,
                         border_radius=radius + grow)
    pygame.draw.rect(screen, color, rect, 2, border_radius=radius)


def glass_panel(screen, rect, alpha=228, color=(6, 8, 16)):
    """A dark, slightly see-through panel (like tinted glass)."""
    panel = pygame.Surface(rect.size, pygame.SRCALPHA)
    panel.fill((*color, alpha))
    screen.blit(panel, rect)


class TextCache:
    """Turns words into pictures, remembering each one (drawing text is slow)."""

    def __init__(self, fonts):
        self.fonts = fonts            # name -> pygame font
        self.images = {}

    def __call__(self, font, words, color):
        key = (font, words, color)
        image = self.images.get(key)
        if image is None:
            if len(self.images) > 400:
                self.images.clear()
            image = self.images[key] = self.fonts[font].render(words, True, color)
        return image
