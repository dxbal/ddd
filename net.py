"""
Camada de rede do jogo.

LocalNet  -> offline, bots preenchem os dois times.
PhotonNet -> online pelo Photon Realtime (WebSocket, protocolo "Json",
             o mesmo que o SDK oficial de JavaScript usa).

Precisa de:  pip install websocket-client

Como funciona:
  1. NameServer: autentica com o App ID e devolve o Master Server da regiao
  2. Master Server: matchmaking (entrar em sala aleatoria / criar / codigo)
  3. Game Server: troca de eventos (RaiseEvent) dentro da sala

Na partida, cada jogador move o proprio personagem e o anfitriao da sala
(Master Client) decide acertos, bandeiras, placar, tempo e controla os bots.
Se o anfitriao sair, o Photon escolhe outro e ele assume a partida.
"""

import json
import math
import queue
import random
import socket
import threading
import time

try:
    import websocket  # pacote "websocket-client"
    websocket.WebSocketTimeoutException
except (ImportError, AttributeError):
    websocket = None

# ------------------------------------------------------------------ internet
_online = [False]
_started = [False]


def _probe():
    """True se houver internet de verdade (tenta abrir conexao TCP)."""
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53), ("ns.photonengine.io", 443)):
        try:
            socket.create_connection((host, port), timeout=1.5).close()
            return True
        except OSError:
            continue
    return False


def start_monitor():
    """Checa a internet em segundo plano a cada 3s (sem travar o jogo)."""
    if _started[0]:
        return
    _started[0] = True

    def loop():
        while True:
            _online[0] = _probe()
            time.sleep(3)
    threading.Thread(target=loop, daemon=True).start()


def is_online():
    return _online[0]


# ------------------------------------------------------------------ Photon: config
PHOTON_APP_IDS = [
    "150d990d-b74c-4337-bea5-c6e1c4a29079",
    "3ea863f1-b667-4764-8b3b-eceb70502c72",
    "45cfa116-ece8-4a4d-9830-e65a04e5a109",
    "27a4f588-c275-422c-be4f-fcfab1f0f432",
    "753c5909-3ec6-4f1f-9a65-efd128061e77",
    "246e6fdf-d31f-4cb6-8c69-afed03f7804e",
    "fede6d7f-1cbd-4549-b457-9a1555bab016",
    "2edfb6b0-aa01-485f-9a0e-9867ad7c4cf6",
    "f3895697-9667-4bb7-8a18-9445cad72671",
    "55dfb060-e80d-45c6-985d-93a2d0ff219e",
    "f6b8de55-2638-463a-89e1-80fc7beb609f",
    "acbcec1f-2c20-49e0-a8a4-6b5aaea93e5d",
    "ac5ac161-fe06-46d5-a276-6a51e1e738a2",
    "7420c46a-1cfc-49ff-926c-66c1cb5a0e1e",
    "36c6a508-101e-48d4-b6ed-4271ee11ab3a",
    "1d0bd11e-0774-44e8-b4d1-36ab6207d74d",
    "c19dc4e4-32c1-4833-8ff3-3662609392e5",
    "816d5723-d8fd-4431-b0e4-20fbc0373ecd",
    "440f7116-1018-43bd-a9ec-1c02dad55e8a",
    "f5551afc-e08e-49e1-8a90-1679c275f384",
    "3223e373-0070-4f2c-a0b9-10c909826bd8",
    "ef168ce1-9578-4a00-9cf2-0d8f654da8f1",
]
# Todos os jogadores precisam usar o MESMO App ID para se encontrarem.
APP_ID = PHOTON_APP_IDS[0]
APP_VERSION = "bandeira-1"     # mude quando o online ficar incompativel com versoes antigas
NAME_SERVER = "wss://ns.photonengine.io:19093"
SDK_VERSION = "4.4.0.0"

REGIONS = [("sa", "América do Sul"), ("us", "EUA (leste)"), ("usw", "EUA (oeste)"),
           ("eu", "Europa"), ("asia", "Ásia"), ("jp", "Japão")]

# codigos de operacao / parametro (conferidos no SDK oficial)
OP_AUTH, OP_CREATE, OP_JOIN, OP_JOIN_RANDOM = 230, 227, 226, 225
OP_LEAVE, OP_RAISE, OP_SETPROPS = 254, 253, 252
P_ROOM, P_ACTOR, P_ACTORLIST, P_PROPS, P_BROADCAST, P_PLAYERPROPS, P_GAMEPROPS = 255, 254, 252, 251, 250, 249, 248
P_RECEIVERS, P_DATA, P_CODE, P_CLEANUP, P_PUBLISHID, P_CHECKUSER = 246, 245, 244, 241, 239, 232
P_ADDRESS, P_USERID, P_APPID, P_SECRET, P_VERSION, P_REGION, P_MASTER = 230, 225, 224, 221, 220, 210, 203
EV_JOIN, EV_LEAVE, EV_AUTH = 255, 254, 223
ERR_NO_MATCH = 32760
ERRORS = {
    32767: "App ID inválido",
    32766: "já existe uma sala com esse código",
    32765: "a sala está cheia",
    32764: "a partida já começou",
    32762: "servidor cheio",
    32758: "essa sala não existe",
    32757: "limite de jogadores online do app Photon atingido",
    32756: "região não disponível para este app",
    32752: "o plugin do app Photon recusou a operação (app com webhook/plugin ou não é do tipo Realtime)",
}

# eventos do jogo
EV_START, EV_SNAP, EV_STATE, EV_SWING, EV_FX, EV_SLOT, EV_LOBBY = 1, 2, 3, 4, 5, 6, 7
RATE = 1 / 15          # envios por segundo (mantem a sala abaixo do limite do Photon)

_dec = json.JSONDecoder()


def _log(*a):
    """Grava o passo a passo da conexao em photon_log.txt (ajuda a achar o erro)."""
    try:
        with open("photon_log.txt", "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a) + "\n")
    except OSError:
        pass


class PhotonError(Exception):
    def __init__(self, msg, code=0):
        super().__init__(msg)
        self.code = code


def clean_name(s, fallback="Jogador"):
    s = "".join(c for c in str(s) if c.isprintable()).strip()[:12]
    return s or fallback


# ------------------------------------------------------------------ Photon: transporte
def encode_frame(obj):
    payload = "~j~" + json.dumps(obj, separators=(",", ":"), ensure_ascii=True)
    return "~m~%d~m~%s" % (len(payload), payload)


def decode_frames(s):
    """Devolve as mensagens contidas num texto '~m~<tam>~m~<conteudo>'."""
    s = s.replace("\x00", "")
    out, i = [], 0
    while s.startswith("~m~", i):
        j = s.index("~m~", i + 3)
        n, start = int(s[i + 3:j]), j + 3
        if s.startswith("~j~", start):
            obj, i = _dec.raw_decode(s, start + 3)
            out.append(obj)
        else:
            out.append(s[start:start + n])
            i = start + n
    return out


def _pairs(vals):
    """[chave, valor, chave, valor] -> {chave: valor}"""
    vals = vals or []
    return {int(vals[i]): vals[i + 1] for i in range(0, len(vals) - 1, 2)}


def _flat(params):
    out = []
    for k, v in params.items():
        out += [k, v]
    return out


class _Conn:
    """Uma conexao com um dos servidores do Photon."""

    def __init__(self, address, app_id):
        if "://" not in address:
            address = "wss://" + address
        url = "%s/%s?libversion=%s" % (address, app_id, SDK_VERSION)
        self.ws = websocket.create_connection(url, timeout=8, subprotocols=["Json"])
        self.t0 = time.time()
        self.last_ping = 0.0
        self.last_recv = time.time()
        self.inbox = []
        self.secret = None                  # o servidor pode renovar a chave
        if not self.ws.recv():               # primeira mensagem = id da sessao
            raise PhotonError("o servidor fechou a conexão")
        self.ws.settimeout(1.5)
        self.ping()

    def send(self, obj):
        self.ws.send(encode_frame(obj))

    def op(self, code, params):
        self.send({"req": code, "vals": _flat(params)})

    def ping(self):
        self.last_ping = time.time()
        self.send({"irq": 1, "vals": [1, int((time.time() - self.t0) * 1000)]})

    def recv(self):
        """Mensagens novas (lista vazia se nada chegou)."""
        if time.time() - self.last_ping > 1.5:
            self.ping()
        try:
            data = self.ws.recv()
        except websocket.WebSocketTimeoutException:
            if time.time() - self.last_recv > 12:
                raise PhotonError("o servidor parou de responder")
            return []
        if not data:
            raise PhotonError("o servidor fechou a conexão")
        if isinstance(data, bytes):
            data = data.decode("utf-8", "replace")
        self.last_recv = time.time()
        msgs = [m for m in decode_frames(data) if isinstance(m, dict)]
        for m in msgs:
            if "res" in m or m.get("evt") == EV_AUTH:
                self.secret = _pairs(m.get("vals")).get(P_SECRET, self.secret)
        return msgs

    def request(self, code, params, timeout=10):
        """Envia uma operacao e espera a resposta. Eventos ficam guardados em inbox."""
        _log("envia op", code, {k: ("***" if k in (P_SECRET, P_APPID) else v) for k, v in params.items()})
        self.op(code, params)
        end = time.time() + timeout
        while time.time() < end:
            msgs = self.recv()
            for i, m in enumerate(msgs):
                if "res" in m and int(m["res"]) == code:
                    self.inbox += msgs[i + 1:]
                    err = int(m.get("err") or 0)
                    if err:
                        _log("op", code, "erro", err, m.get("msg"))
                        raise PhotonError("(op %d, erro %d) " % (code, err) + ERRORS.get(err, "erro %d: %s" % (err, m.get("msg", ""))) + ((" [" + str(m.get("msg")) + "]") if err == 32752 and m.get("msg") else ""), err)
                    return _pairs(m.get("vals"))
                self.inbox.append(m)
        raise PhotonError("o servidor demorou demais para responder")

    def close(self):
        try:
            self.ws.close(timeout=0.5)
        except Exception:
            pass


class PhotonClient:
    """
    Conecta em segundo plano e entra numa sala.

    mode: "quick"  -> partida rapida (sala aleatoria ou cria uma)
          "create" -> cria sala privada com codigo
          "join"   -> entra pelo codigo
    """

    def __init__(self, region, name, look, team_size, mode="quick", code="",
                 app_id=None, name_server=NAME_SERVER):
        self.region, self.name, self.look = region, clean_name(name), int(look)
        self.team_size, self.mode = team_size, mode
        self.code = code.upper()
        self.app_id, self.name_server = app_id or APP_ID, name_server
        self.status = "Conectando..."
        self.t_start = time.time()
        self.variant = 0
        self.error = None
        self.joined = False
        self.my_nr = self.master_nr = 0
        self.players = {}                 # actorNr -> {"name", "look"}
        self._q = queue.Queue()
        self._conn = None
        self._closing = False
        self._thread = None

    @property
    def is_master(self):
        return self.joined and self.my_nr == self.master_nr

    def start(self):
        if websocket is None:
            self.error = "Falta um pacote: rode  pip install websocket-client"
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    # -------------------------------------------- thread de rede
    def _open(self, address):
        conn = _Conn(address, self.app_id)
        self._conn = conn
        if self._closing:
            raise PhotonError("cancelado")
        return conn

    def _enter_room(self):
        """NameServer -> Master -> Game. Devolve a conexao dentro da sala."""
        self.status = "Conectando ao Photon..."
        _log("NameServer", self.app_id, self.region, self.mode)
        ns = self._open(self.name_server)
        res = ns.request(OP_AUTH, {P_APPID: self.app_id, P_VERSION: APP_VERSION, P_REGION: self.region})
        ns.close()
        secret, user = res[P_SECRET], res.get(P_USERID)
        auth = {P_SECRET: secret}

        self.status = "Procurando partida..." if self.mode == "quick" else "Abrindo sala..."
        master = self._open(res[P_ADDRESS])
        master.request(OP_AUTH, auth)

        n, room = self.team_size, ""
        create = self.mode == "create"
        if self.mode == "quick":
            try:
                res = master.request(OP_JOIN_RANDOM, {P_GAMEPROPS: {"n": n, "255": n * 2}})
            except PhotonError as e:
                if e.code != ERR_NO_MATCH:
                    raise
                create = True
        options = {}
        if create:
            room = ("F-" + self.code) if self.mode == "create" else "Q-%08x" % random.getrandbits(32)
            gp = {"255": n * 2, "254": self.mode == "quick", "253": True, "n": n}
            if self.variant < 2:
                gp["250"] = ["n"]              # propriedade listada no lobby (partida rapida)
            options = {P_GAMEPROPS: gp}
            if self.variant == 0:
                options.update({P_CLEANUP: True, P_BROADCAST: True})
            _log("criando sala, variante", self.variant, options)
            res = master.request(OP_CREATE, {P_ROOM: room, **options})
        elif self.mode == "join":
            room = "F-" + self.code
            res = master.request(OP_JOIN, {P_ROOM: room})
        room = res.get(P_ROOM) or room
        address, secret = res[P_ADDRESS], master.secret or secret
        master.close()

        self.status = "Entrando na sala..."
        _log("Master ok, indo para o Game server", address)
        game = self._open(address)
        params = {P_APPID: self.app_id, P_VERSION: APP_VERSION, P_SECRET: secret}
        if user:
            params[P_USERID] = user
        game.request(OP_AUTH, params)
        props = {"255": self.name, "look": self.look}
        join = {P_ROOM: room, P_PLAYERPROPS: props}
        if self.variant == 0:
            join[P_BROADCAST] = True
        if create:
            join.update(options)
            res = game.request(OP_CREATE, join)
        else:
            res = game.request(OP_JOIN, join)

        my_nr = int(res[P_ACTOR])
        game_props = res.get(P_GAMEPROPS) or {}
        others = res.get(P_PLAYERPROPS) or {}
        players = {}
        for nr in res.get(P_ACTORLIST) or [my_nr]:
            p = others.get(str(nr)) or {}
            players[int(nr)] = {"name": clean_name(p.get("255", "")), "look": p.get("look", 0)}
        players[my_nr] = {"name": self.name, "look": self.look}
        master_nr = int(game_props.get("248") or min(players))
        size = int(game_props.get("n", n))
        self._q.put(("joined", my_nr, players, master_nr, size, room))
        return game

    def _run(self):
        try:
            attempt, tried = 0, 0
            while True:
                try:
                    game = self._enter_room()
                    break
                except PhotonError as e:
                    if self._conn:
                        self._conn.close()
                    # App ID que o Photon recusa (plugin/tipo errado): tenta o proximo da lista
                    if e.code == 32752 and self.variant < 2:
                        self.variant += 1          # o Photon recusou algo da criacao da sala: tenta mais simples
                        _log("32752 -> variante", self.variant)
                        continue
                    if e.code in (32767, 32757) and tried < 2:
                        tried += 1
                        _log("trocando App ID", self.app_id)
                        i = PHOTON_APP_IDS.index(self.app_id) if self.app_id in PHOTON_APP_IDS else -1
                        self.app_id = PHOTON_APP_IDS[(i + 1) % len(PHOTON_APP_IDS)]
                        continue
                    # a sala encheu/fechou bem na hora: procura outra
                    attempt += 1
                    if self.mode != "quick" or e.code not in (32764, 32765, 32758) or attempt >= 3:
                        raise
            while not self._closing:
                msgs, game.inbox = game.inbox, []
                for m in msgs + game.recv():
                    if "evt" in m:
                        self._event(game, int(m["evt"]), _pairs(m.get("vals")))
                    elif "res" in m and int(m.get("err") or 0):
                        print("Photon: operação", m.get("res"), "falhou:", m.get("err"), m.get("msg"))
        except Exception as e:
            _log("falha:", repr(e))
            if not self._closing:
                self.error = str(e) if isinstance(e, PhotonError) else "falha de conexão (%s)" % e
        finally:
            if self._conn:
                self._conn.close()

    def _event(self, conn, code, vals):
        nr = int(vals.get(P_ACTOR) or 0)
        if code == EV_JOIN:
            p = vals.get(P_PLAYERPROPS) or {}
            self._q.put(("join", nr, clean_name(p.get("255", "")), p.get("look", 0)))
        elif code == EV_LEAVE:
            self._q.put(("leave", nr, vals.get(P_MASTER)))
        elif code < 200:
            try:
                data = json.loads(vals.get(P_DATA))
            except (TypeError, ValueError):
                return
            self._q.put(("ev", nr, code, data))

    # -------------------------------------------- usado pelo jogo (thread principal)
    def next_event(self):
        """Proximo evento: ("join", nr) | ("leave", nr) | ("ev", nr, codigo, dados) | None."""
        while True:
            try:
                item = self._q.get_nowait()
            except queue.Empty:
                return None
            kind = item[0]
            if kind == "joined":
                _, self.my_nr, players, self.master_nr, self.team_size, self.room = item
                self.players = players
                self.joined = True
                self.status = "Na sala"
                continue
            if kind == "join":
                nr = item[1]
                if nr == self.my_nr:
                    continue
                self.players[nr] = {"name": item[2], "look": item[3]}
                return ("join", nr)
            if kind == "leave":
                nr, master = item[1], item[2]
                self.players.pop(nr, None)
                if master:
                    self.master_nr = int(master)
                elif nr == self.master_nr and self.players:
                    self.master_nr = min(self.players)
                return ("leave", nr)
            return item

    def _send_op(self, code, params):
        if not self.joined or self._closing or self.error:
            return
        try:
            self._conn.op(code, params)
        except Exception as e:
            self.error = "conexão perdida (%s)" % e

    def send(self, code, data, to=None, to_master=False):
        params = {P_CODE: code, P_DATA: json.dumps(data, separators=(",", ":"))}
        if to is not None:
            params[P_ACTORLIST] = [to]
        elif to_master:
            params[P_RECEIVERS] = 2
        self._send_op(OP_RAISE, params)

    def close_room(self):
        """Partida comecou: ninguem novo cai aqui pelo matchmaking."""
        self._send_op(OP_SETPROPS, {P_PROPS: {"253": False}, P_BROADCAST: True})

    def close(self):
        self._send_op(OP_LEAVE, {})
        self._closing = True


# ------------------------------------------------------------------ jogo
class NetBase:
    is_host = True

    def tick(self, game, dt):
        """Chamado todo frame."""
        game.fx_out.clear()
        game.swing_out = None

    def close(self):
        pass


class LocalNet(NetBase):
    pass


def _num(v, lo=-1e6, hi=1e6):
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("numero invalido")
    return max(lo, min(hi, v))


class PhotonNet(NetBase):
    """Sincroniza a partida pela sala do Photon."""

    def __init__(self, client):
        self.c = client
        self._acc = 0.0

    @property
    def is_host(self):
        return self.c.is_master

    def close(self):
        self.c.close()

    def tick(self, game, dt):
        while True:
            ev = self.c.next_event()
            if ev is None:
                break
            try:
                self._handle(game, ev)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
                print("Evento de rede ignorado:", e)
        if self.c.error:
            game.net_error = self.c.error
            return
        if self.c.is_master and not game.is_host:
            game.become_host()
        if game.fx_out:
            if game.is_host and len(self.c.players) > 1:
                self.c.send(EV_FX, game.fx_out)
            game.fx_out.clear()
        if game.swing_out:
            self.c.send(EV_SWING, game.swing_out, to_master=True)
            game.swing_out = None
        self._acc += dt
        if self._acc >= RATE:
            self._acc = min(self._acc - RATE, RATE)
            if not game.is_host:
                self.c.send(EV_STATE, self._state(game.me), to_master=True)
            elif len(self.c.players) > 1:
                self.c.send(EV_SNAP, self._snapshot(game))

    # -------------------------------------------- recebimento
    def _handle(self, game, ev):
        if ev[0] == "leave":
            if self.c.is_master:
                if not game.is_host:
                    game.become_host()
                game.drop_player(ev[1])
            return
        if ev[0] == "join":
            if self.c.is_master:
                p = self.c.players[ev[1]]
                slot = game.add_player(ev[1], p["name"], p["look"])
                if slot is not None:
                    self.c.send(EV_START, {"n": game.n, "roster": game.roster()}, to=ev[1])
                    self.c.send(EV_SLOT, [slot] + game.roster()[slot])
            return
        _, sender, code, data = ev
        from_master = sender == self.c.master_nr
        if code == EV_SNAP and from_master and not game.is_host:
            self._apply_snapshot(game, data)
        elif code == EV_FX and from_master and not game.is_host:
            for fx in data:
                game.apply_fx(str(fx[0]), *fx[1:])
        elif code == EV_SLOT and from_master and not game.is_host:
            game.set_slot(int(data[0]), int(data[1]), clean_name(data[2]), data[3])
        elif code == EV_STATE and game.is_host:
            self._apply_state(game, sender, data)
        elif code == EV_SWING and game.is_host:
            epoch, x, y, z, ang = data
            a = game.actor_of(sender)
            if a and a.epoch == int(epoch):
                game.remote_swing(a, _num(x, 0, 100), _num(y, 0, 100), _num(z, 0, 5), _num(ang))

    # -------------------------------------------- estado
    @staticmethod
    def _state(a):
        return [a.epoch, round(a.x, 2), round(a.y, 2), round(a.z, 2), round(a.a, 3),
                int(a.moving), round(a.slide_t, 2)]

    @staticmethod
    def _apply_state(game, sender, data):
        epoch, x, y, z, ang, moving, slide = data
        a = game.actor_of(sender)
        if not a or a.epoch != int(epoch) or a.dead_t > 0:
            return
        a.tx, a.ty = _num(x, 1, 100), _num(y, 1, 100)
        a.tz, a.ta = _num(z, 0, 5), _num(ang)
        a.moving = bool(moving)
        a.slide_t = _num(slide, 0, 1)

    @staticmethod
    def _snapshot(g):
        acts = [[round(a.x, 2), round(a.y, 2), round(a.z, 2), round(a.a, 3), a.hp, round(a.dead_t, 2),
                 a.epoch, (1 if a.has_flag else 0) | (2 if a.moving else 0),
                 round(a.slide_t, 2), round(a.swing_t, 2)] for a in g.actors]
        flags = [[round(f.x, 2), round(f.y, 2), g.actors.index(f.carrier) if f.carrier else -1,
                  int(f.at_home)] for f in g.flags]
        return {"a": acts, "f": flags, "s": g.score, "st": g.state, "tm": round(g.timer, 2),
                "tl": round(g.time_left, 2), "sd": int(g.sudden), "w": g.winner,
                "sc": g.actors.index(g.scorer) if g.scorer else -1}

    @staticmethod
    def _apply_snapshot(g, s):
        state = s["st"]
        if state not in ("intro", "play", "rend", "done") or len(s["a"]) != len(g.actors):
            return
        if state == "intro" and g.state != "intro":
            g.my_killer = None
        g.state, g.timer = state, _num(s["tm"], 0, 60)
        g.time_left, g.sudden = _num(s["tl"], 0, 3600), bool(s["sd"])
        g.score = [int(s["s"][0]), int(s["s"][1])]
        g.winner = None if s["w"] is None else int(s["w"]) & 1
        sc = int(s["sc"])
        g.scorer = g.actors[sc] if 0 <= sc < len(g.actors) else None
        for a, row in zip(g.actors, s["a"]):
            x, y, z, ang, hp, dead, epoch, bits, slide, swing = row
            x, y, ang = _num(x, 0, 100), _num(y, 0, 100), _num(ang)
            if int(epoch) != a.epoch:            # renasceu / nova rodada
                a.reset_motion(x, y, ang)
                a.epoch = int(epoch)
            a.hp, a.dead_t = int(_num(hp, 0, 100)), _num(dead, 0, 10)
            a.has_flag = bool(int(bits) & 1)
            if a is g.me:
                continue
            a.tx, a.ty, a.tz, a.ta = x, y, _num(z, 0, 5), ang
            a.moving = bool(int(bits) & 2)
            a.slide_t = _num(slide, 0, 1)
            if _num(swing, 0, 1) > a.swing_t + 0.05:
                a.swing_t = _num(swing, 0, 1)
        for f, row in zip(g.flags, s["f"]):
            x, y, c, home = row
            c = int(c)
            f.carrier = g.actors[c] if 0 <= c < len(g.actors) else None
            f.x, f.y, f.at_home = _num(x, 0, 100), _num(y, 0, 100), bool(home)
