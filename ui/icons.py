"""
icons.py
--------
The picture drawn for each file, shared by every screen.

If the scanner ripped the file's real icon or thumbnail (fighter
["metadata"].icon_path), that's what's shown. Otherwise the file gets a
drawn stand-in: a page colored by class with its extension on it.
"""

import pygame

CLASS_COLORS = {
    "Barbarian": (196, 92, 62),
    "Mage": (118, 92, 210),
    "Rogue": (52, 150, 115),
}
DEFAULT_COLOR = (45, 55, 75)


class IconCache:
    def __init__(self, icon_loader=None):
        """icon_loader: function(icon_path, (w, h)) -> Surface, e.g. scanner.icon_to_pygame_surface"""
        self.icon_loader = icon_loader
        self._cache = {}

    def get(self, fighter, size):
        key = (fighter.get("name", ""), size)
        if key not in self._cache:
            self._cache[key] = self._load(fighter, size) or drawn_icon(fighter, size)
        return self._cache[key]

    def _load(self, fighter, size):
        # Scanned files carry their icon on their metadata; the Recycle Bin has
        # no file behind it, so the scanner puts its real icon on the fighter.
        path = getattr(fighter.get("metadata"), "icon_path", None) or fighter.get("icon_path")
        if not (path and self.icon_loader):
            return None
        try:
            return self.icon_loader(path, (size, size))
        except Exception:  # unreadable image, odd .ico, etc.
            return None


def drawn_icon(fighter, size):
    """A file-shaped stand-in icon, `size` pixels square."""
    s = size / 96  # designed at 96 px
    surface = pygame.Surface((size, size), pygame.SRCALPHA)
    if fighter.get("final"):  # the final boss is the bin, whatever it's called
        return _bin_icon(surface, s)
    color = CLASS_COLORS.get(fighter.get("class"), DEFAULT_COLOR)
    x, y, w, h, fold = 12 * s, 3 * s, 72 * s, 90 * s, 22 * s
    page = [(x, y), (x + w - fold, y), (x + w, y + fold), (x + w, y + h), (x, y + h)]
    pygame.draw.polygon(surface, color, page)
    pygame.draw.polygon(surface, (255, 255, 255), [(x + w - fold, y), (x + w - fold, y + fold), (x + w, y + fold)])

    stripe = tuple(min(255, c + 70) for c in color)
    for i in range(3):  # "text lines" on the page
        pygame.draw.rect(surface, stripe, (int(x + 12 * s), int(y + (26 + i * 11) * s),
                                           int((42 - (i % 2) * 12) * s), max(1, int(4 * s))))

    name = fighter.get("name", "")
    ext = name.rsplit(".", 1)[-1].upper() if "." in name.strip(".") else "FILE"
    font = pygame.font.SysFont("arial", max(9, int(16 * s)), bold=True)
    label = font.render(ext[:4], True, (255, 255, 255))
    surface.blit(label, label.get_rect(center=(int(x + w / 2), int(y + h - 22 * s))))
    return surface


def _bin_icon(surface, s):
    """The final boss: a recycle bin."""
    body = (170, 185, 205)
    dark = (110, 122, 140)
    pygame.draw.polygon(surface, body, [(22 * s, 26 * s), (74 * s, 26 * s), (68 * s, 92 * s), (28 * s, 92 * s)])
    pygame.draw.rect(surface, dark, (16 * s, 14 * s, 64 * s, 12 * s))
    pygame.draw.rect(surface, dark, (38 * s, 6 * s, 20 * s, 9 * s))
    for x in (36, 48, 60):  # the ridges
        pygame.draw.line(surface, dark, (x * s, 34 * s), (x * s - (x - 48) * 0.15 * s, 84 * s), max(1, int(4 * s)))
    return surface
