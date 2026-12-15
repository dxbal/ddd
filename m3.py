"""
Material 3 em pygame: paleta (tema escuro baseline), formas, botoes, segmented,
switch, slider, cards, dialogos e icones desenhados por codigo.
Tambem tem a View: converte a tela do aparelho (qualquer tamanho) para o
quadro logico 960x540 do jogo, com barras nas sobras.
"""
import math

import pygame

# ------------------------------------------------------------------ cores (M3 dark baseline)
C = dict(
    primary=(208, 188, 255), on_primary=(56, 30, 114),
    primary_container=(79, 55, 139), on_primary_container=(234, 221, 255),
    secondary=(204, 194, 220), secondary_container=(74, 68, 88), on_secondary_container=(232, 222, 248),
    tertiary=(239, 184, 200), tertiary_container=(125, 82, 96), on_tertiary_container=(255, 216, 228),
    surface=(20, 18, 24), surface_container_low=(29, 27, 32), surface_container=(33, 31, 38),
    surface_container_high=(43, 41, 48), surface_container_highest=(54, 52, 59),
    on_surface=(230, 224, 233), on_surface_variant=(202, 196, 208),
    outline=(147, 143, 153), outline_variant=(73, 69, 79),
    error=(242, 184, 181), on_error=(96, 20, 16), error_container=(140, 29, 24), on_error_container=(249, 222, 220),
    ok=(129, 201, 149), ok_container=(20, 83, 45), on_ok_container=(196, 238, 208),
    yellow=(255, 214, 90), on_yellow=(60, 44, 0),
)

LW_, LH_ = 960, 540          # quadro logico (o mesmo W x H do jogo)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ------------------------------------------------------------------ fontes
_fcache = {}


def font(size, bold=False):
    key = (size, bold)
    if key in _fcache:
        return _fcache[key]
    f = None
    for name in ("roboto", "notosans", "dejavusans", "arial", "liberationsans"):
        try:
            path = pygame.font.match_font(name, bold=bold)
        except Exception:
            path = None
        if path:
            try:
                f = pygame.font.Font(path, size)
                break
            except Exception:
                f = None
    if f is None:
        f = pygame.font.Font(None, int(size * 1.25))
    _fcache[key] = f
    return f


class Type:
    """Escala tipografica do M3 (tamanhos ja adaptados ao quadro 960x540)."""
    @property
    def label(self): return font(18, True)
    @property
    def body(self): return font(20)
    @property
    def body_b(self): return font(20, True)
    @property
    def title(self): return font(26, True)
    @property
    def headline(self): return font(36, True)
    @property
    def display(self): return font(64, True)


T = Type()


def text(surf, f, s, pos, color=None, anchor="topleft"):
    img = f.render(s, True, color or C["on_surface"])
    r = img.get_rect()
    setattr(r, anchor, pos)
    surf.blit(img, r)
    return r


def fit_text(f, s, maxw):
    """Corta com reticencias para caber."""
    if f.size(s)[0] <= maxw:
        return s
    while len(s) > 1 and f.size(s + "…")[0] > maxw:
        s = s[:-1]
    return s + "…"


def fill_rr(surf, color, rect, radius, alpha=255, width=0):
    r = pygame.Rect(rect)
    if alpha >= 255:
        pygame.draw.rect(surf, color, r, width, border_radius=int(radius))
        return
    s = pygame.Surface(r.size, pygame.SRCALPHA)
    pygame.draw.rect(s, (*color, int(alpha)), s.get_rect(), width, border_radius=int(radius))
    surf.blit(s, r.topleft)


def fill_circle(surf, color, center, r, alpha=255, width=0):
    if alpha >= 255:
        pygame.draw.circle(surf, color, center, r, width)
        return
    s = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
    pygame.draw.circle(s, (*color, int(alpha)), (r + 1, r + 1), r, width)
    surf.blit(s, (center[0] - r - 1, center[1] - r - 1))


def scrim(surf, alpha=140):
    s = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    s.fill((0, 0, 0, alpha))
    surf.blit(s, (0, 0))


# ------------------------------------------------------------------ icones (vetoriais)
def glyph(surf, name, c, size, color, t=0.0):
    """Desenha um icone centrado em c com 'size' px de lado."""
    x, y = c
    u = size / 24.0
    w = max(2, int(2.2 * u))

    def P(px, py):
        return (x + (px - 12) * u, y + (py - 12) * u)

    if name == "play":
        pygame.draw.polygon(surf, color, [P(7, 4), P(7, 20), P(20, 12)])
    elif name == "person":
        pygame.draw.circle(surf, color, P(12, 8), int(4 * u))
        pygame.draw.ellipse(surf, color, pygame.Rect(*P(4.5, 14), 15 * u, 12 * u))
    elif name == "group":
        pygame.draw.circle(surf, color, P(8.5, 8), int(3.4 * u))
        pygame.draw.circle(surf, color, P(16, 9), int(3 * u))
        pygame.draw.ellipse(surf, color, pygame.Rect(*P(2, 13.5), 13 * u, 11 * u))
        pygame.draw.ellipse(surf, color, pygame.Rect(*P(11, 14.5), 11.5 * u, 9 * u))
    elif name == "settings":
        for i in range(8):
            a = i * math.pi / 4
            pygame.draw.line(surf, color, P(12 + math.cos(a) * 7, 12 + math.sin(a) * 7),
                             P(12 + math.cos(a) * 10, 12 + math.sin(a) * 10), max(3, int(3.4 * u)))
        pygame.draw.circle(surf, color, (x, y), int(8 * u))
        pygame.draw.circle(surf, C["surface"], (x, y), int(3.4 * u))
    elif name == "back":
        pygame.draw.lines(surf, color, False, [P(19, 12), P(5, 12)], w)
        pygame.draw.lines(surf, color, False, [P(11, 5), P(4.5, 12), P(11, 19)], w)
    elif name == "close":
        pygame.draw.line(surf, color, P(6, 6), P(18, 18), w)
        pygame.draw.line(surf, color, P(18, 6), P(6, 18), w)
    elif name == "pause":
        pygame.draw.rect(surf, color, (*P(6.5, 5), 4 * u, 14 * u), border_radius=int(u))
        pygame.draw.rect(surf, color, (*P(13.5, 5), 4 * u, 14 * u), border_radius=int(u))
    elif name == "check":
        pygame.draw.lines(surf, color, False, [P(5, 12.5), P(10, 17.5), P(19, 7)], w + 1)
    elif name == "left":
        pygame.draw.lines(surf, color, False, [P(15, 5), P(8, 12), P(15, 19)], w + 1)
    elif name == "right":
        pygame.draw.lines(surf, color, False, [P(9, 5), P(16, 12), P(9, 19)], w + 1)
    elif name == "up":
        pygame.draw.lines(surf, color, False, [P(5, 15), P(12, 8), P(19, 15)], w + 1)
        pygame.draw.lines(surf, color, False, [P(5, 20), P(12, 13), P(19, 20)], w + 1)
    elif name == "slide":
        pygame.draw.lines(surf, color, False, [P(4, 5), P(11, 12), P(4, 19)], w + 1)
        pygame.draw.lines(surf, color, False, [P(12, 5), P(19, 12), P(12, 19)], w + 1)
    elif name == "bat":
        a = math.radians(-40)
        ca, sa = math.cos(a), math.sin(a)
        L0, L1 = -9, 9
        p0 = (x + ca * L0 * u, y + sa * L0 * u)
        p1 = (x + ca * L1 * u, y + sa * L1 * u)
        pygame.draw.line(surf, color, p0, p1, int(3.2 * u))
        pygame.draw.line(surf, color, (x + ca * 1 * u, y + sa * 1 * u), p1, int(6.4 * u))
        pygame.draw.circle(surf, color, (int(p0[0]), int(p0[1])), int(2.4 * u))
    elif name == "backspace":
        pygame.draw.polygon(surf, color, [P(3, 12), P(8.5, 5.5), P(20, 5.5), P(20, 18.5), P(8.5, 18.5)], w)
        pygame.draw.line(surf, color, P(11, 9), P(16, 15), w)
        pygame.draw.line(surf, color, P(16, 9), P(11, 15), w)
    elif name == "shift":
        pygame.draw.polygon(surf, color, [P(12, 4), P(20, 13), P(15, 13), P(15, 20), P(9, 20), P(9, 13), P(4, 13)], w)
    elif name == "edit":
        pygame.draw.line(surf, color, P(5, 19), P(18, 6), int(4 * u))
        pygame.draw.polygon(surf, color, [P(4, 20), P(4.5, 16), P(8, 19.5)])
    elif name == "flag":
        pygame.draw.line(surf, color, P(6, 3), P(6, 21), w)
        pygame.draw.polygon(surf, color, [P(6, 4), P(19, 4), P(15, 9), P(19, 14), P(6, 14)])


# ------------------------------------------------------------------ view (tela real -> quadro 960x540)
class View:
    def __init__(self):
        self.canvas = pygame.Surface((LW_, LH_))
        self.s, self.ox, self.oy = 1.0, 0, 0
        self.update()

    def update(self):
        win = pygame.display.get_surface()
        if win is None:
            return
        ww, wh = win.get_size()
        self.s = min(ww / LW_, wh / LH_)
        self.ox = (ww - LW_ * self.s) / 2
        self.oy = (wh - LH_ * self.s) / 2

    def to_logical(self, p):
        return ((p[0] - self.ox) / self.s, (p[1] - self.oy) / self.s)

    def from_norm(self, nx, ny):
        win = pygame.display.get_surface()
        ww, wh = win.get_size()
        return self.to_logical((nx * ww, ny * wh))

    def present(self):
        win = pygame.display.get_surface()
        self.update()
        win.fill((0, 0, 0))
        size = (max(1, int(LW_ * self.s)), max(1, int(LH_ * self.s)))
        if size == (LW_, LH_):
            win.blit(self.canvas, (int(self.ox), int(self.oy)))
        else:
            win.blit(pygame.transform.scale(self.canvas, size), (int(self.ox), int(self.oy)))
        pygame.display.flip()


# ------------------------------------------------------------------ interface (widgets)
class UI:
    """Estado do ponteiro (dedo ou mouse) + widgets M3 que desenham e respondem."""

    def __init__(self, surf, view):
        self.s, self.view = surf, view
        self.pos = (-999, -999)
        self.down = False
        self.down_pos = (-999, -999)
        self.up_pos = None
        self.drag = None
        self.locked = False         # true enquanto um dialogo cobre os widgets de baixo
        self.t = 0.0

    def feed(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.pos = self.down_pos = self.view.to_logical(e.pos)
            self.down = True
        elif e.type == pygame.MOUSEMOTION:
            self.pos = self.view.to_logical(e.pos)
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            self.pos = self.up_pos = self.view.to_logical(e.pos)
            self.down = False

    def end_frame(self):
        self.up_pos = None
        if not self.down:
            self.drag = None

    # ---- estados
    def _hover(self, r):
        return not self.locked and r.collidepoint(self.pos) and not self.down

    def _pressed(self, r):
        return not self.locked and self.down and r.collidepoint(self.down_pos) and r.collidepoint(self.pos)

    def _clicked(self, r):
        return (not self.locked and self.up_pos is not None and r.collidepoint(self.up_pos)
                and r.collidepoint(self.down_pos))

    def _layer(self, r, fg, radius):
        if self._pressed(r):
            fill_rr(self.s, fg, r, radius, 36)
        elif self._hover(r):
            fill_rr(self.s, fg, r, radius, 20)

    # ---- componentes
    def card(self, rect, color="surface_container", radius=20):
        fill_rr(self.s, C[color], rect, radius)

    def button(self, rect, label, kind="filled", enabled=True, icon=None, f=None):
        r = pygame.Rect(rect)
        f = f or T.title if r.h >= 64 else (f or T.body_b)
        bg, fg, border = {
            "filled": (C["primary"], C["on_primary"], None),
            "tonal": (C["secondary_container"], C["on_secondary_container"], None),
            "outlined": (None, C["primary"], C["outline"]),
            "text": (None, C["primary"], None),
            "error": (C["error_container"], C["on_error_container"], None),
            "ok": (C["ok_container"], C["on_ok_container"], None),
            "yellow": (C["yellow"], C["on_yellow"], None),
        }[kind]
        rad = r.h // 2
        if not enabled:
            fill_rr(self.s, C["on_surface"], r, rad, 30) if kind != "text" else None
            fg = mix(C["surface"], C["on_surface"], 0.38)
        else:
            if bg:
                fill_rr(self.s, bg, r, rad)
            if border:
                fill_rr(self.s, border, r, rad, 255, 2)
            self._layer(r, fg, rad)
        img = f.render(label, True, fg)
        iw = int(r.h * 0.42) if icon else 0
        gap = 10 if icon else 0
        total = iw + gap + img.get_width()
        x0 = r.centerx - total // 2
        if icon:
            glyph(self.s, icon, (x0 + iw // 2, r.centery), iw + 6, fg)
        self.s.blit(img, (x0 + iw + gap, r.centery - img.get_height() // 2))
        return enabled and self._clicked(r)

    def icon_button(self, center, r, name, kind="tonal", on=False):
        rect = pygame.Rect(center[0] - r, center[1] - r, r * 2, r * 2)
        bg, fg = {
            "tonal": (C["secondary_container"], C["on_secondary_container"]),
            "filled": (C["primary"], C["on_primary"]),
            "standard": (None, C["on_surface_variant"]),
            "container": (C["primary_container"], C["on_primary_container"]),
        }[kind]
        if bg:
            fill_circle(self.s, bg, center, r)
        self._layer(rect, fg, r)
        glyph(self.s, name, center, int(r * 1.05), fg)
        return self._clicked(rect)

    def segmented(self, rect, labels, idx):
        r = pygame.Rect(rect)
        n = len(labels)
        w = r.w / n
        new = idx
        for i, lab in enumerate(labels):
            seg = pygame.Rect(int(r.x + i * w), r.y, int(w) + (1 if i < n - 1 else 0), r.h)
            on = i == idx
            if on:
                fill_rr(self.s, C["secondary_container"], seg, r.h // 2 if (i in (0, n - 1)) else 0)
                if i not in (0, n - 1):
                    pygame.draw.rect(self.s, C["secondary_container"], seg)
            self._layer(seg, C["on_surface"], 0)
            fg = C["on_secondary_container"] if on else C["on_surface"]
            img = T.body_b.render(lab, True, fg)
            iw = 20 if on else 0
            x0 = seg.centerx - (iw + img.get_width()) // 2
            if on:
                glyph(self.s, "check", (x0 + 8, seg.centery), 20, fg)
            self.s.blit(img, (x0 + iw, seg.centery - img.get_height() // 2))
            if self._clicked(seg):
                new = i
        fill_rr(self.s, C["outline"], r, r.h // 2, 255, 2)
        for i in range(1, n):
            x = int(r.x + i * w)
            pygame.draw.line(self.s, C["outline"], (x, r.y + 2), (x, r.bottom - 3), 2)
        return new

    def switch_row(self, rect, label, on, sub=None):
        r = pygame.Rect(rect)
        self._layer(r, C["on_surface"], 14)
        text(self.s, T.body, label, (r.x + 16, r.centery - (9 if sub else 0)), C["on_surface"], "midleft")
        if sub:
            text(self.s, font(16), sub, (r.x + 16, r.centery + 12), C["on_surface_variant"], "midleft")
        tw, th = 52, 32
        tr = pygame.Rect(r.right - tw - 16, r.centery - th // 2, tw, th)
        if on:
            fill_rr(self.s, C["primary"], tr, th // 2)
            knob = (tr.right - 16, tr.centery)
            fill_circle(self.s, C["on_primary"], knob, 12)
            glyph(self.s, "check", knob, 16, C["primary"])
        else:
            fill_rr(self.s, C["surface_container_highest"], tr, th // 2)
            fill_rr(self.s, C["outline"], tr, th // 2, 255, 2)
            fill_circle(self.s, C["outline"], (tr.x + 16, tr.centery), 8)
        return (not on) if self._clicked(r) else on

    def slider(self, rect, value, lo, hi, step=0.1, label=None, fmt="{:.1f}"):
        r = pygame.Rect(rect)
        if label:
            text(self.s, T.body, label, (r.x, r.y), C["on_surface"])
            text(self.s, T.body_b, fmt.format(value), (r.right, r.y), C["primary"], "topright")
        ty = r.bottom - 16
        tr = pygame.Rect(r.x, ty - 4, r.w, 8)
        frac = (value - lo) / (hi - lo)
        hx = int(r.x + 12 + (r.w - 24) * frac)
        key = (r.x, r.y, r.w)
        hit = pygame.Rect(r.x - 8, ty - 26, r.w + 16, 52)
        if not self.locked and self.down and self.drag is None and hit.collidepoint(self.down_pos):
            self.drag = key
        new = value
        if self.drag == key and self.down:
            f = min(1.0, max(0.0, (self.pos[0] - r.x - 12) / (r.w - 24)))
            new = lo + f * (hi - lo)
            new = round(new / step) * step
            new = min(hi, max(lo, new))
            frac = (new - lo) / (hi - lo)
            hx = int(r.x + 12 + (r.w - 24) * frac)
        fill_rr(self.s, C["secondary_container"], tr, 4)
        fill_rr(self.s, C["primary"], (tr.x, tr.y, hx - tr.x, 8), 4)
        active = self.drag == key and self.down
        if active:
            fill_circle(self.s, C["primary"], (hx, ty), 22, 50)
        fill_circle(self.s, C["primary"], (hx, ty), 11 if active else 10)
        return new

    def chip(self, center, label, dot=None):
        f = font(16, True)
        img = f.render(label, True, C["on_surface_variant"])
        w = img.get_width() + (46 if dot else 28)
        r = pygame.Rect(0, 0, w, 32)
        r.center = center
        fill_rr(self.s, C["surface_container_high"], r, 8)
        fill_rr(self.s, C["outline_variant"], r, 8, 255, 1)
        x = r.x + 14
        if dot:
            pygame.draw.circle(self.s, dot, (x + 6, r.centery), 6)
            x += 18
        self.s.blit(img, (x, r.centery - img.get_height() // 2))
        return r

    def key(self, rect, label, kind="normal", icon=None, enabled=True):
        r = pygame.Rect(rect)
        bg = C["surface_container_highest"] if kind == "normal" else C["secondary_container"]
        fill_rr(self.s, bg, r, 10)
        self._layer(r, C["on_surface"], 10)
        fg = C["on_surface"] if enabled else C["outline"]
        if icon:
            glyph(self.s, icon, r.center, 24, fg)
        else:
            text(self.s, T.body_b, label, r.center, fg, "center")
        return enabled and self._clicked(r)

    def spinner(self, center, r=28):
        a0 = self.t * 5
        sweep = 1.0 + 3.6 * (0.5 + 0.5 * math.sin(self.t * 2.4))
        rect = pygame.Rect(0, 0, r * 2, r * 2)
        rect.center = center
        for k in range(5):
            pygame.draw.arc(self.s, C["primary"], rect, a0 + k * 0.01, a0 + sweep, 5)

    def dialog(self, rect, title=None):
        scrim(self.s, 150)
        r = pygame.Rect(rect)
        fill_rr(self.s, C["surface_container_high"], r, 28)
        if title:
            text(self.s, T.headline, title, (r.x + 28, r.y + 22))
        return r
