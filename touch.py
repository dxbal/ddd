"""
Controles de toque (multitoque de verdade, via eventos FINGER*):

  - joystick flutuante .... dedo na metade esquerda da tela
  - olhar ................. arrastar o dedo na metade direita
  - BATER / PULAR / DESLIZAR e PAUSA: botoes redondos no canto direito

No computador (sem tela de toque) o mouse funciona como um dedo, so pra testar.
"""
import math

import pygame

import m3
from m3 import C

W, H = 960, 540
CTL_SCALE = (0.85, 1.0, 1.2)
LOOK_GAIN = 1.35                 # quanto o arrastar gira em relacao ao mouse


class Touch:
    def __init__(self, view, ctl=1):
        self.view = view
        k = CTL_SCALE[min(2, max(0, ctl))]
        self.k = k
        self.R = 74 * k                       # raio do joystick
        rs, rj = int(58 * k), int(42 * k)
        swing = (W - 28 - rs, H - 28 - rs)
        jump = (swing[0] - rs - 22 - rj, H - 28 - rj)
        slide = (W - 28 - rj, swing[1] - rs - 22 - rj)
        self.btn = {"swing": (swing, rs), "jump": (jump, rj), "slide": (slide, rj), "pause": ((W - 44, 44), 26)}
        self.home = (150, H - 130)            # onde o joystick aparece "de dica"
        self.joy_zone = W * 0.45
        self.reset()

    def reset(self):
        self.fingers = {}                     # id -> dict(role, pos, origin, last)
        self.joy_id = None
        self.look_id = None
        self.edges = set()
        self.look_dx = 0.0
        self.held = set()

    # ------------------------------------------------------------ entrada
    def _point(self, e):
        """(id, fase, posicao logica) ou None. Mouse so conta se nao veio de um toque."""
        t = e.type
        if t in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            ph = {pygame.FINGERDOWN: "down", pygame.FINGERMOTION: "move", pygame.FINGERUP: "up"}[t]
            return ("f", e.finger_id), ph, self.view.from_norm(e.x, e.y)
        if getattr(e, "touch", False):
            return None
        if t == pygame.MOUSEBUTTONDOWN and e.button == 1:
            return ("m",), "down", self.view.to_logical(e.pos)
        if t == pygame.MOUSEMOTION and e.buttons[0]:
            return ("m",), "move", self.view.to_logical(e.pos)
        if t == pygame.MOUSEBUTTONUP and e.button == 1:
            return ("m",), "up", self.view.to_logical(e.pos)
        return None

    def feed(self, e):
        p = self._point(e)
        if p is None:
            return
        fid, phase, pos = p
        if phase == "down":
            self._down(fid, pos)
        elif phase == "move":
            self._move(fid, pos)
        else:
            self._up(fid)

    def _down(self, fid, pos):
        for name, (c, r) in self.btn.items():
            if math.hypot(pos[0] - c[0], pos[1] - c[1]) <= r * 1.25:
                self.fingers[fid] = dict(role=name)
                self.held.add(name)
                self.edges.add(name)
                return
        if pos[0] < self.joy_zone and self.joy_id is None:
            ox = min(max(pos[0], self.R + 12), self.joy_zone)
            oy = min(max(pos[1], 130 + 0), H - self.R - 12)
            self.fingers[fid] = dict(role="joy", origin=(ox, oy), pos=pos)
            self.joy_id = fid
        elif pos[0] >= self.joy_zone and self.look_id is None:
            self.fingers[fid] = dict(role="look", last=pos)
            self.look_id = fid

    def _move(self, fid, pos):
        f = self.fingers.get(fid)
        if not f:
            return
        if f["role"] == "joy":
            f["pos"] = pos
        elif f["role"] == "look":
            self.look_dx += (pos[0] - f["last"][0]) * LOOK_GAIN
            f["last"] = pos

    def _up(self, fid):
        f = self.fingers.pop(fid, None)
        if not f:
            return
        if f["role"] == "joy":
            self.joy_id = None
        elif f["role"] == "look":
            self.look_id = None
        else:
            self.held.discard(f["role"])

    # ------------------------------------------------------------ saida pro jogo
    def pop_edges(self):
        e, self.edges = self.edges, set()
        return e

    def pop_look(self):
        d, self.look_dx = self.look_dx, 0.0
        return d

    def analog(self):
        """(frente, lado) de -1 a 1, ou None se o joystick nao esta em uso."""
        if self.joy_id is None:
            return None
        f = self.fingers[self.joy_id]
        vx, vy = f["pos"][0] - f["origin"][0], f["pos"][1] - f["origin"][1]
        L = math.hypot(vx, vy)
        mag = min(1.0, L / self.R)
        if mag < 0.12:
            return (0.0, 0.0)
        mag = (mag - 0.12) / 0.88
        return (-vy / L * mag, vx / L * mag)

    # ------------------------------------------------------------ desenho
    def draw(self, surf, swing_ready, slide_ready, alive=True):
        # joystick
        if self.joy_id is not None:
            f = self.fingers[self.joy_id]
            ox, oy = f["origin"]
            vx, vy = f["pos"][0] - ox, f["pos"][1] - oy
            L = math.hypot(vx, vy)
            if L > self.R:
                vx, vy = vx / L * self.R, vy / L * self.R
            m3.fill_circle(surf, C["on_surface"], (int(ox), int(oy)), int(self.R), 38)
            m3.fill_circle(surf, C["on_surface"], (int(ox), int(oy)), int(self.R), 90, 3)
            m3.fill_circle(surf, C["primary"], (int(ox + vx), int(oy + vy)), int(self.R * 0.45), 210)
        else:
            m3.fill_circle(surf, C["on_surface"], self.home, int(self.R), 70, 3)
            m3.glyph(surf, "up", (self.home[0], self.home[1] - int(self.R * 0.45)), 22, (200, 200, 220))

        # botoes de acao
        for name, icon, ready in (("swing", "bat", swing_ready), ("jump", "up", 1.0), ("slide", "slide", slide_ready)):
            (c, r) = self.btn[name]
            c = (int(c[0]), int(c[1]))
            on = name in self.held
            ok = ready >= 1.0 and alive
            if name == "swing":
                bg, fg = (C["primary"], C["on_primary"]) if ok else (C["secondary_container"], C["on_secondary_container"])
            else:
                bg, fg = (C["secondary_container"], C["on_secondary_container"])
            m3.fill_circle(surf, bg, c, r + (3 if on else 0), 235 if on else 190 if ok else 130)
            m3.fill_circle(surf, (255, 255, 255), c, r + (3 if on else 0), 60, 2)
            if ready < 1.0:
                rect = pygame.Rect(0, 0, (r + 6) * 2, (r + 6) * 2)
                rect.center = c
                a0 = math.pi / 2
                a1 = a0 - 2 * math.pi * ready
                for w in range(4):
                    pygame.draw.arc(surf, C["primary"], rect.inflate(-w, -w), a1, a0, 4)
            m3.glyph(surf, icon, c, int(r * 1.0), fg)

        # pausa
        c, r = self.btn["pause"]
        m3.fill_circle(surf, C["secondary_container"], c, r, 170)
        m3.glyph(surf, "pause", c, int(r * 1.1), C["on_secondary_container"])
