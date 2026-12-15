"""
Menus em Material 3 para celular (toque). Mesma logica de partida do menu
original (offline, partida rapida, salas com codigo), so que com:
  - navigation rail lateral (Jogar / Skins / Amigos / Ajustes)
  - botoes, segmented, switches e sliders do M3
  - teclado na tela (nao depende do teclado do Android)
"""
import json
import math
import os
import random
import sys
import time

import pygame

import m3
import net as netmod
from m3 import C, T


# ------------------------------------------------------------------ preferencias
def _save_path():
    base = os.environ.get("ANDROID_PRIVATE") or os.environ.get("BANDEIRA_DATA") \
        or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "save.json")


SAVE = _save_path()
DEFAULTS = dict(name="", look=0, size=2, sens=1.0, fov=66, shake=True, names=True,
                fps=False, fullscreen=False, offline=False, region="sa", wins=0, matches=0,
                quality=1, ctl=1)
QUICK_WAIT = 15.0
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(SAVE, encoding="utf-8") as f:
            data = json.load(f)
        for k, d in DEFAULTS.items():
            v = data.get(k, d)
            if isinstance(d, float) and type(v) is int:
                v = float(v)
            if type(v) is type(d):
                cfg[k] = v
    except (OSError, ValueError, AttributeError):
        pass
    cfg["name"] = netmod.clean_name(cfg["name"], "")
    cfg["size"] = min(4, max(1, cfg["size"]))
    cfg["sens"] = min(3.0, max(0.2, cfg["sens"]))
    cfg["fov"] = min(94, max(54, cfg["fov"]))
    cfg["quality"] = min(2, max(0, cfg["quality"]))
    cfg["ctl"] = min(2, max(0, cfg["ctl"]))
    if cfg["region"] not in dict(netmod.REGIONS):
        cfg["region"] = "sa"
    return cfg


def save_config(cfg):
    try:
        with open(SAVE + ".tmp", "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(SAVE + ".tmp", SAVE)
    except OSError as e:
        print("Nao foi possivel salvar as preferencias:", e)


NAV = [("play", "Jogar", "play"), ("skins", "Skins", "person"),
       ("friends", "Amigos", "group"), ("settings", "Ajustes", "settings")]
RAIL_W = 88
CX = 112                      # inicio do conteudo (depois do rail)


class Menu:
    def __init__(self, G, view, clock, cfg):
        self.G, self.view, self.clock, self.cfg = G, view, clock, cfg
        self.s = view.canvas
        self.ui = m3.UI(self.s, view)
        self.page = "play"
        self.t = 0.0
        self.editing = False
        self.buf, self.fresh, self.shift = "", False, True
        self.code = ""
        self.client = None
        self.countdown = QUICK_WAIT
        self.shown_count = None
        self.result = None
        self.cache = {}
        if not cfg["name"]:
            cfg["name"] = "Jogador%03d" % random.randint(0, 999)
            self.open_name()

    # -------------------------------------------- loop
    def run(self):
        netmod.start_monitor()
        if not ANDROID:
            pygame.key.start_text_input()
        while self.result is None:
            dt = min(self.clock.tick(30) / 1000, 0.1)
            self.t += dt
            self.ui.t = self.t
            for e in pygame.event.get():
                self.on_event(e)
            if self.client and self.page == "lobby":
                self.pump_lobby(dt)
                if self.result:
                    break
            self.s.fill(C["surface"])
            self.ui.locked = self.editing
            if self.page == "lobby":
                self.draw_lobby()
            else:
                self.draw_rail()
                getattr(self, "page_" + self.page)()
            if self.editing:
                self.draw_name_dialog()
            self.view.present()
            self.ui.end_frame()
        save_config(self.cfg)
        return self.result

    def quit(self):
        if self.client:
            self.client.close()
        save_config(self.cfg)
        pygame.quit()
        sys.exit()

    def on_event(self, e):
        if e.type == pygame.QUIT:
            self.quit()
        elif e.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            self.ui.feed(e)
        elif e.type == pygame.TEXTINPUT:
            if self.editing:
                if self.fresh:
                    self.buf, self.fresh = "", False
                self.buf = (self.buf + "".join(c for c in e.text if c.isprintable()))[:12]
            elif self.page == "friends":
                for c in e.text.upper():
                    if c in CODE_CHARS and len(self.code) < 4:
                        self.code += c
        elif e.type == pygame.KEYDOWN:
            self.on_key(e.key)

    def on_key(self, key):
        enter = key in (pygame.K_RETURN, pygame.K_KP_ENTER)
        back = key in (pygame.K_ESCAPE, getattr(pygame, "K_AC_BACK", -1))
        if self.editing:
            if key == pygame.K_BACKSPACE:
                self.buf, self.fresh = self.buf[:-1], False
            elif enter:
                self.close_name(True)
            elif back:
                self.close_name(False)
        elif back:
            if self.page == "play":
                self.quit()
            elif self.page == "lobby":
                self.leave_lobby()
            else:
                self.go("play")
        elif self.page == "friends":
            if key == pygame.K_BACKSPACE:
                self.code = self.code[:-1]
            elif enter and len(self.code) == 4:
                self.connect("join")
        elif self.page == "play":
            if enter:
                self.play_now()

    def go(self, page):
        if page != self.page:
            save_config(self.cfg)
            self.page = page
            self.code = ""

    # -------------------------------------------- pecas comuns
    def head(self, look, scale, center, team=0):
        key = (look, team, scale)
        if key not in self.cache:
            img = self.G.make_char(team, look, "idle0")
            part = img.subsurface((2, 0, 12, 12))
            self.cache[key] = pygame.transform.scale(part, (12 * scale, 12 * scale))
        im = self.cache[key]
        self.s.blit(im, im.get_rect(center=center))

    def sprite(self, look, pose, scale, cx, bottom, team=0):
        img = self.G.make_char(team, look, pose)
        big = pygame.transform.scale(img, (img.get_width() * scale, img.get_height() * scale))
        self.s.blit(big, (cx - big.get_width() // 2, bottom - big.get_height()))
        return big.get_height()

    def online(self):
        return netmod.is_online() and not self.cfg["offline"]

    def title(self, s, sub=None):
        m3.text(self.s, T.headline, s, (CX, 24))
        if sub:
            m3.text(self.s, m3.font(17), sub, (CX, 66), C["on_surface_variant"])

    def draw_rail(self):
        ui, s = self.ui, self.s
        pygame.draw.rect(s, C["surface_container_low"], (0, 0, RAIL_W, 540))
        m3.glyph(s, "flag", (RAIL_W // 2, 44), 30, C["yellow"])
        for i, (key, label, icon) in enumerate(NAV):
            cell = pygame.Rect(0, 96 + i * 96, RAIL_W, 88)
            on = self.page == key
            pill = pygame.Rect(0, 0, 56, 32)
            pill.center = (RAIL_W // 2, cell.y + 24)
            if on:
                m3.fill_rr(s, C["secondary_container"], pill, 16)
            ui._layer(pill, C["on_surface"], 16)
            m3.glyph(s, icon, pill.center, 24, C["on_secondary_container"] if on else C["on_surface_variant"])
            m3.text(s, m3.font(15, on), label, (RAIL_W // 2, cell.y + 58),
                    C["on_surface"] if on else C["on_surface_variant"], "center")
            if ui._clicked(cell):
                self.go(key)

    # -------------------------------------------- jogar
    def page_play(self):
        ui, s, cfg = self.ui, self.s, self.cfg
        look = cfg["look"] % len(self.G.LOOKS)
        # cabecalho: avatar + nome (toque para editar)
        prof = pygame.Rect(CX - 8, 14, 340, 76)
        ui._layer(prof, C["on_surface"], 18)
        m3.fill_circle(s, C["primary_container"], (CX + 28, 52), 30)
        self.head(look, 3, (CX + 28, 52))
        m3.text(s, T.title, m3.fit_text(T.title, cfg["name"], 230), (CX + 72, 40), anchor="midleft")
        m3.text(s, m3.font(16), "toque para mudar o nome", (CX + 72, 66), C["on_surface_variant"], "midleft")
        if ui._clicked(prof):
            self.open_name()
        online = self.online()
        ui.chip((920 - 50, 52), "ONLINE" if online else "OFFLINE", C["ok"] if online else C["error"])

        # cartao do personagem
        card = pygame.Rect(CX, 104, 400, 412)
        ui.card(card, "surface_container", 28)
        m3.fill_rr(s, C["primary_container"], (card.x + 24, card.y + 24, card.w - 48, 300), 22, 140)
        cx = card.centerx
        pygame.draw.ellipse(s, C["primary_container"], (cx - 120, card.y + 262, 240, 56))
        pygame.draw.ellipse(s, C["primary"], (cx - 104, card.y + 266, 208, 44))
        step = int(self.t * 2.2) % 8
        pose = ("idle0", "idle1", "idle0", "idle1", "jump", "idle0", "swing0", "swing1")[step]
        hop = abs(math.sin(self.t * 7)) * 16 if pose == "jump" else 0
        self.sprite(look, pose, 9, cx, int(card.y + 296 - hop))
        m3.text(s, T.title, self.G.LOOKS[look]["name"], (cx, card.y + 346), C["on_surface"], "center")
        for i in range(len(self.G.LOOKS)):
            pygame.draw.circle(s, C["primary"] if i == look else C["outline_variant"],
                               (int(cx + (i - (len(self.G.LOOKS) - 1) / 2) * 16), card.y + 382), 4)
        if ui.icon_button((card.x + 52, card.y + 174), 28, "left", "tonal"):
            self.change_look(-1)
        if ui.icon_button((card.right - 52, card.y + 174), 28, "right", "tonal"):
            self.change_look(1)

        # painel de partida
        r = pygame.Rect(536, 104, 400, 412)
        ui.card(r, "surface_container", 28)
        m3.text(s, T.body, "Tamanho do time", (r.x + 24, r.y + 24), C["on_surface_variant"])
        cfg["size"] = ui.segmented((r.x + 20, r.y + 58, 360, 48), ["1x1", "2x2", "3x3", "4x4"], cfg["size"] - 1) + 1
        info = pygame.Rect(r.x + 20, r.y + 128, 360, 84)
        m3.fill_rr(s, C["surface_container_high"], info, 20)
        m3.text(s, m3.font(16), "Partida", (info.x + 20, info.y + 14), C["on_surface_variant"])
        m3.text(s, T.body_b, "rápida online" if online else "offline, contra bots", (info.x + 20, info.y + 40),
                C["on_surface"])
        m3.text(s, m3.font(16), "Vitórias", (info.right - 20, info.y + 14), C["on_surface_variant"], "topright")
        m3.text(s, T.title, f"{cfg['wins']} / {cfg['matches']}", (info.right - 20, info.y + 38), C["yellow"],
                "topright")
        m3.text(s, m3.font(16), "vagas vazias são preenchidas por bots", (r.centerx, r.y + 238),
                C["on_surface_variant"], "center")
        if ui.button((r.x + 20, r.y + 288, 360, 104), "JOGAR", "filled", icon="play", f=m3.font(40, True)):
            self.play_now()

    def change_look(self, d):
        self.cfg["look"] = (self.cfg["look"] + d) % len(self.G.LOOKS)

    # -------------------------------------------- skins
    def page_skins(self):
        ui, s = self.ui, self.s
        self.title("Skins", "a camisa sempre leva a cor do seu time")
        for i, L in enumerate(self.G.LOOKS):
            r = pygame.Rect(CX + (i % 5) * 168, 104 + (i // 5) * 208, 152, 192)
            on = i == self.cfg["look"]
            ui.card(r, "primary_container" if on else "surface_container", 22)
            ui._layer(r, C["on_surface"], 22)
            pose = "walk%d" % (int(self.t * 8) % 4) if on or ui._hover(r) else "idle0"
            self.sprite(i, pose, 5, r.centerx, r.y + 130)
            m3.text(s, T.body_b, L["name"], (r.centerx, r.y + 160),
                    C["on_primary_container"] if on else C["on_surface"], "center")
            if on:
                m3.fill_circle(s, C["primary"], (r.right - 22, r.y + 22), 14)
                m3.glyph(s, "check", (r.right - 22, r.y + 22), 18, C["on_primary"])
            if ui._clicked(r):
                self.cfg["look"] = i

    # -------------------------------------------- ajustes
    def page_settings(self):
        ui, s, cfg = self.ui, self.s, self.cfg
        self.title("Ajustes")
        L = pygame.Rect(CX, 104, 400, 412)
        ui.card(L, "surface_container", 28)
        if ui.button((L.x + 20, L.y + 16, 360, 52), cfg["name"], "tonal", icon="edit"):
            self.open_name()
        cfg["sens"] = round(ui.slider((L.x + 24, L.y + 84, 352, 48), cfg["sens"], 0.2, 3.0, 0.1,
                                      "Sensibilidade do toque", "{:.1f}x"), 1)
        cfg["fov"] = int(round(ui.slider((L.x + 24, L.y + 148, 352, 48), cfg["fov"], 54, 94, 4,
                                         "Campo de visão", "{:.0f}°")))
        m3.text(s, T.body, "Qualidade gráfica", (L.x + 24, L.y + 214), C["on_surface"])
        cfg["quality"] = ui.segmented((L.x + 20, L.y + 244, 360, 44), ["Baixa", "Média", "Alta"], cfg["quality"])
        m3.text(s, T.body, "Região do online", (L.x + 24, L.y + 306), C["on_surface"])
        codes = [c for c, _ in netmod.REGIONS]
        ci = codes.index(cfg["region"])
        if ui.icon_button((L.x + 48, L.y + 366), 24, "left", "tonal"):
            cfg["region"] = codes[(ci - 1) % len(codes)]
        if ui.icon_button((L.right - 48, L.y + 366), 24, "right", "tonal"):
            cfg["region"] = codes[(ci + 1) % len(codes)]
        m3.text(s, T.body_b, dict(netmod.REGIONS)[cfg["region"]], (L.centerx, L.y + 366), C["yellow"], "center")

        R = pygame.Rect(536, 104, 400, 412)
        ui.card(R, "surface_container", 28)
        rows = [("shake", "Tremor de tela", None), ("names", "Nomes dos jogadores", None),
                ("fps", "Mostrar FPS", None), ("offline", "Só offline", "não tenta conectar")]
        for i, (key, label, sub) in enumerate(rows):
            cfg[key] = ui.switch_row((R.x + 8, R.y + 12 + i * 64, R.w - 16, 64), label, cfg[key], sub)
        m3.text(s, T.body, "Tamanho dos controles", (R.x + 24, R.y + 288), C["on_surface"])
        cfg["ctl"] = ui.segmented((R.x + 20, R.y + 320, 360, 44), ["Pequeno", "Médio", "Grande"], cfg["ctl"])
        m3.text(s, m3.font(16), "para jogar com amigos, todos na mesma região", (R.centerx, R.y + 386),
                C["on_surface_variant"], "center")

    # -------------------------------------------- nome (dialogo + teclado na tela)
    def open_name(self):
        self.editing = True
        self.buf, self.fresh, self.shift = self.cfg["name"], True, False

    def close_name(self, keep):
        if keep:
            self.cfg["name"] = netmod.clean_name(self.buf, self.cfg["name"])
        self.editing = False
        save_config(self.cfg)

    def draw_name_dialog(self):
        ui, s = self.ui, self.s
        ui.locked = False
        d = ui.dialog((100, 20, 760, 500), "Qual é o seu nome?")
        box = pygame.Rect(d.x + 28, d.y + 78, 704, 62)
        m3.fill_rr(s, C["primary"], box, 14, 255, 2)
        cursor = "|" if int(self.t * 2) % 2 == 0 else " "
        m3.text(s, T.title, self.buf + cursor, (box.x + 18, box.centery), C["on_surface"], "midleft")
        m3.text(s, m3.font(16), f"{len(self.buf)}/12", (box.right - 14, box.centery), C["on_surface_variant"],
                "midright")
        rows = ["1234567890", "qwertyuiop", "asdfghjkl"]
        kw, kh, gap = 64, 46, 6
        y = d.y + 158
        for row in rows:
            x0 = d.centerx - (len(row) * (kw + gap) - gap) // 2
            for i, ch in enumerate(row):
                lab = ch.upper() if self.shift else ch
                if ui.key((x0 + i * (kw + gap), y, kw, kh), lab):
                    self.type_char(lab)
            y += kh + gap
        x0 = d.centerx - (9 * (kw + gap) - gap) // 2
        if ui.key((x0, y, kw, kh), "", "tonal" if self.shift else "normal", icon="shift"):
            self.shift = not self.shift
        for i, ch in enumerate("zxcvbnm"):
            lab = ch.upper() if self.shift else ch
            if ui.key((x0 + (i + 1) * (kw + gap), y, kw, kh), lab):
                self.type_char(lab)
        if ui.key((x0 + 8 * (kw + gap), y, kw, kh), "", "tonal", icon="backspace"):
            self.buf, self.fresh = self.buf[:-1], False
        y += kh + gap + 6
        if ui.key((d.x + 28, y, 300, 52), "espaço"):
            self.type_char(" ")
        if ui.button((d.right - 28 - 130 - 12 - 130, y, 130, 52), "Cancelar", "text"):
            self.close_name(False)
        if ui.button((d.right - 28 - 130, y, 130, 52), "OK", "filled"):
            self.close_name(True)

    def type_char(self, ch):
        if self.fresh:
            self.buf, self.fresh = "", False
        if len(self.buf) < 12:
            self.buf += ch
            if self.shift and len(self.buf) == 1:
                self.shift = False

    # -------------------------------------------- amigos
    def page_friends(self):
        ui, s, cfg = self.ui, self.s, self.cfg
        online = self.online()
        self.title("Jogar com amigos", None if online else "salas indisponíveis: " +
                   ("modo 'só offline' ligado" if cfg["offline"] else "sem internet no momento"))
        A = pygame.Rect(CX, 104, 340, 412)
        ui.card(A, "surface_container", 28)
        m3.text(s, T.title, "Criar sala", (A.x + 24, A.y + 22))
        m3.text(s, m3.font(16), "você recebe um código pra mandar", (A.x + 24, A.y + 56), C["on_surface_variant"])
        m3.text(s, T.body, "Tamanho do time", (A.x + 24, A.y + 108), C["on_surface_variant"])
        cfg["size"] = ui.segmented((A.x + 20, A.y + 140, 300, 48), ["1x1", "2x2", "3x3", "4x4"], cfg["size"] - 1) + 1
        if ui.button((A.x + 20, A.bottom - 100, 300, 76), "CRIAR SALA", "ok", enabled=online, icon="flag"):
            self.connect("create")

        B = pygame.Rect(CX + 356, 104, 468, 412)
        ui.card(B, "surface_container", 28)
        m3.text(s, T.title, "Entrar numa sala", (B.x + 24, B.y + 22))
        m3.text(s, m3.font(16), "toque nas 4 letras do código", (B.x + 24, B.y + 56), C["on_surface_variant"])
        for i in range(4):
            box = pygame.Rect(B.x + 20 + i * 66, B.y + 84, 58, 62)
            m3.fill_rr(s, C["surface_container_highest"], box, 12)
            m3.fill_rr(s, C["primary"] if i == len(self.code) else C["outline"], box, 12, 255,
                       3 if i == len(self.code) else 1)
            if i < len(self.code):
                m3.text(s, T.headline, self.code[i], box.center, C["on_surface"], "center")
        if ui.icon_button((B.x + 20 + 4 * 66 + 36, B.y + 115), 26, "backspace", "tonal"):
            self.code = self.code[:-1]
        kw, kh = 50, 40
        for n, ch in enumerate(CODE_CHARS):
            col, row = n % 8, n // 8
            if ui.key((B.x + 20 + col * (kw + 4), B.y + 160 + row * (kh + 4), kw, kh), ch,
                      enabled=len(self.code) < 4):
                self.code += ch
        if ui.button((B.x + 20, B.bottom - 68, 428, 52), "ENTRAR", "filled", enabled=online and len(self.code) == 4):
            self.connect("join")

    # -------------------------------------------- entrar na partida (mesma logica do original)
    def play_now(self):
        if self.cfg["offline"] or not netmod.is_online():
            self.start_offline()
        else:
            self.connect("quick")

    def start_offline(self):
        n = self.cfg["size"]
        roster = self.G.make_roster(n, [(1, self.cfg["name"], self.cfg["look"])])
        self.result = dict(n=n, net=netmod.LocalNet(), roster=roster, my_slot=0, note="")

    def connect(self, mode):
        code = self.code
        if mode == "create":
            code = "".join(random.choice(CODE_CHARS) for _ in range(4))
        elif mode == "quick":
            code = ""
        cfg = self.cfg
        self.client = netmod.PhotonClient(cfg["region"], cfg["name"], cfg["look"], cfg["size"], mode, code)
        self.client.start()
        self.page = "lobby"
        self.countdown, self.shown_count = QUICK_WAIT, None

    def leave_lobby(self):
        if self.client:
            self.client.close()
            self.client = None
        self.page = "play"

    def humans(self):
        out = []
        for nr, p in sorted(self.client.players.items()):
            try:
                look = int(p["look"]) % len(self.G.LOOKS)
            except (TypeError, ValueError):
                look = 0
            out.append((nr, p["name"], look))
        return out

    def host_start(self):
        c = self.client
        roster = self.G.make_roster(c.team_size, self.humans())
        c.send(netmod.EV_START, {"n": c.team_size, "roster": roster})
        c.close_room()
        self.enter_match(c.team_size, roster)

    def enter_match(self, n, roster):
        c = self.client
        slot = next((i for i, row in enumerate(roster) if row[0] == c.my_nr), None)
        if slot is None:
            c.error = "a partida começou sem você"
            return
        self.result = dict(n=n, net=netmod.PhotonNet(c), roster=roster, my_slot=slot, note="")
        self.client = None
        self.page = "play"

    def pump_lobby(self, dt):
        c = self.client
        while not self.result:
            ev = c.next_event()
            if ev is None:
                break
            if ev[0] != "ev" or ev[1] != c.master_nr:
                continue
            _, _, code, data = ev
            try:
                if code == netmod.EV_START:
                    n = int(data["n"])
                    roster = [[int(o), netmod.clean_name(name), int(look) % len(self.G.LOOKS)]
                              for o, name, look in data["roster"]]
                    if n in (1, 2, 3, 4) and len(roster) == n * 2:
                        self.enter_match(n, roster)
                elif code == netmod.EV_LOBBY:
                    self.shown_count = int(data)
            except (KeyError, TypeError, ValueError) as e:
                print("Evento de sala ignorado:", e)
        if not c.joined and not c.error and time.time() - c.t_start > 30:
            c.error = "A conexão demorou demais (%s). Veja o arquivo photon_log.txt." % c.status.rstrip(".")
            c.close()
        if self.result or c.error or not c.is_master or c.mode != "quick":
            return
        if len(c.players) >= c.team_size * 2:
            self.countdown = min(self.countdown, 2.0)
        self.countdown -= dt
        secs = max(0, math.ceil(self.countdown))
        if secs != self.shown_count:
            self.shown_count = secs
            if len(c.players) > 1:
                c.send(netmod.EV_LOBBY, secs)
        if self.countdown <= 0:
            self.host_start()

    # -------------------------------------------- lobby
    def draw_lobby(self):
        c, ui, s = self.client, self.ui, self.s
        if c is None:
            return
        dots = "." * (int(self.t * 3) % 4)
        if c.error:
            ui.locked = False
            d = ui.dialog((170, 120, 620, 300), "Não deu pra conectar")
            words, lines = c.error.split(), [""]
            for w in words:
                if T.body.size(lines[-1] + " " + w)[0] > 560:
                    lines.append("")
                lines[-1] = (lines[-1] + " " + w).strip()
            for i, line in enumerate(lines[:4]):
                m3.text(s, T.body, line, (d.x + 28, d.y + 78 + i * 28), C["on_surface_variant"])
            if ui.button((d.right - 28 - 120, d.bottom - 76, 120, 52), "Voltar", "text"):
                self.leave_lobby()
            elif ui.button((d.right - 28 - 120 - 12 - 200, d.bottom - 76, 200, 52), "Jogar offline", "filled"):
                self.leave_lobby()
                self.start_offline()
            return
        if not c.joined:
            ui.spinner((480, 200), 34)
            m3.text(s, T.title, c.status.rstrip(".") + dots, (480, 280), C["on_surface"], "center")
            self.sprite(self.cfg["look"], "walk%d" % (int(self.t * 9) % 4), 5, 480, 410)
            if ui.button((380, 440, 200, 52), "Cancelar", "outlined"):
                self.leave_lobby()
            return

        if ui.icon_button((48, 44), 24, "close", "standard"):
            self.leave_lobby()
            return
        if c.mode == "quick":
            m3.text(s, T.headline, "Procurando jogadores" + dots, (480, 46), C["on_surface"], "center")
        else:
            m3.text(s, m3.font(15, True), "CÓDIGO DA SALA", (480, 22), C["on_surface_variant"], "center")
            m3.text(s, m3.font(48, True), "  ".join(c.code), (480, 56), C["yellow"], "center")

        n = c.team_size
        humans = self.humans()
        for team, x in ((0, 24), (1, 492)):
            card = pygame.Rect(x, 96, 444, 52 + n * 64 + 8)
            ui.card(card, "surface_container", 22)
            head = pygame.Rect(x, 96, 444, 46)
            pygame.draw.rect(s, m3.mix(C["surface"], self.G.TEAM_COLOR[team], 0.7), head, border_top_left_radius=22,
                             border_top_right_radius=22)
            m3.text(s, T.body_b, "TIME " + self.G.TEAM_NAME[team], head.center, (255, 255, 255), "center")
            for k in range(n):
                r = pygame.Rect(x + 10, 154 + k * 64, 424, 58)
                m3.fill_rr(s, C["surface_container_high"], r, 16)
                i = k * 2 + team
                if i < len(humans):
                    nr, name, look = humans[i]
                    m3.fill_circle(s, C["primary_container"], (r.x + 34, r.centery), 24)
                    self.head(look, 3, (r.x + 34, r.centery), team)
                    me = nr == c.my_nr
                    m3.text(s, T.body_b, m3.fit_text(T.body_b, name, 250), (r.x + 70, r.centery),
                            C["yellow"] if me else C["on_surface"], "midleft")
                    if me:
                        m3.text(s, m3.font(15, True), "VOCÊ", (r.right - 16, r.centery), C["yellow"], "midright")
                else:
                    m3.text(s, T.body, "esperando" + dots, (r.x + 70, r.centery), C["outline"], "midleft")

        if c.mode == "quick":
            msg = f"começa em {self.shown_count}s" if self.shown_count is not None else "a partida já vai começar"
        else:
            msg = "toque em COMEÇAR quando todos entrarem" if c.is_master else "esperando o dono da sala começar"
        m3.text(s, T.body_b, f"{len(humans)}/{n * 2} jogadores  •  {msg}", (480, 428), C["on_surface"], "center")
        m3.text(s, m3.font(16), "vagas vazias são preenchidas por bots", (480, 452), C["on_surface_variant"],
                "center")
        if ui.button((24, 474, 200, 52), "Cancelar", "outlined"):
            self.leave_lobby()
            return
        if c.is_master and ui.button((736, 474, 200, 52), "COMEÇAR", "filled", icon="play"):
            self.host_start()


def run(G, view, clock, cfg):
    """Mostra os menus ate o jogador entrar numa partida."""
    return Menu(G, view, clock, cfg).run()
