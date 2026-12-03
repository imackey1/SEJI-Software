"""
desktop_battle.py
-----------------
The battle screen, played on the real desktop instead of in a window.

Same rules, rounds, AUTO, folders and pop-ups as BattleScreen. The difference:
- the screen is a full-screen see-through overlay (desktop/overlay.py),
  so your actual desktop is the battlefield;
- EVERY fighter's REAL desktop icon - your whole team and the whole enemy
  group - glides out of its spot into the arena, lunges at its target, gets
  knocked back, and goes home afterwards (desktop/session.py moves them and
  guarantees they're put back);
- names, HP and mana bars, speech bubbles, damage numbers and the controls
  float over the desktop.

If an icon can't be moved (it isn't on the desktop - e.g. a file hired
from a folder - or "Auto arrange icons" is on), that fighter is drawn as
a copy of its icon instead.
"""

import pygame

from .battle_screen import (BG_COLOR, INFO_W, MANA_READY, PANEL_COLOR, RED, SECONDARY_TEXT, TEXT_COLOR, YELLOW,
                            AUTO_ON_COLOR, GREEN, BattleScreen, _ease_out, fit_text)

KEY_COLOR = (1, 1, 1)       # must match desktop.overlay.KEY_COLOR: these pixels are see-through
COLUMN_GAP = 300            # distance from the screen's center to each side's column of fighters
ENTER_MS = 750              # how long icons take to glide into place
MOVE_EVERY_MS = 30          # how often real icons are repositioned (about 33 times a second)
REASSERT_EVERY_MS = 500     # how often icons are put back in place even if nothing moved (hand drags)
SPRITE_SIZE = 64
HUD_W, HUD_H = 900, 205
INFO_BG = (20, 24, 35)


class DesktopBattleScreen(BattleScreen):
    prompt_dims_screen = False

    def __init__(self, player, session, screen_size, **kwargs):
        self.session = session
        self.screen_w, self.screen_h = screen_size
        cx = self.screen_w // 2
        x0, y0 = cx - HUD_W // 2, self.screen_h - HUD_H - 60  # leave room for the taskbar
        self.hud = pygame.Rect(x0, y0, HUD_W, HUD_H)
        top, bottom = 110, self.hud.y - 40
        self.arena_mid = (cx, (top + bottom) / 2)
        self.row_gap = min(140, (bottom - top) / 3)
        self.handles = {}           # id(fighter) -> (fighter, desktop icon index or None)
        self.glides = {}            # id(fighter) -> {"start": (x, y), "t": ms}
        self.on_desktop = []        # fighters whose real icon is out in the arena
        self.icons_ok = True        # False after a Windows icon call fails: fight on with copies
        self._move_timer = 0

        super().__init__(player, **kwargs)  # starts the first battle

        self.quit_button = pygame.Rect(x0 + 15, y0 + 12, 120, 36)
        self.auto_button = pygame.Rect(x0 + HUD_W - 155, y0 + 12, 140, 36)
        self.log_rect = pygame.Rect(x0 + 15, y0 + 58, 530, 82)
        self.slot_rects = [pygame.Rect(x0 + 560 + (i % 2) * 165, y0 + 58 + (i // 2) * 44, 155, 38) for i in range(4)]
        self.attack_button = pygame.Rect(cx - 290, y0 + 150, 185, 44)
        self.recruit_button = pygame.Rect(cx - 92, y0 + 150, 185, 44)
        self.item_button = pygame.Rect(cx + 105, y0 + 150, 185, 44)
        self.prompt_center = (cx, max(260, (top + self.hud.y) // 2))

    def _desk(self, method, *args, default=None):
        """
        Call the desktop session, but never let a Windows hiccup end the fight:
        the first failure switches to drawn copies of the icons for the rest
        of the battle (every icon moved so far still goes home on close()).
        """
        if not self.icons_ok:
            return default
        try:
            return getattr(self.session, method)(*args)
        except Exception as error:
            self.icons_ok = False
            print(f"Desktop icons stopped responding ({error}); using copies of them instead.")
            return default

    # ------------------------------------------------------------ positions
    def slot(self, ally, index, count):
        cx, cy = self.arena_mid
        return cx + (-COLUMN_GAP if ally else COLUMN_GAP), cy + (index - (count - 1) / 2) * self.row_gap

    def handle(self, fighter):
        # Cached per fighter. The fighter itself is stored too: Python reuses
        # id() numbers once an old fighter is gone, and a new one must never
        # inherit the old one's desktop icon.
        entry = self.handles.get(id(fighter))
        if entry is None or entry[0] is not fighter:
            entry = (fighter, self._desk("find", fighter.data))
            self.handles[id(fighter)] = entry
        return entry[1]

    def is_real(self, fighter):
        return self.icons_ok and self.session.can_move and self.handle(fighter) is not None

    def icon_half(self, fighter):
        if self.is_real(fighter):
            w, h = self._desk("icon_size", self.handle(fighter), default=(SPRITE_SIZE, SPRITE_SIZE))
            return max(16, h // 2)
        return SPRITE_SIZE // 2

    def position(self, fighter):
        hx, hy = self.home(fighter)
        glide = self.glides.get(id(fighter))
        if glide:
            p = _ease_out(min(1.0, glide["t"] / ENTER_MS))
            sx, sy = glide["start"]
            hx, hy = sx + (hx - sx) * p, sy + (hy - sy) * p
        dx, dy = self.offsets.get(id(fighter), (0.0, 0.0))
        return hx + dx, hy + dy + self._ko_drop(fighter)

    def banner_center(self):
        return self.screen_w // 2, 52

    # ------------------------------------------------------------ icons in and out
    def _start_battle(self):
        moving_from = {}
        if self.run.battle is not None:
            # Where every icon in the arena is right now, by desktop icon
            where = {self.handle(f): self.position(f) for f in self.on_desktop if self.handle(f) is not None}
            team_icons = {self.handle(m) for m in self.run.team if self.handle(m) is not None}
            for enemy in self.run.battle.enemies:
                if self.handle(enemy) in team_icons:  # recruited: it walks over to your side instead
                    self.on_desktop = [f for f in self.on_desktop if f is not enemy]
                else:
                    self._send_home(enemy)      # last battle's enemies go home
            for member in self.run.team:
                moving_from[id(member)] = where.get(self.handle(member)) if self.handle(member) is not None \
                    else (self.position(member) if any(member is f for f in self.on_desktop) else None)
        super()._start_battle()
        for fighter in self.everyone():
            self._bring_out(fighter, moving_from.get(id(fighter)))
        if any(self.is_real(f) for f in self.everyone()):
            self._desk("begin")

    def _bring_out(self, fighter, current=None):
        """Glide this fighter's icon to its spot: from where it is now, its desktop home, or the screen edge."""
        if current is None and self.handle(fighter) is not None:
            current = self._desk("icon_center", self.handle(fighter))
        if current is None:  # not on the desktop (or Windows didn't answer): slide in from the edge
            current = (-80 if self.is_ally(fighter) else self.screen_w + 80, self.arena_mid[1])
        self.glides[id(fighter)] = {"start": current, "t": 0}
        if not any(fighter is f for f in self.on_desktop):
            self.on_desktop.append(fighter)

    def _send_home(self, fighter):
        if self.handle(fighter) is not None:
            self._desk("put_back", self.handle(fighter))
        self.on_desktop = [f for f in self.on_desktop if f is not fighter]
        self.glides.pop(id(fighter), None)

    def on_release(self, member):
        self._send_home(member)  # the teammate who left goes back to its spot

    def update(self, dt):
        super().update(dt)
        for key, glide in list(self.glides.items()):
            glide["t"] += dt
            if glide["t"] >= ENTER_MS:
                del self.glides[key]
        self._move_timer += dt
        self._reassert_timer = getattr(self, "_reassert_timer", 0) + dt
        if self._reassert_timer >= REASSERT_EVERY_MS:  # pull back any fighter dragged away by hand
            self._reassert_timer = 0
            self._desk("reassert")
        if self._move_timer >= MOVE_EVERY_MS:
            self._move_timer = 0
            for fighter in self.on_desktop:
                if self.is_real(fighter):
                    self._desk("move_center_to", self.handle(fighter), *self.position(fighter))

    def close(self):
        """Put every icon back where it was. Called when leaving the battle."""
        try:
            self.session.restore_all()  # always tried, even after icons stopped responding
        except Exception as error:
            print(f"Couldn't put every icon back ({error}). Run the game again and it will finish the job.")

    # ------------------------------------------------------------ drawing
    def draw(self, screen):
        mouse_pos = pygame.mouse.get_pos()
        screen.fill(KEY_COLOR)  # see-through: the real desktop shows here
        self._draw_arena(screen)
        self._draw_hud(screen, mouse_pos)
        if self.prompt:
            self._draw_prompt(screen, mouse_pos)

    def _draw_fighter(self, screen, fighter):
        x, y = self.position(fighter)
        hx, hy = self.home(fighter)
        half = self.icon_half(fighter)
        rect = pygame.Rect(0, 0, half * 2, half * 2)
        rect.center = (int(x), int(y))
        if not self.is_real(fighter):
            icon = self.icon_for(fighter.data, SPRITE_SIZE)
            if fighter.recruited:
                icon = icon.copy()
                icon.set_alpha(110)
            screen.blit(icon, icon.get_rect(center=rect.center))
        if fighter.recruited:
            self.pill(screen, "JOINING", self.small_font, GREEN, (rect.centerx, rect.top - 10))
        if self._flashing(fighter):
            pygame.draw.rect(screen, (255, 255, 255), rect.inflate(14, 14), width=4, border_radius=8)
        if self._ko_drop(fighter):
            r = rect.inflate(6, 6)
            pygame.draw.line(screen, RED, r.topleft, r.bottomright, 6)
            pygame.draw.line(screen, RED, r.topright, r.bottomleft, 6)
            self.pill(screen, "KO", self.number_font, RED, (rect.centerx, rect.top - 6))
        if fighter is self.selected_fighter:
            pygame.draw.rect(screen, YELLOW, rect.inflate(16, 16), width=3, border_radius=8)
        self._draw_plan_tag(screen, fighter, rect)
        x0 = self.info_x(fighter, hx)
        pygame.draw.rect(screen, INFO_BG, (x0 - 8, hy - 46, INFO_W + 16, 90), border_radius=10)
        self._draw_info(screen, fighter, hx, hy)

    def _draw_hud(self, screen, mouse_pos):
        pygame.draw.rect(screen, BG_COLOR, self.hud, border_radius=14)
        pygame.draw.rect(screen, PANEL_COLOR, self.hud, width=2, border_radius=14)
        title, boss = self.battle_title()
        self.draw_text(screen, title, self.text_font, RED if boss else TEXT_COLOR, (self.hud.centerx + 20, self.hud.y + 30))
        self.draw_text(screen, f"GOLD {self.run.gold}", self.small_font, YELLOW, (self.hud.x + 200, self.hud.y + 30))
        self.draw_button(screen, self.quit_button, "QUIT RUN", mouse_pos)
        self.draw_button(screen, self.auto_button, "AUTO: ON" if self.auto else "AUTO: OFF", mouse_pos,
                         color=AUTO_ON_COLOR if self.auto else None)
        self._draw_log(screen, self.log_rect, 4)
        self._draw_inventory(screen, mouse_pos)
        self.draw_action_buttons(screen, mouse_pos)
        text, color = self._status()
        if text:
            self.pill(screen, fit_text(text, self.small_font, HUD_W - 40), self.small_font, color,
                      (self.hud.centerx, self.hud.y - 22))
