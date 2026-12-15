"""
BANDEIRA 3D - Captura da bandeira pixel art (raycasting + sprites billboard)

VERSAO MOBILE (toque + Material 3). No PC o mouse faz o papel do dedo.
Controles de toque: joystick na esquerda, arrastar na direita pra olhar, botoes BATER/PULAR/DESLIZAR.

Controles de teclado (testes no PC)
  W A S D ........ andar          MOUSE / setas ... olhar
  ESPACO ......... pular          SHIFT ou C ..... deslizar
  CLIQUE ou F .... bastao (cooldown 0,5s, joga o inimigo longe)
  ESC ............ pausa

Online pelo Photon (partida rapida ou sala com codigo). Sem internet = bots.

Windows: dois cliques em JOGAR.bat
Outros:  pip install pygame-ce websocket-client   e depois   python main.py
Arquivos: main.py (jogo), menu.py (menus), net.py (online)
"""
import math
import random
import sys

# Android: o Python empacotado nao acha os certificados do sistema;
# sem isso a conexao online (wss) falha. No PC, sem certifi, nada muda.
try:
    import os
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("WEBSOCKET_CLIENT_CA_BUNDLE", certifi.where())
except ImportError:
    pass

import pygame

import m3
import menu
import net as netmod
import touch as touchmod

# ------------------------------------------------------------------ config
LW, LH, SC = 320, 180, 3            # render interno pequeno (pixel art) x escala
W, H = LW * SC, LH * SC
HOR = LH // 2
WIN_SCORE = 3
MATCH_TIME = 240.0
INTRO_T = 3.2
REND_T = 3.4
RESPAWN_T = 3.0
BAT_CD = 0.5
BAT_RANGE = 2.4
KB_DECAY = 3.0                      # quanto menor, mais longe voa (nao e infinito)
SLIDE_T = 0.8                       # duracao do deslize
SLIDE_CD = 1.2

QUALITY = [(192, 108), (256, 144), (320, 180)]     # baixa / media / alta (render interno)

TEAM_COLOR = {0: (235, 75, 75), 1: (65, 135, 250)}
TEAM_NAME = {0: "VERMELHO", 1: "AZUL"}
BOT_NAMES = ["Bento", "Luna", "Teco", "Mica", "Dudu", "Nina", "Zeca"]
CALLOUTS = ["BATEU FORTE!", "VOOOOU!", "OLHA ISSO, CARA!", "SENTOU A MADEIRA!", "QUE ISSO!"]

# skins (a camisa sempre leva a cor do time pra voce saber quem e inimigo)
LOOKS = [
    dict(name="Clássico", skin=(255, 214, 170), hair=(60, 40, 30), hat="cap", pants=(55, 65, 120)),
    dict(name="Ninja", skin=(255, 214, 170), hair=(30, 30, 40), hat="ninja", pants=(35, 35, 50)),
    dict(name="Pirata", skin=(224, 172, 120), hair=(60, 40, 30), hat="pirate", pants=(95, 62, 40)),
    dict(name="Robô", skin=(175, 185, 200), hair=(175, 185, 200), hat="robot", pants=(110, 115, 130)),
    dict(name="Cowboy", skin=(224, 172, 120), hair=(130, 85, 40), hat="cowboy", pants=(70, 90, 150)),
    dict(name="Mago", skin=(255, 214, 170), hair=(240, 240, 240), hat="wizard", pants=(95, 60, 145)),
    dict(name="Astronauta", skin=(120, 78, 50), hair=(35, 28, 25), hat="space", pants=(230, 230, 235)),
    dict(name="Gatinho", skin=(240, 170, 90), hair=(240, 170, 90), hat="cat", pants=(85, 85, 100)),
    dict(name="Rei", skin=(166, 110, 70), hair=(235, 205, 80), hat="crown", pants=(150, 40, 70)),
    dict(name="Zumbi", skin=(130, 190, 120), hair=(60, 70, 50), hat="zombie", pants=(70, 80, 60)),
]

# ------------------------------------------------------------------ mapa (aberto)
LEFT = [
    "####################",
    "#...................",
    "#...................",
    "#.....C.........P...",
    "#.....C.............",
    "#...................",
    "#...........CC......",
    "#...................",
    "#...P..........C....",
    "#...................",
    "#........P..........",
    "#...................",
    "#...................",
    "#........P..........",
    "#...................",
    "#...P..........C....",
    "#...................",
    "#...........CC......",
    "#...................",
    "#.....C.............",
    "#.....C.........P...",
    "#...................",
    "#...................",
    "####################",
]
GRID = []
for _r in LEFT:
    _r = (_r + "." * 20)[:20]
    GRID.append(_r + _r[::-1])
MW, MH = len(GRID[0]), len(GRID)
BASE = {0: (3.0, MH / 2), 1: (MW - 3.0, MH / 2)}


def tile(x, y):
    if x < 0 or y < 0 or x >= MW or y >= MH:
        return "#"
    return GRID[y][x]


def solid(x, y):
    return tile(x, y) != "."


def tex_key(mx, my):
    ch = tile(mx, my)
    if ch == "#":
        return "R" if mx < MW // 2 else "U"
    return ch


def cast(px, py, dx, dy):
    """DDA. Retorna (dist, lado, celula_x, celula_y, pos_na_parede 0..1)."""
    mx, my = int(math.floor(px)), int(math.floor(py))
    ddx = abs(1 / dx) if dx else 1e30
    ddy = abs(1 / dy) if dy else 1e30
    if dx < 0:
        sx, sdx = -1, (px - mx) * ddx
    else:
        sx, sdx = 1, (mx + 1 - px) * ddx
    if dy < 0:
        sy, sdy = -1, (py - my) * ddy
    else:
        sy, sdy = 1, (my + 1 - py) * ddy
    side = 0
    for _ in range(90):
        if sdx < sdy:
            sdx += ddx
            mx += sx
            side = 0
        else:
            sdy += ddy
            my += sy
            side = 1
        if solid(mx, my):
            break
    d = max((sdx - ddx) if side == 0 else (sdy - ddy), 0.001)
    wx = (py + d * dy) if side == 0 else (px + d * dx)
    wx -= math.floor(wx)
    if (side == 0 and dx > 0) or (side == 1 and dy < 0):
        wx = 1 - wx
    return d, side, mx, my, wx


def blocked(x, y, r=0.25):
    f = math.floor
    return solid(f(x - r), f(y - r)) or solid(f(x + r), f(y - r)) or solid(f(x - r), f(y + r)) or solid(f(x + r), f(y + r))


# ------------------------------------------------------------------ arte pixel
def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def make_tex(kind):
    rnd = random.Random(kind)
    s = pygame.Surface((16, 16))
    if kind in "RU":
        base = (200, 85, 70) if kind == "R" else (75, 120, 215)
        mortar = (240, 230, 210)
        s.fill(base)
        for y in range(16):
            if y % 4 == 3:
                pygame.draw.line(s, mortar, (0, y), (15, y))
            else:
                off = 0 if (y // 4) % 2 == 0 else 4
                for x in (off, off + 8):
                    s.set_at((x % 16, y), mortar)
        for _ in range(28):
            s.set_at((rnd.randint(0, 15), rnd.randint(0, 15)), shade(base, rnd.choice((0.85, 1.12))))
    elif kind == "C":
        s.fill((205, 150, 75))
        for y in (4, 8, 12):
            pygame.draw.line(s, (170, 115, 55), (0, y), (15, y))
        pygame.draw.rect(s, (120, 75, 30), (0, 0, 16, 16), 2)
        pygame.draw.line(s, (130, 85, 35), (2, 2), (13, 13))
        pygame.draw.line(s, (130, 85, 35), (13, 2), (2, 13))
    else:  # pilar de pedra
        s.fill((165, 170, 185))
        for y in (0, 5, 10, 15):
            pygame.draw.line(s, (110, 115, 130), (0, y), (15, y))
        for y in range(0, 16, 5):
            x = rnd.randint(2, 12)
            pygame.draw.line(s, (110, 115, 130), (x, y), (x, y + 5))
        for _ in range(14):
            s.set_at((rnd.randint(0, 15), rnd.randint(0, 15)), (110, 175, 90))
    return s


TEX = {}


def build_textures():
    for k in "RUCP":
        base = make_tex(k)
        TEX[k] = []
        for m in (1.0, 0.82, 0.66, 0.5):
            t = base.copy()
            t.fill((int(255 * m),) * 3, special_flags=pygame.BLEND_RGB_MULT)
            TEX[k].append([t.subsurface((c, 0, 1, 16)).copy() for c in range(16)])


def outline(s):
    out = pygame.Surface((s.get_width() + 2, s.get_height() + 2), pygame.SRCALPHA)
    try:
        sil = pygame.mask.from_surface(s).to_surface(setcolor=(25, 20, 35, 255), unsetcolor=(0, 0, 0, 0))
        for ox, oy in ((0, 1), (2, 1), (1, 0), (1, 2)):
            out.blit(sil, (ox, oy))
    except Exception:
        pass
    out.blit(s, (1, 1))
    return out


_cache = {}


def make_char(team, look, pose):
    """Desenha um personagem pixel art. Poses: idle0/1, walk0-3, jump, slide, swing0/1, hurt."""
    key = (team, look, pose)
    if key in _cache:
        return _cache[key]
    L = LOOKS[look]
    hat, sk, hr, pants = L["hat"], L["skin"], L["hair"], L["pants"]
    tc = TEAM_COLOR[team]
    dk, lt = shade(tc, 0.65), shade(tc, 1.25)
    s = pygame.Surface((14, 24), pygame.SRCALPHA)
    R = lambda col, r: pygame.draw.rect(s, col, r)
    shoe, wood, wood2, dark = (240, 240, 240), (170, 110, 55), (225, 175, 105), (30, 25, 40)

    if pose == "slide":
        Y = 9
        ty = 15
        R(pants, (1, 20, 5, 3)); R(shoe, (1, 22, 5, 2))
        R(pants, (8, 20, 5, 3)); R(shoe, (8, 22, 5, 2))
        R(tc, (3, ty, 8, 6)); R(lt, (3, ty, 8, 2))
        R(sk, (1, 16, 2, 3)); R(sk, (11, 16, 2, 3))
        R(wood, (0, 19, 14, 1))
    else:
        by = 1 if pose in ("idle1", "walk1", "walk3") else 0
        ll = 3 if pose == "walk0" else 4 if pose == "jump" else 0
        rl = 3 if pose == "walk2" else 4 if pose == "jump" else 0
        la = {"walk2": 1, "jump": 2, "hurt": 2}.get(pose, 0)
        ra = {"walk0": 1, "jump": 2, "hurt": 2, "swing0": 2, "swing1": 3}.get(pose, 0)
        Y = 2 + by
        ty = Y + 6
        ly = ty + 7
        lh = 24 - ly
        sp = 1 if pose == "hurt" else 0
        R(pants, (4 - sp, ly, 3, lh - ll)); R(shoe, (4 - sp, ly + lh - ll - 2, 3, 2))
        R(pants, (7 + sp, ly, 3, lh - rl)); R(shoe, (7 + sp, ly + lh - rl - 2, 3, 2))
        R(tc, (3, ty, 8, 7)); R(lt, (3, ty, 8, 2)); R(dk, (3, ty + 6, 8, 1))

        def arm(x, mode):
            if mode == 0:
                R(sk, (x, ty + 2, 2, 5)); R(tc, (x, ty, 2, 3))
            elif mode == 1:
                R(sk, (x, ty + 2, 2, 2)); R(tc, (x, ty, 2, 2))
            elif mode == 2:
                R(sk, (x, ty - 4, 2, 4)); R(tc, (x, ty - 1, 2, 3))
            else:
                R(sk, (x, ty + 1, 2, 3)); R(tc, (x, ty, 2, 2))
        arm(1, la)
        arm(11, ra)
        if pose == "swing0":
            R(wood, (11, max(0, ty - 8), 2, 5)); R(wood2, (11, max(0, ty - 8), 2, 2))
        elif pose == "swing1":
            R(wood, (0, ty + 2, 13, 2)); R(wood2, (0, ty + 2, 3, 2))
        elif pose in ("jump", "hurt"):
            R(wood, (12, max(0, ty - 9), 2, 5)); R(wood2, (12, max(0, ty - 9), 2, 2))
        else:
            R(wood, (12, ty - 3, 2, 10)); R(wood2, (12, ty - 4, 2, 3))

    # emblema no peito (muda por skin)
    cy = ty if pose != "slide" else 15
    if hat == "pirate":
        R((255, 255, 255), (3, cy + 2, 8, 1)); R((255, 255, 255), (3, cy + 4, 8, 1))
    elif hat == "robot":
        R((175, 185, 200), (5, cy + 2, 4, 3)); R((255, 220, 80), (6, cy + 3, 1, 1))
    elif hat == "cowboy":
        R((255, 220, 80), (6, cy + 2, 2, 2))
    elif hat == "wizard":
        R((255, 230, 90), (4, cy + 2, 1, 1)); R((255, 230, 90), (9, cy + 4, 1, 1)); R((255, 230, 90), (6, cy + 3, 1, 1))
    elif hat == "space":
        R((245, 245, 250), (5, cy + 2, 4, 3)); R((80, 160, 255), (6, cy + 3, 2, 1))
    elif hat == "cat":
        R((255, 235, 200), (5, cy + 2, 4, 4))
    elif hat == "crown":
        R((170, 30, 50), (2, cy, 1, 6)); R((170, 30, 50), (11, cy, 1, 6))
    elif hat == "ninja":
        R(dark, (3, cy + 4, 8, 1))
    elif hat == "zombie":
        R(dk, (4, cy + 2, 2, 1)); R(dk, (8, cy + 4, 2, 1))
    else:
        R((255, 255, 255), (6, cy + 2, 2, 2))

    # cabeca
    mouth_open = pose in ("hurt", "swing1")
    R(sk, (4, Y, 6, 6))
    if hat not in ("ninja", "robot", "cat"):
        R(hr, (4, Y, 6, 2)); R(hr, (4, Y + 2, 1, 2)); R(hr, (9, Y + 2, 1, 2))
    if hat == "zombie":
        R((255, 255, 255), (5, Y + 2, 2, 2)); R((200, 40, 40), (6, Y + 3, 1, 1)); R(dark, (8, Y + 3, 1, 1))
        R((60, 40, 40), (5, Y + 5, 4, 1))
    elif hat == "robot":
        R((100, 110, 125), (4, Y + 5, 6, 1)); R((60, 220, 255), (5, Y + 2, 4, 2))
        R((130, 140, 150), (7, Y - 1, 1, 1)); R((255, 70, 70), (7, Y - 2, 1, 1))
    elif hat == "ninja":
        R((35, 35, 50), (4, Y, 6, 2)); R((35, 35, 50), (4, Y + 4, 6, 2))
        R((255, 255, 255), (5, Y + 3, 1, 1)); R((255, 255, 255), (8, Y + 3, 1, 1))
        R(tc, (4, Y + 1, 6, 1)); R(tc, (10, Y + 1, 2, 1)); R(tc, (11, Y + 2, 1, 1))
    else:
        R(dark, (5, Y + 3, 1, 1)); R(dark, (8, Y + 3, 1, 1))
        if mouth_open:
            R((90, 25, 35), (6, Y + 4, 2, 2))
        elif hat != "cat":
            R((190, 90, 90), (6, Y + 5, 2, 1))

    if hat == "cap":
        R(tc, (3, Y, 8, 2)); R(dk, (4, Y + 2, 6, 1))
    elif hat == "pirate":
        R(dark, (3, Y - 1, 8, 2)); R(dark, (4, Y - 2, 6, 1)); R((255, 255, 255), (6, Y - 1, 2, 1))
        R(dark, (8, Y + 2, 2, 2))
    elif hat == "cowboy":
        R((120, 75, 35), (2, Y, 10, 1)); R((120, 75, 35), (4, Y - 2, 6, 3)); R((200, 50, 50), (4, Y, 6, 1))
    elif hat == "wizard":
        p = (120, 70, 190)
        R(p, (3, Y, 8, 1)); R(p, (4, Y - 1, 6, 1)); R(p, (5, Y - 2, 4, 1))
        R((255, 230, 90), (7, Y - 1, 1, 1))
        R((245, 245, 245), (5, Y + 4, 4, 2))
    elif hat == "space":
        pygame.draw.rect(s, (240, 245, 255), (3, Y - 1, 8, 8), 1)
        R((255, 255, 255), (4, Y, 2, 1))
    elif hat == "cat":
        R(sk, (4, Y - 1, 2, 2)); R(sk, (8, Y - 1, 2, 2))
        R((255, 150, 170), (5, Y, 1, 1)); R((255, 150, 170), (8, Y, 1, 1))
        R((255, 255, 255), (2, Y + 4, 2, 1)); R((255, 255, 255), (10, Y + 4, 2, 1))
        R((255, 120, 150), (7, Y + 4, 1, 1)); R((60, 200, 90), (5, Y + 3, 1, 1)); R((60, 200, 90), (8, Y + 3, 1, 1))
        R(dark, (5, Y + 3, 0, 0))
    elif hat == "crown":
        g = (255, 215, 60)
        R(g, (4, Y - 1, 6, 1)); R(g, (4, Y - 2, 1, 1)); R(g, (7, Y - 2, 1, 1)); R(g, (9, Y - 2, 1, 1))

    img = outline(s)
    _cache[key] = img
    return img


def make_flag(team, frame):
    key = ("flag", team, frame)
    if key in _cache:
        return _cache[key]
    tc = TEAM_COLOR[team]
    s = pygame.Surface((14, 22), pygame.SRCALPHA)
    pygame.draw.rect(s, (225, 225, 225), (2, 0, 2, 22))
    pygame.draw.rect(s, (255, 220, 80), (1, 0, 4, 2))
    wob = (0, 1, 0)[frame % 3]
    pts = [(4, 2), (13, 3 + wob), (10, 6 - wob), (13, 9 + wob), (4, 10)]
    pygame.draw.polygon(s, tc, pts)
    pygame.draw.rect(s, (255, 255, 255), (6, 5, 2, 2))
    img = outline(s)
    _cache[key] = img
    return img


def make_sky():
    sw = int(LW * 360 / 66)
    s = pygame.Surface((sw, HOR))
    for y in range(HOR):
        t = y / HOR
        s.fill((int(70 + 110 * t), int(150 + 75 * t), 255), (0, y, sw, 1))
    pygame.draw.circle(s, (255, 235, 140), (int(sw * 0.2), 30), 15)
    pygame.draw.circle(s, (255, 250, 205), (int(sw * 0.2), 30), 10)
    rnd = random.Random(7)
    for _ in range(16):
        cx, cy, w = rnd.randint(0, sw - 60), rnd.randint(6, HOR - 34), rnd.randint(26, 52)
        pygame.draw.rect(s, (255, 255, 255), (cx, cy + 4, w, 7))
        pygame.draw.rect(s, (255, 255, 255), (cx + w // 5, cy, w // 2, 6))
        pygame.draw.rect(s, (215, 230, 250), (cx, cy + 9, w, 2))
    for x in range(sw):
        h1 = 16 + 8 * math.sin(2 * math.pi * 6 * x / sw) + 5 * math.sin(2 * math.pi * 17 * x / sw + 1)
        h2 = 7 + 5 * math.sin(2 * math.pi * 9 * x / sw + 2) + 3 * math.sin(2 * math.pi * 25 * x / sw)
        pygame.draw.line(s, (110, 190, 150), (x, HOR - int(h1)), (x, HOR))
        pygame.draw.line(s, (80, 165, 95), (x, HOR - int(h2)), (x, HOR))
    return s


# ------------------------------------------------------------------ entidades
class Actor:
    def __init__(self, team, idx, name, look, owner=0):
        self.team, self.idx, self.name, self.look = team, idx, name, look
        self.owner = owner              # numero do jogador no Photon (0 = bot)
        self.epoch = 0                  # sobe a cada renascimento (sincroniza online)
        self.think = 0.0
        self.wander = 0.0
        self.anim = 0.0
        self.moving = False
        self.land_t = 0.0
        self.dust_t = 0.0
        self.spawn(1)

    def spawn(self, n):
        bx, by = BASE[self.team]
        off = (self.idx - (n - 1) / 2) * 1.5
        self.x = bx + (1.3 if self.team == 0 else -1.3)
        self.y = by + off
        self.hp = 100
        self.has_flag = False
        self.dead_t = 0.0
        self.epoch += 1
        self.reset_motion(self.x, self.y, 0.0 if self.team == 0 else math.pi)

    def reset_motion(self, x, y, ang):
        self.x, self.y, self.a = x, y, ang
        self.tx, self.ty, self.tz, self.ta = x, y, 0.0, ang     # alvo de quem vem da rede
        self.z = self.vz = 0.0
        self.kvx = self.kvy = 0.0
        self.cool = self.swing_t = self.stun = 0.0
        self.slide_t = self.slide_cd = 0.0
        self.sdx = self.sdy = 0.0
        self.moving = False

    def move(self, dx, dy):
        hit = False
        if not blocked(self.x + dx, self.y):
            self.x += dx
        elif dx:
            hit = True
        if not blocked(self.x, self.y + dy):
            self.y += dy
        elif dy:
            hit = True
        return hit


def pose_of(a, t):
    if a.slide_t > 0:
        return "slide"
    if a.stun > 0 and abs(a.kvx) + abs(a.kvy) > 2:
        return "hurt"
    if a.swing_t > 0:
        return "swing0" if a.swing_t > 0.14 else "swing1"
    if a.z > 0.02:
        return "jump"
    if a.moving:
        return "walk%d" % (int(a.anim * 9) % 4)
    return "idle%d" % (int(t * 2.5 + a.idx) % 2)


def slide_k(a):
    """0..1: intensidade visual do deslize (sobe rapido, desce suave)."""
    if a.slide_t <= 0:
        return 0.0
    return max(0.0, min(1.0, a.slide_t / 0.15, (SLIDE_T - a.slide_t) / 0.08 + 0.05))


class Flag:
    def __init__(self, team):
        self.team = team
        self.reset()

    def reset(self):
        self.x, self.y = BASE[self.team]
        self.carrier = None
        self.at_home = True
        self.drop_t = 0.0


def make_roster(n, humans):
    """
    humans = [(numero, nome, skin)]. Devolve 2n vagas [dono, nome, skin]:
    as primeiras n sao do time vermelho, as outras n do azul. Bots completam.
    """
    roster = [None] * (n * 2)
    for i, (owner, name, look) in enumerate(humans[:n * 2]):
        roster[(i % 2) * n + i // 2] = [owner, name, look % len(LOOKS)]
    used = {look for _, _, look in humans}
    pool = [i for i in range(len(LOOKS)) if i not in used] or list(range(len(LOOKS)))
    random.shuffle(pool)
    names = BOT_NAMES[:]
    random.shuffle(names)
    for k in range(n * 2):
        if roster[k] is None:
            roster[k] = [0, names[k % len(names)], pool[k % len(pool)]]
    return roster


class Game:
    def __init__(self, n, net, roster, my_slot, cfg):
        self.n, self.net, self.cfg = n, net, cfg
        self.actors = [Actor(k // n, k % n, name, look % len(LOOKS), owner)
                       for k, (owner, name, look) in enumerate(roster)]
        for a in self.actors:
            a.spawn(n)
        self.me = self.actors[my_slot]
        self.is_host = net.is_host
        self.fx_out = []                # efeitos que o anfitriao manda pros outros
        self.swing_out = None           # bastonada que o cliente manda pro anfitriao
        self.net_error = None
        self.flags = [Flag(0), Flag(1)]
        self.score = [0, 0]
        self.time_left = MATCH_TIME
        self.sudden = False
        self.winner = None
        self.t = 0.0
        self.feed = []
        self.parts = []
        self.callout = None
        self.my_killer = None
        self.pop = None
        self.shake = self.flash = 0.0
        self.scorer = None
        self.note = ""
        self.start_round()

    # ---------------------------------------------------------- online
    def roster(self):
        return [[a.owner, a.name, a.look] for a in self.actors]

    def actor_of(self, owner):
        return next((a for a in self.actors if owner and a.owner == owner), None)

    def set_slot(self, i, owner, name, look):
        a = self.actors[i]
        a.owner, a.name, a.look = owner, name, int(look) % len(LOOKS)

    def add_player(self, owner, name, look):
        """Anfitriao: alguem entrou com a partida rolando, assume o lugar de um bot."""
        bots = [a for a in self.actors if not a.owner]
        if not bots or self.actor_of(owner):
            return None
        humans = [sum(1 for a in self.actors if a.owner and a.team == t) for t in (0, 1)]
        a = min(bots, key=lambda b: humans[b.team])
        self.drop_flag(a)
        self.set_slot(self.actors.index(a), owner, name, look)
        a.spawn(self.n)
        return self.actors.index(a)

    def drop_player(self, owner):
        """Anfitriao: quem saiu vira bot."""
        a = self.actor_of(owner)
        if not a:
            return
        taken = {b.name for b in self.actors}
        name = next((x for x in BOT_NAMES if x not in taken), a.name)
        i = self.actors.index(a)
        a.think = 0.0
        self.emit("slot", i, 0, name, a.look)

    def become_host(self):
        self.is_host = True
        self.fx_out.clear()

    def emit(self, kind, *args):
        self.apply_fx(kind, *args)
        if self.is_host:
            self.fx_out.append([kind, *args])

    def apply_fx(self, kind, *args):
        """Efeitos visuais/sonoros de algo que o anfitriao decidiu."""
        A = self.actors
        if kind == "slot":
            self.set_slot(int(args[0]), int(args[1]), str(args[2])[:12], args[3])
        elif kind == "hit":
            e, k = A[int(args[0])], A[int(args[1])]
            e.kvx, e.kvy, alive = float(args[2]), float(args[3]), args[4]
            e.vz, e.stun = max(e.vz, 2.6), 0.35
            e.slide_t = 0.0
            self.burst(e.x, e.y, 0.5, ((255, 240, 120), (255, 255, 255), (255, 170, 60)), 14, 3.5, 3.0, 0.5, 0.08)
            if e is self.me:
                self.shake, self.flash = 0.35, 0.3
            if k is self.me and alive:
                self.callout = (random.choice(CALLOUTS), self.t)
        elif kind == "kill":
            e, killer = A[int(args[0])], A[int(args[1])]
            self.burst(e.x, e.y, 0.5, (TEAM_COLOR[e.team], (255, 255, 255), (255, 220, 90)), 30, 4.0, 4.5, 1.0, 0.09, 8)
            self.feed.append({"k": killer.name, "v": e.name, "kt": killer.team, "vt": e.team, "t": self.t})
            if e is self.me:
                self.my_killer = killer
            if killer is self.me:
                self.popup("DERRUBOU!", e.name, 1.2, TEAM_COLOR[killer.team])
        elif kind == "take":
            a = A[int(args[0])]
            enemy = 1 - a.team
            self.burst(a.x, a.y, 0.6, ((255, 230, 90), (255, 255, 255)), 14, 2.5, 3, 0.6, 0.06)
            self.popup("BANDEIRA ROUBADA!", f"{a.name} pegou a bandeira {TEAM_NAME[enemy].lower()}", 1.6, TEAM_COLOR[a.team])
        elif kind == "return":
            self.popup("BANDEIRA DEVOLVIDA", "", 1.2, TEAM_COLOR[A[int(args[0])].team])
        elif kind == "score":
            a = A[int(args[0])]
            self.scorer = a
            self.burst(a.x, a.y, 0.8, (TEAM_COLOR[a.team], (255, 230, 90), (255, 255, 255)), 90, 5.0, 7.0, 1.8, 0.08, 7)
        elif kind == "go":
            self.popup("VAI!", "", 0.8, (255, 230, 90))
        elif kind == "sudden":
            self.popup("MORTE SÚBITA!", "o próximo ponto vence", 2.4, (255, 120, 90))

    # ---------------------------------------------------------- particulas
    def add_part(self, x, y, z, vx, vy, vz, life, col, size, grav=8.0):
        self.parts.append([x, y, z, vx, vy, vz, life, life, col, size, grav])

    def burst(self, x, y, z, cols, n, speed=3.0, up=3.0, life=0.7, size=0.07, grav=9.0):
        for _ in range(n):
            ang = random.random() * 6.283
            sp = random.uniform(0.3, 1.0) * speed
            self.add_part(x, y, z, math.cos(ang) * sp, math.sin(ang) * sp, random.uniform(0.2, 1.0) * up,
                          life * random.uniform(0.6, 1.1), random.choice(cols), size * random.uniform(0.7, 1.3), grav)

    def dust(self, a, n=1, big=False):
        for _ in range(n):
            c = random.choice(((230, 212, 170), (245, 235, 205), (210, 190, 150)))
            self.add_part(a.x + random.uniform(-0.15, 0.15), a.y + random.uniform(-0.15, 0.15), 0.03,
                          random.uniform(-0.5, 0.5), random.uniform(-0.5, 0.5), random.uniform(0.3, 1.2) * (1.6 if big else 1),
                          random.uniform(0.3, 0.55), c, 0.11 if big else 0.07, 2.5)

    # ---------------------------------------------------------- fluxo de rodada
    def round_no(self):
        return sum(self.score) + 1

    def is_final(self):
        return max(self.score) >= WIN_SCORE - 1

    def start_round(self):
        for a in self.actors:
            a.spawn(self.n)
        for f in self.flags:
            f.reset()
        self.state, self.timer = "intro", INTRO_T
        self.my_killer = None

    def popup(self, text, sub="", t=1.6, col=(255, 255, 255)):
        self.pop = [text, sub, t, t, col]

    # ---------------------------------------------------------- combate
    def swing(self, a):
        if a.cool > 0 or a.dead_t > 0 or a.stun > 0.15 or a.slide_t > 0:
            return
        a.cool, a.swing_t = BAT_CD, 0.28
        if not self.is_host:            # so mostra a animacao; o anfitriao decide o acerto
            self.swing_out = [a.epoch, round(a.x, 2), round(a.y, 2), round(a.z, 2), round(a.a, 3)]
            return
        for e in self.actors:
            if e.team == a.team or e.dead_t > 0:
                continue
            dx, dy = e.x - a.x, e.y - a.y
            d = math.hypot(dx, dy)
            if d > BAT_RANGE or d < 1e-3:
                continue
            diff = (math.atan2(dy, dx) - a.a + math.pi) % (2 * math.pi) - math.pi
            if abs(diff) > 0.8 or abs(e.z - a.z) > 0.7:
                continue
            if cast(a.x, a.y, dx / d, dy / d)[0] < d - 0.1:
                continue
            e.hp -= 25
            ux, uy = dx / d, dy / d
            sp = 12.0 + (100 - max(e.hp, 0)) / 100 * 6.0     # quanto mais machucado, mais longe
            self.emit("hit", self.actors.index(e), self.actors.index(a),
                      round(ux * sp, 2), round(uy * sp, 2), e.hp > 0)
            if e.hp <= 0:
                self.kill(e, a)

    def remote_swing(self, a, x, y, z, ang):
        """Anfitriao: bastonada pedida por um jogador online."""
        if self.state != "play" or a.dead_t > 0 or a.cool > 0.15:   # folga pro atraso da rede
            return
        if math.hypot(x - a.x, y - a.y) < 3:
            a.x, a.y, a.z, a.a = x, y, z, ang
        a.cool = a.slide_t = a.stun = 0.0
        self.swing(a)

    def drop_flag(self, a):
        if a.has_flag:
            a.has_flag = False
            f = self.flags[1 - a.team]
            f.carrier, f.x, f.y, f.at_home, f.drop_t = None, a.x, a.y, False, 0.0

    def kill(self, e, killer):
        e.dead_t, e.hp = RESPAWN_T, 0
        e.kvx = e.kvy = 0.0
        self.drop_flag(e)
        self.emit("kill", self.actors.index(e), self.actors.index(killer))

    # ---------------------------------------------------------- bandeiras
    def update_flags(self, a):
        enemy, mine = self.flags[1 - a.team], self.flags[a.team]
        i = self.actors.index(a)
        if not a.has_flag and enemy.carrier is None and math.hypot(a.x - enemy.x, a.y - enemy.y) < 0.9:
            enemy.carrier, a.has_flag, enemy.at_home = a, True, False
            self.emit("take", i)
        if not mine.at_home and mine.carrier is None and math.hypot(a.x - mine.x, a.y - mine.y) < 0.9:
            mine.reset()
            self.emit("return", i)
        bx, by = BASE[a.team]
        if a.has_flag and mine.at_home and math.hypot(a.x - bx, a.y - by) < 1.5:
            self.score[a.team] += 1
            self.emit("score", i)
            if self.score[a.team] >= WIN_SCORE or self.sudden:
                self.winner = a.team
            self.state, self.timer = "rend", REND_T

    # ---------------------------------------------------------- fisica
    def do_jump(self, a):
        if a.z == 0 and a.stun <= 0:
            a.vz = 3.3
            self.dust(a, 5)

    def step_actor(self, a, dt, wx, wy):
        if a.stun > 0:
            wx = wy = 0.0
        sliding = a.slide_t > 0
        if sliding:
            k = a.slide_t / SLIDE_T
            sp = 2.0 + 10.5 * (k ** 0.6)
            wx, wy = a.sdx * sp, a.sdy * sp
            self.dust(a, 2)
        a.moving = (wx * wx + wy * wy) > 0.5
        if a.moving:
            a.anim += dt
            if not sliding and a.z == 0:
                a.dust_t -= dt
                if a.dust_t <= 0:
                    a.dust_t = 0.17
                    self.dust(a, 1)
        hit = a.move((wx + a.kvx) * dt, (wy + a.kvy) * dt)
        if hit:
            a.kvx *= 0.3
            a.kvy *= 0.3
        k = math.exp(-KB_DECAY * dt)
        a.kvx *= k
        a.kvy *= k
        was_air, pvz = a.z > 0, a.vz
        a.z += a.vz * dt
        a.vz -= 14 * dt
        if a.z <= 0:
            a.z = a.vz = 0.0
            if was_air and pvz < -1.5:
                a.land_t = 0.18
                self.dust(a, 6, True)

    def start_slide(self, a, wx, wy):
        if a.slide_cd > 0 or a.z > 0 or a.slide_t > 0 or a.stun > 0:
            return
        n = math.hypot(wx, wy)
        a.sdx, a.sdy = (wx / n, wy / n) if n > 0.01 else (math.cos(a.a), math.sin(a.a))
        a.slide_t, a.slide_cd = SLIDE_T, SLIDE_CD
        self.dust(a, 10, True)

    def control_me(self, keys, mrel, dt, jump, slide, swing):
        a = self.me
        a.a += mrel * 0.0032 * self.cfg["sens"] + ((1 if keys[pygame.K_RIGHT] else 0) - (1 if keys[pygame.K_LEFT] else 0)) * 2.4 * dt
        fx, fy = math.cos(a.a), math.sin(a.a)
        an = getattr(keys, "analog", None)
        if an is not None:                       # joystick de toque (analogico)
            mv, st = an
            gain = min(1.0, math.hypot(mv, st))
        else:
            mv = (1 if keys[pygame.K_w] or keys[pygame.K_UP] else 0) - (1 if keys[pygame.K_s] or keys[pygame.K_DOWN] else 0)
            st = (1 if keys[pygame.K_d] else 0) - (1 if keys[pygame.K_a] else 0)
            gain = 1.0
        wx, wy = fx * mv - fy * st, fy * mv + fx * st
        n = math.hypot(wx, wy)
        if n > 0:
            wx, wy = wx / n * 3.4 * gain, wy / n * 3.4 * gain
        if slide:
            self.start_slide(a, wx, wy)
        if jump:
            self.do_jump(a)
        self.step_actor(a, dt, wx, wy)
        if swing:
            self.swing(a)

    def bot_think(self, b, dt):
        ef, mf = self.flags[1 - b.team], self.flags[b.team]
        tx, ty = ef.x, ef.y
        if b.has_flag:
            tx, ty = BASE[b.team]
        elif mf.carrier is not None:
            tx, ty = mf.carrier.x, mf.carrier.y
        elif not mf.at_home and b.idx % 2 == 1:
            tx, ty = mf.x, mf.y
        elif ef.carrier is not None and ef.carrier.team == b.team:
            tx, ty = BASE[b.team][0] + (3 if b.team == 0 else -3), BASE[b.team][1] + (b.idx - 1) * 2
        near, nd = None, 99.0
        for e in self.actors:
            if e.team != b.team and e.dead_t <= 0:
                d = math.hypot(e.x - b.x, e.y - b.y)
                if d < nd:
                    near, nd = e, d
        if near:
            if not b.has_flag and (nd < 5 or mf.carrier is not None):
                tx, ty = (near.x, near.y) if nd < 5 else (tx, ty)
            diff = (math.atan2(near.y - b.y, near.x - b.x) - b.a + math.pi) % (2 * math.pi) - math.pi
            if nd < 2.0 and abs(diff) < 0.5 and random.random() < dt * 5:
                self.swing(b)
        want = math.atan2(ty - b.y, tx - b.x)
        ahead = cast(b.x, b.y, math.cos(b.a), math.sin(b.a))[0]
        b.think -= dt
        if ahead < 1.1 and b.think <= 0:
            b.wander, b.think = random.choice((-1.3, 1.3)), 0.7
        if b.think > 0:
            want = b.a + b.wander
        diff = (want - b.a + math.pi) % (2 * math.pi) - math.pi
        b.a += max(-3.2 * dt, min(3.2 * dt, diff))
        wx, wy = math.cos(b.a) * 3.0, math.sin(b.a) * 3.0
        if random.random() < dt * 0.12:
            self.do_jump(b)
        if (b.has_flag and random.random() < dt * 0.35) or random.random() < dt * 0.06:
            self.start_slide(b, wx, wy)
        self.step_actor(b, dt, wx, wy)

    # ---------------------------------------------------------- update
    def follow_remote(self, a, dt):
        """Suaviza o movimento de quem e controlado em outro aparelho."""
        if math.hypot(a.tx - a.x, a.ty - a.y) > 4:
            a.x, a.y = a.tx, a.ty
        k = min(1.0, dt * 14)
        a.x += (a.tx - a.x) * k
        a.y += (a.ty - a.y) * k
        a.a += ((a.ta - a.a + math.pi) % (2 * math.pi) - math.pi) * k
        was_air = a.z > 0.05
        a.z += (a.tz - a.z) * min(1.0, dt * 20)
        if was_air and a.z <= 0.05:
            a.z, a.land_t = 0.0, 0.18
            self.dust(a, 6, True)
        decay = math.exp(-KB_DECAY * dt)
        a.kvx *= decay
        a.kvy *= decay
        if a.moving:
            a.anim += dt
            a.dust_t -= dt
            if a.dust_t <= 0 and a.z == 0:
                a.dust_t = 0.17
                self.dust(a, 1)
        if a.slide_t > 0:
            self.dust(a, 2)

    def update(self, dt, keys, mrel, jump, slide, swing):
        self.t += dt
        self.shake = max(0, self.shake - dt)
        self.flash = max(0, self.flash - dt)
        for a in self.actors:
            a.cool = max(0, a.cool - dt)
            a.swing_t = max(0, a.swing_t - dt)
            a.stun = max(0, a.stun - dt)
            a.slide_t = max(0, a.slide_t - dt)
            a.slide_cd = max(0, a.slide_cd - dt)
            a.land_t = max(0, a.land_t - dt)
        # particulas
        for p in self.parts:
            p[0] += p[3] * dt
            p[1] += p[4] * dt
            p[5] -= p[10] * dt
            p[2] += p[5] * dt
            if p[2] < 0:
                p[2], p[5] = 0.0, 0.0
                p[3] *= 0.85
                p[4] *= 0.85
            p[6] -= dt
        self.parts = [p for p in self.parts if p[6] > 0][-450:]
        self.feed = [f for f in self.feed if self.t - f["t"] < 5.5]
        if self.pop:
            self.pop[2] -= dt
            if self.pop[2] <= 0:
                self.pop = None
        if self.state == "rend" and self.scorer and random.random() < 0.7:     # chuva de confete
            self.burst(self.scorer.x + random.uniform(-2, 2), self.scorer.y + random.uniform(-2, 2), 1.2,
                       (TEAM_COLOR[self.scorer.team], (255, 230, 90), (255, 255, 255)), 3, 0.8, 0.5, 1.4, 0.07, 2.0)
        if self.state != "done":
            if self.is_host:
                self.update_host(dt, keys, mrel, jump, slide, swing)
            else:
                self.update_client(dt, keys, mrel, jump, slide, swing)
        self.net.tick(self, dt)

    def update_client(self, dt, keys, mrel, jump, slide, swing):
        """Online sem ser anfitriao: move so o proprio boneco."""
        if self.state == "intro":
            self.me.a += mrel * 0.0032 * self.cfg["sens"]
            self.timer = max(0, self.timer - dt)
        elif self.state == "rend":
            self.timer = max(0, self.timer - dt)
        else:
            if not self.sudden:
                self.time_left = max(0, self.time_left - dt)
            if self.me.dead_t <= 0:
                self.control_me(keys, mrel, dt, jump, slide, swing)
            else:
                self.me.dead_t = max(0.01, self.me.dead_t - dt)    # quem revive e o anfitriao
        for a in self.actors:
            if a is not self.me:
                self.follow_remote(a, dt)
        for f in self.flags:
            if f.carrier:
                f.x, f.y = f.carrier.x, f.carrier.y

    def update_host(self, dt, keys, mrel, jump, slide, swing):
        """Offline ou anfitriao: roda as regras do jogo."""
        for a in self.actors:
            if a.owner and a is not self.me:
                self.follow_remote(a, dt)
        if self.state == "intro":
            self.me.a += mrel * 0.0032 * self.cfg["sens"]
            self.timer -= dt
            if self.timer <= 0:
                self.state = "play"
                self.emit("go")
            return
        if self.state == "rend":
            self.timer -= dt
            if self.timer <= 0:
                if self.winner is not None:
                    self.state = "done"
                else:
                    self.start_round()
            return
        # ---- jogando
        if not self.sudden:
            self.time_left -= dt
            if self.time_left <= 0:
                self.time_left = 0
                if self.score[0] != self.score[1]:
                    self.winner = 0 if self.score[0] > self.score[1] else 1
                    self.state, self.timer = "done", 0
                    return
                self.sudden = True
                self.emit("sudden")
        for a in self.actors:
            if a.dead_t > 0:
                a.dead_t -= dt
                if a.dead_t <= 0:
                    a.spawn(self.n)
                continue
            if a is self.me:
                self.control_me(keys, mrel, dt, jump, slide, swing)
            elif not a.owner:
                self.bot_think(a, dt)
            self.update_flags(a)
            if self.state == "rend":
                break
        for f in self.flags:
            if f.carrier:
                f.x, f.y = f.carrier.x, f.carrier.y
            elif not f.at_home:
                f.drop_t += dt
                if f.drop_t > 10:
                    f.reset()


# ------------------------------------------------------------------ render
SKY = None
FOG = (185, 225, 230)
G1, G2 = (96, 190, 72), (82, 172, 62)


def cam_height(g):
    a = g.me
    if a.dead_t > 0:
        return 0.2
    h = 0.5 + a.z - 0.3 * slide_k(a)
    if a.moving and a.z == 0 and a.slide_t <= 0:
        h += 0.022 * math.sin(a.anim * 13)             # balanco ao correr
    h -= 0.09 * (a.land_t / 0.18)                      # impacto ao cair
    return h


def render(surf, g):
    cam = g.me
    ch = cam_height(g)
    off = int((cam.a % (2 * math.pi)) / (2 * math.pi) * SKY.get_width())
    for k in (-1, 0, 1):
        surf.blit(SKY, (LW // 2 - off + k * SKY.get_width(), 0))
    for y in range(HOR, LH):
        d = ch * LH / (y - HOR + 0.6)
        base = G1 if int(d * 0.9) & 1 else G2
        t = min(1.0, d / 26)
        col = (int(base[0] + (FOG[0] - base[0]) * t), int(base[1] + (FOG[1] - base[1]) * t), int(base[2] + (FOG[2] - base[2]) * t))
        surf.fill(col, (0, y, LW, 1))
    base_pf = math.tan(math.radians(g.cfg["fov"]) / 2)
    pf = base_pf + 0.22 * slide_k(cam)                 # "FOV" aumenta no deslize = sensacao de velocidade
    dx, dy = math.cos(cam.a), math.sin(cam.a)
    px, py = -dy * pf, dx * pf
    zbuf = [1e9] * LW
    for i in range(LW):
        cx = 2 * i / LW - 1
        rdx, rdy = dx + px * cx, dy + py * cx
        d, side, mx, my, wx = cast(cam.x, cam.y, rdx, rdy)
        zbuf[i] = d
        sh = 0 if d < 5 else 1 if d < 10 else 2 if d < 16 else 3
        if side:
            sh = min(3, sh + 1)
        hh = LH / d
        top = int(HOR - (1 - ch) * hh)
        hgt = max(1, int(HOR + ch * hh) - top)
        col = TEX[tex_key(mx, my)][sh][min(15, int(wx * 16))]
        surf.blit(pygame.transform.scale(col, (1, hgt)), (i, top))
    items = []
    for a in g.actors:
        if a is cam or a.dead_t > 0:
            continue
        sxs, sys_ = 1.0, 1.0
        if a.land_t > 0:
            sxs, sys_ = 1 + 0.18 * a.land_t / 0.18, 1 - 0.15 * a.land_t / 0.18
        elif a.z > 0.05:
            sxs, sys_ = 0.92, 1.08
        items.append((a.x, a.y, make_char(a.team, a.look, pose_of(a, g.t)), 0.85, a.z, a, sxs, sys_))
    fr = int(g.t * 4) % 3
    for f in g.flags:
        if f.carrier is None:
            items.append((f.x, f.y, make_flag(f.team, fr), 1.0, 0.0, None, 1.0, 1.0))
        elif f.carrier is not cam:
            items.append((f.x, f.y, make_flag(f.team, fr), 0.5, f.carrier.z + 0.8, None, 1.0, 1.0))
    items.sort(key=lambda s: -((s[0] - cam.x) ** 2 + (s[1] - cam.y) ** 2))
    inv = 1.0 / (px * dy - dx * py)
    tags = []
    for sx, sy, img, sh_w, zb, owner, sxs, sys_ in items:
        rx, ry = sx - cam.x, sy - cam.y
        tx = inv * (dy * rx - dx * ry)
        ty = inv * (-py * rx + px * ry)
        if ty < 0.25:
            continue
        hpx = int(sh_w * LH / ty * sys_)
        if hpx < 2 or hpx > LH * 4:
            continue
        wpx = max(1, int(hpx / sys_ * img.get_width() / img.get_height() * sxs))
        bottom = HOR + (ch - zb) * LH / ty
        top = int(bottom - hpx)
        scr_x = int(LW / 2 * (1 + tx / ty))
        sc = pygame.transform.scale(img, (wpx, hpx))
        x0 = scr_x - wpx // 2
        x, xe = max(0, x0), min(LW, x0 + wpx)
        while x < xe:
            if zbuf[x] > ty:
                s0 = x
                while x < xe and zbuf[x] > ty:
                    x += 1
                surf.blit(sc, (s0, top), (s0 - x0, 0, x - s0, hpx))
            else:
                x += 1
        if g.cfg["names"] and owner is not None and zbuf[max(0, min(LW - 1, scr_x))] > ty and ty < 16:
            tags.append((owner.name, scr_x * SC, top * SC - 6, owner.team))
    # particulas (poeira, faiscas, confete)
    for p in g.parts:
        rx, ry = p[0] - cam.x, p[1] - cam.y
        tx = inv * (dy * rx - dx * ry)
        ty = inv * (-py * rx + px * ry)
        if ty < 0.2:
            continue
        sx = int(LW / 2 * (1 + tx / ty))
        if sx < 0 or sx >= LW or zbuf[sx] <= ty:
            continue
        life = p[6] / p[7]
        sz = max(1, int(p[9] * LH / ty * (0.5 + 0.5 * min(1.0, life * 2))))
        sy = int(HOR + (ch - p[2]) * LH / ty)
        surf.fill(p[8], (sx - sz // 2, sy - sz, sz, sz))
    draw_bat(surf, g)
    return tags


def draw_bat(surf, g):
    a = g.me
    if a.dead_t > 0:
        return
    sk = slide_k(a)
    bob = math.sin(a.anim * 13) * 3 if (a.moving and a.z == 0) else math.sin(g.t * 2.5) * 1.2
    if a.swing_t > 0:
        prog = 1 - a.swing_t / 0.28
        th = 0.7 - 2.2 * prog
        lift = 0
    else:
        th = -0.25 + 0.03 * math.sin(g.t * 6) + 0.5 * sk
        lift = 0
    bx = LW - 42 + 18 * sk
    by = LH + 12 + bob + 28 * sk - 10 * (1 if a.z > 0.05 else 0) + lift
    L = 105
    ux, uy = math.sin(th), -math.cos(th)
    nx, ny = -uy, ux
    tip = (bx + ux * L, by + uy * L)
    pts = [(bx + nx * 3, by + ny * 3), (tip[0] + nx * 7, tip[1] + ny * 7), (tip[0] - nx * 7, tip[1] - ny * 7), (bx - nx * 3, by - ny * 3)]
    pygame.draw.polygon(surf, (30, 20, 25), [(p[0] + 1, p[1] + 1) for p in pts])
    pygame.draw.polygon(surf, (175, 115, 58), pts)
    pygame.draw.line(surf, (225, 175, 105), (bx + ux * 8, by + uy * 8), (tip[0] - ux * 4 + nx * 3, tip[1] - uy * 4 + ny * 3), 2)
    pygame.draw.circle(surf, TEAM_COLOR[a.team], (int(bx + ux * 4), int(by + uy * 4)), 5)


# ------------------------------------------------------------------ HUD
class Fonts:
    def __init__(self):
        self.s = pygame.font.Font(None, 22)
        self.m = pygame.font.Font(None, 34)
        self.l = pygame.font.Font(None, 56)
        self.xl = pygame.font.Font(None, 92)


def text(screen, font, s, x, y, col=(255, 255, 255), center=False, scale=1.0, o=2):
    img = font.render(s, True, col)
    sh = font.render(s, True, (25, 20, 40))
    if scale != 1.0:
        sz = (max(1, int(img.get_width() * scale)), max(1, int(img.get_height() * scale)))
        img, sh = pygame.transform.scale(img, sz), pygame.transform.scale(sh, sz)
    if center:
        x -= img.get_width() // 2
    for ox, oy in ((-o, 0), (o, 0), (0, -o), (0, o), (o, o)):
        screen.blit(sh, (x + ox, y + oy))
    screen.blit(img, (x, y))


def speed_lines(screen, k):
    for _ in range(int(22 * k)):
        ang = random.random() * 6.283
        r0 = random.uniform(0.30, 0.46) * H
        r1 = r0 + random.uniform(0.12, 0.3) * H
        c, s = math.cos(ang), math.sin(ang)
        pygame.draw.line(screen, (225, 240, 255), (W / 2 + c * r0 * 1.7, H / 2 + s * r0), (W / 2 + c * r1 * 1.7, H / 2 + s * r1), 2)


def draw_hud(screen, g, F):
    me = g.me
    if slide_k(me) > 0.2 and me.dead_t <= 0:
        speed_lines(screen, slide_k(me))
    pygame.draw.rect(screen, (25, 20, 45), (W // 2 - 150, 0, 300, 58), border_bottom_left_radius=14, border_bottom_right_radius=14)
    pygame.draw.rect(screen, TEAM_COLOR[0], (W // 2 - 150, 0, 70, 58), border_bottom_left_radius=14)
    pygame.draw.rect(screen, TEAM_COLOR[1], (W // 2 + 80, 0, 70, 58), border_bottom_right_radius=14)
    text(screen, F.l, str(g.score[0]), W // 2 - 115, 10, center=True)
    text(screen, F.l, str(g.score[1]), W // 2 + 115, 10, center=True)
    tl = int(g.time_left)
    text(screen, F.m, "∞" if g.sudden else f"{tl // 60}:{tl % 60:02d}", W // 2, 8, center=True)
    text(screen, F.s, f"RODADA {g.round_no()}" if not g.is_final() else "RODADA FINAL", W // 2, 36, (255, 225, 90) if g.is_final() else (200, 200, 220), center=True, o=1)
    pygame.draw.rect(screen, (25, 20, 45), (182, 14, 142, 30), border_radius=8)
    pygame.draw.rect(screen, (80, 40, 50), (188, 20, 130, 18), border_radius=5)
    if me.hp > 0:
        pygame.draw.rect(screen, (95, 220, 110) if me.hp > 40 else (240, 90, 80), (188, 20, int(130 * me.hp / 100), 18), border_radius=5)
    if me.has_flag:
        text(screen, F.m, "VOCÊ ESTÁ COM A BANDEIRA! VOLTE PRA BASE", W // 2, H - 80, (255, 230, 90), center=True)
    pygame.draw.circle(screen, (255, 255, 255), (W // 2, H // 2), 3, 1)
    cell, ox, oy = 4, 10, 10
    pygame.draw.rect(screen, (25, 20, 45), (ox - 4, oy - 4, MW * cell + 8, MH * cell + 8), border_radius=6)
    for y in range(MH):
        for x in range(MW):
            c = (95, 95, 110) if GRID[y][x] != "." else (60, 120, 60)
            pygame.draw.rect(screen, c, (ox + x * cell, oy + y * cell, cell, cell))
    for f in g.flags:
        pygame.draw.rect(screen, TEAM_COLOR[f.team], (ox + int(f.x * cell) - 3, oy + int(f.y * cell) - 3, 7, 7), 2)
    for a in g.actors:
        if a.dead_t <= 0:
            pygame.draw.circle(screen, (255, 255, 255) if a is me else TEAM_COLOR[a.team], (ox + int(a.x * cell), oy + int(a.y * cell)), 3 if a is me else 2)
    y = 14
    for f in g.feed[-5:]:
        ks, vs = F.s.render(f["k"], True, TEAM_COLOR[f["kt"]]), F.s.render(f["v"], True, TEAM_COLOR[f["vt"]])
        mid = F.s.render("  derrubou  ", True, (255, 255, 255))
        wtot = ks.get_width() + mid.get_width() + vs.get_width() + 16
        pygame.draw.rect(screen, (25, 20, 45), (W - wtot - 10, y - 3, wtot, 26), border_radius=6)
        x = W - wtot - 2
        for im in (ks, mid, vs):
            screen.blit(im, (x, y + 2))
            x += im.get_width()
        y += 30
    if g.callout and g.t - g.callout[1] < 1.0 and g.state == "play":
        age = g.t - g.callout[1]
        text(screen, F.l, g.callout[0], W // 2, H // 2 - 130 - int(age * 20), (255, 220, 70), center=True, scale=1 + max(0, 0.35 - age))
    if g.pop and g.state == "play":
        age = g.pop[3] - g.pop[2]
        text(screen, F.l, g.pop[0], W // 2, 110, g.pop[4], center=True, scale=1 + max(0, 0.3 - age))
        if g.pop[1]:
            text(screen, F.m, g.pop[1], W // 2, 158, (255, 255, 255), center=True)
    if g.flash > 0:
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((255, 40, 40, int(150 * g.flash / 0.3)))
        screen.blit(ov, (0, 0))
    if me.dead_t > 0 and g.my_killer is not None and g.state == "play":
        k = g.my_killer
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((20, 0, 20, 140))
        screen.blit(ov, (0, 0))
        text(screen, F.xl, "OLHA ISSO, CARA?", W // 2, 90, (255, 220, 70), center=True)
        img = make_char(k.team, k.look, "swing1" if int(g.t * 3) % 2 else "swing0")
        spr = pygame.transform.scale(img, (img.get_width() * 9, img.get_height() * 9))
        screen.blit(spr, (W // 2 - spr.get_width() // 2, 165 - int(abs(math.sin(g.t * 6)) * 14)))
        text(screen, F.l, f"VOCÊ MORREU PRO {k.name.upper()}", W // 2, 425, TEAM_COLOR[k.team], center=True)
        text(screen, F.m, f"renascendo em {math.ceil(me.dead_t)}...", W // 2, 475, (230, 230, 230), center=True)
    if g.note and g.t < 7:
        text(screen, F.s, g.note, W // 2, H - 110, (255, 200, 120), center=True, o=1)
    if g.state == "intro":
        t = g.timer
        if t > 2.4:
            if g.is_final():
                text(screen, F.xl, "RODADA FINAL!", W // 2, H // 2 - 90, (255, 225, 90), center=True)
                text(screen, F.m, "quem marcar agora ganha o jogo!", W // 2, H // 2 - 10, center=True)
            else:
                text(screen, F.xl, f"RODADA {g.round_no()}", W // 2, H // 2 - 90, (255, 255, 255), center=True)
                text(screen, F.m, f"primeiro a {WIN_SCORE} pontos", W // 2, H // 2 - 10, (210, 210, 230), center=True)
        else:
            n = 3 if t > 1.6 else 2 if t > 0.8 else 1
            frac = (t % 0.8) / 0.8
            text(screen, F.xl, str(n), W // 2, H // 2 - 70, (255, 255, 255), center=True, scale=1 + 0.6 * frac)
    if g.state == "rend" and g.scorer:
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 90))
        screen.blit(ov, (0, 0))
        col = TEAM_COLOR[g.scorer.team]
        text(screen, F.xl, "OLHA ISSO, CARA!", W // 2, H // 2 - 120, (255, 220, 70), center=True)
        text(screen, F.l, f"{g.scorer.name} marcou pro {TEAM_NAME[g.scorer.team]}!", W // 2, H // 2 - 30, col, center=True)
        text(screen, F.l, f"{g.score[0]}  x  {g.score[1]}", W // 2, H // 2 + 40, center=True)
    if g.state == "done":
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((10, 5, 30, 190))
        screen.blit(ov, (0, 0))
        win = g.winner == me.team
        text(screen, F.xl, "VITÓRIA!" if win else "DERROTA", W // 2, H // 2 - 120, (110, 240, 130) if win else (255, 100, 100), center=True)
        text(screen, F.l, f"time {TEAM_NAME[g.winner]} venceu   {g.score[0]} x {g.score[1]}", W // 2, H // 2 - 20, TEAM_COLOR[g.winner], center=True)


# ------------------------------------------------------------------ partida
class NoKeys:
    analog = None

    def __getitem__(self, k):
        return False


class Keys:
    """Teclado (se houver) + joystick de toque analogico."""

    def __init__(self, base, analog):
        self.base, self.analog = base, analog

    def __getitem__(self, k):
        return self.base[k]


def apply_quality(q):
    global LW, LH, SC, HOR, SKY
    LW, LH = QUALITY[min(2, max(0, q))]
    SC = W / LW
    HOR = LH // 2
    SKY = make_sky()


def play(view, clock, F, match, cfg):
    """Roda uma partida. Devolve True/False (venceu/perdeu) ou None se saiu antes."""
    apply_quality(cfg["quality"])
    net = match["net"]
    g = Game(match["n"], net, match["roster"], match["my_slot"], cfg)
    g.note = match.get("note", "")
    screen = view.canvas
    ui = m3.UI(screen, view)
    tc = touchmod.Touch(view, cfg["ctl"])
    small = pygame.Surface((LW, LH))
    big = pygame.Surface((W, H))
    paused = False
    result = None
    while True:
        dt = min(clock.tick(60) / 1000, 0.05)
        ui.t += dt
        over = bool(g.net_error or g.state == "done")
        jump = slide = swing = leave = False
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                net.close()
                pygame.quit()
                sys.exit()
            ui.feed(e)
            if not paused and not over:
                tc.feed(e)
            if e.type == pygame.KEYDOWN:
                back = e.key in (pygame.K_ESCAPE, getattr(pygame, "K_AC_BACK", -1))
                if over:
                    leave = leave or back or e.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
                elif back:
                    paused = not paused
                    tc.reset()
                elif not paused:
                    if e.key == pygame.K_SPACE:
                        jump = True
                    if e.key in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_c):
                        slide = True
                    if e.key in (pygame.K_f, pygame.K_e):
                        swing = True
        if paused or over:
            tc.reset()
        edges = tc.pop_edges()
        jump, slide, swing = jump or "jump" in edges, slide or "slide" in edges, swing or "swing" in edges
        if "pause" in edges:
            paused = True
            tc.reset()
        mrel = tc.pop_look()
        keys = Keys(pygame.key.get_pressed(), tc.analog())
        if paused:
            keys, mrel, jump, slide, swing = NoKeys(), 0, False, False, False
        # offline a pausa congela o jogo; online a partida continua
        if not g.net_error and not (paused and isinstance(net, netmod.LocalNet)):
            g.update(dt, keys, mrel, jump, slide, swing)
        if g.state == "done" and g.winner is not None and result is None:
            result = g.winner == g.me.team
            paused = False
        tags = render(small, g)
        pygame.transform.scale(small, (W, H), big)
        for name, x, y, team in tags:
            text(big, F.s, name, int(x), int(y), TEAM_COLOR[team], center=True, o=1)
        draw_hud(big, g, F)
        if not isinstance(net, netmod.LocalNet):
            label = f"SALA {net.c.code}" if net.c.code else "ONLINE"
            text(big, F.s, label, 12, 52, (150, 240, 170), o=1)
        ox = oy = 0
        if g.shake > 0 and cfg["shake"]:
            ox, oy = random.randint(-6, 6), random.randint(-6, 6)
        screen.fill((0, 0, 0))
        screen.blit(big, (ox, oy))
        if cfg["fps"]:
            text(screen, F.s, f"{clock.get_fps():.0f} FPS", 12, 80, o=1)
        over = bool(g.net_error or g.state == "done")
        if not paused and not over:
            me = g.me
            tc.draw(screen, 1 - min(1.0, me.cool / BAT_CD), 1 - min(1.0, me.slide_cd / SLIDE_CD), me.dead_t <= 0)
        ui.locked = False
        if g.net_error:
            d = ui.dialog((190, 130, 580, 280), "Conexão perdida")
            m3.text(screen, m3.T.body, m3.fit_text(m3.T.body, str(g.net_error), 520), (d.x + 28, d.y + 84),
                    m3.C["on_surface_variant"])
            if ui.button((d.right - 28 - 230, d.bottom - 76, 230, 52), "Voltar ao menu", "filled"):
                leave = True
        elif g.state == "done" and result is not None:
            if ui.button((W // 2 - 130, H // 2 + 56, 260, 60), "Voltar ao menu", "filled", icon="back"):
                leave = True
        elif paused:
            d = ui.dialog((250, 110, 460, 320), "Pausa")
            cfg["sens"] = round(ui.slider((d.x + 28, d.y + 92, d.w - 56, 48), cfg["sens"], 0.2, 3.0, 0.1,
                                          "Sensibilidade do toque", "{:.1f}x"), 1)
            if ui.button((d.x + 28, d.y + 160, d.w - 56, 56), "Continuar", "filled", icon="play"):
                paused = False
                tc.reset()
            if ui.button((d.x + 28, d.y + 230, d.w - 56, 56), "Sair da partida", "error", icon="close"):
                leave = True
        view.present()
        ui.end_frame()
        if leave:
            break
    net.close()
    return result


def main():
    pygame.init()
    cfg = menu.load_config()
    if menu.ANDROID:
        pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    else:
        pygame.display.set_mode((W, H), pygame.RESIZABLE)
    pygame.display.set_caption("Bandeira 3D")
    view = m3.View()
    clock = pygame.time.Clock()
    F = Fonts()
    build_textures()
    apply_quality(cfg["quality"])
    game = sys.modules[__name__]
    while True:
        match = menu.run(game, view, clock, cfg)
        won = play(view, clock, F, match, cfg)
        if won is not None:
            cfg["matches"] += 1
            cfg["wins"] += int(won)
        menu.save_config(cfg)


if __name__ == "__main__":
    main()
