"""Veille Horacle sur un VPS Windows (Honor, OVHCloud) : le bot Telegram répond quand le Mac est fermé.

Bibliothèque standard seulement (Python 3.11+ déjà installé pour `mt5_positions.py`). Déployée et configurée par
l'orchestrateur du Mac (`orchestrator/sentinel.py`) dans `C:\\HoracleVPS\\sentinel\\`, lancée au démarrage par une tâche
planifiée Windows.

Qui répond au bot ? Un seul lecteur Telegram à la fois (getUpdates refuse deux lecteurs). Priorité : le Mac (0), puis
Honor (1), puis OVH (2). Chaque membre envoie un battement aux autres toutes les 30 s par Tailscale ; une veille
prend la main quand aucun membre plus prioritaire n'a battu depuis `stale_s` secondes, et la rend dès qu'il revient.

Liaison entre les nœuds : petit serveur HTTP sur l'adresse Tailscale du VPS (port 8790), jeton partagé obligatoire :

- GET  /health    état de la veille (rôle, battements reçus) ;
- GET  /snapshot  positions MT5 du nœud (`mt5_positions.py`, cache 20 s) ;
- POST /heartbeat {"from": "mac" | id, "ts"} battement d'un membre.

En veille active : commandes /positions, /status, /vps, /mobile, /help ; notification des ouvertures et clôtures de positions
de tous les nœuds. Lecture seule : aucune commande ne touche MT5.
"""

from __future__ import annotations

import json
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"
LOG = HERE / "sentinel.log"
PROBE = Path(r"C:\HoracleVPS\scripts\mt5_positions.py")
BRIEF = HERE / "brief.json"
BEAT_S = 30
SNAP_TTL = 20
WATCH_S = 60
MAC_PRIORITY = 0

_lock = threading.Lock()
_beats: dict[str, float] = {}  # membre → dernier battement reçu (epoch)
_snap: dict = {"at": 0.0, "data": None}
_all: dict = {"at": 0.0, "data": None}
_brief: dict = {"data": None, "at": None}
_state = {"leader": False, "since": None, "offset": None, "known": None, "started": time.time(), "handled": 0,
          "last_error": None}


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n"
    try:
        if LOG.exists() and LOG.stat().st_size > 2_000_000:
            LOG.replace(LOG.with_suffix(".old.log"))
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass


def load_cfg() -> dict:
    c = json.loads(CONFIG.read_text(encoding="utf-8"))
    c.setdefault("stale_s", 150)
    c.setdefault("listen_port", 8790)
    c.setdefault("peers", [])
    c.setdefault("announce", True)
    return c


CFG: dict = load_cfg() if CONFIG.exists() else {}  # vide à l'import des tests


# ── HTTP entre nœuds ─────────────────────────────────────────────────────────────────────────────────────
def _req(url: str, data: dict | None = None, timeout: float = 10.0) -> dict:
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, method="POST" if body else "GET",
                               headers={"Content-Type": "application/json", "X-Horacle-Token": CFG["token"]})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def local_snapshot() -> dict:
    with _lock:
        if _snap["data"] is not None and time.time() - _snap["at"] < SNAP_TTL:
            return _snap["data"]
    try:
        out = subprocess.run([sys.executable, str(PROBE)], capture_output=True, text=True, timeout=60, check=False)
        data = json.loads((out.stdout or "").strip().splitlines()[-1])
    except Exception as e:
        data = {"ok": False, "error": f"sonde MT5 : {type(e).__name__}: {e}", "instances": [], "positions": []}
    data["node"] = CFG["node_id"]
    data["label"] = CFG.get("label") or CFG["node_id"]
    with _lock:
        _snap.update(at=time.time(), data=data)
    return data


DENIED_HTML = """<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Horacle</title>
<body style="font:15px -apple-system,system-ui,sans-serif;max-width:420px;margin:48px auto;padding:0 20px;line-height:1.5">
<b style="letter-spacing:.12em">HORACLE</b><p>Lien de lecture requis.</p>
<p>Ouvre le lien complet reçu sur Telegram (il se termine par <code>/m?k=…</code>). Une fois ouvert, ce téléphone
est reconnu un an et l'adresse courte suffit.</p>
<p style="color:#6e6e73">Sur le Mac : Trading › VPS › Connexion › « Envoyer les liens sur Telegram ».</p></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # pas de journal HTTP sur la console
        pass

    def _send(self, code: int, obj: dict) -> None:
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _auth(self) -> bool:
        if self.headers.get("X-Horacle-Token") != CFG["token"]:
            self._send(403, {"ok": False, "error": "jeton refusé"})
            return False
        return True

    def _send_html(self, html: str, cookie: str | None = None, code: int = 200) -> None:
        b = html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie:
            self.send_header("Set-Cookie", f"hk={cookie}; Max-Age=31536000; Path=/m; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(b)

    def _mobile(self, url) -> None:
        """Page mobile en lecture seule : jeton de lecture dans l'adresse (une fois) puis cookie."""
        q = urllib.parse.parse_qs(url.query)
        given = (q.get("k") or [""])[0]
        cookie = ""
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "hk":
                cookie = v
        vt = CFG.get("view_token") or ""
        if not vt or vt not in (given, cookie):
            log(f"page mobile refusée : {url.path} ({'jeton faux' if given else 'sans jeton ni cookie'})")
            if url.path == "/m/data":
                self._send(403, {"ok": False, "error": "lien de lecture requis"})
            else:
                self._send_html(DENIED_HTML, code=403)
            return
        if url.path == "/m/data":
            self._send(200, mobile_data())
        elif given != vt:
            # Reconnu par le cookie : le jeton revient dans l'adresse, pour que « Sur l'écran d'accueil » garde
            # un lien complet (l'app de l'écran d'accueil a ses propres cookies, vides au premier lancement).
            self._redirect(f"/m?k={vt}")
        else:
            self._send_html(MOBILE_HTML, cookie=vt)

    def _redirect(self, to: str) -> None:
        self.send_response(302)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path in ("/m", "/m/", "/m/data"):
            self._mobile(url)
            return
        if url.path in ("/m/icon.png", "/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/m/manifest.json"):
            png = url.path.endswith(".png")
            body = ICON_PNG if png else MANIFEST.encode()
            self.send_response(200)
            self.send_header("Content-Type", "image/png" if png else "application/manifest+json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=86400")
            self.end_headers()
            self.wfile.write(body)
            return
        if url.path not in ("/health", "/snapshot"):
            # Adresse tapée à la main (racine, /m oublié) : vers la page mobile, jeton éventuel conservé
            self._redirect("/m" + (f"?{url.query}" if url.query else ""))
            return
        if not self._auth():
            return
        if self.path == "/health":
            self._send(200, health())
        elif self.path == "/snapshot":
            self._send(200, local_snapshot())
        else:
            self._send(404, {"ok": False})

    def do_POST(self):
        if not self._auth():
            return
        if self.path != "/heartbeat":
            self._send(404, {"ok": False})
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(min(n, 300_000)) or b"{}")
            who = str(d.get("from") or "")[:20]
        except (ValueError, json.JSONDecodeError):
            self._send(400, {"ok": False})
            return
        if who and who != CFG["node_id"]:
            with _lock:
                _beats[who] = time.time()
        if who == "mac" and isinstance(d.get("brief"), dict):
            set_brief(d["brief"])
        self._send(200, health())


def priority(member: str) -> int:
    if member == "mac":
        return MAC_PRIORITY
    for p in CFG["peers"]:
        if p["id"] == member:
            return int(p["priority"])
    return 99


def ages() -> dict[str, float | None]:
    now = time.time()
    with _lock:
        b = dict(_beats)
    members = ["mac", *[p["id"] for p in CFG["peers"]]]
    return {m: (round(now - b[m], 1) if m in b else None) for m in members}


def should_lead() -> bool:
    """Vrai si aucun membre plus prioritaire n'a battu depuis stale_s."""
    mine = int(CFG["priority"])
    for m, age in ages().items():
        if priority(m) < mine and age is not None and age <= CFG["stale_s"]:
            return False
    # au démarrage, laisser aux autres le temps de se manifester
    return time.time() - _state["started"] > CFG["stale_s"]


def health() -> dict:
    return {"ok": True, "node": CFG["node_id"], "label": CFG.get("label"), "priority": CFG["priority"],
            "leader": _state["leader"], "leader_since": _state["since"], "beats_age_s": ages(),
            "handled": _state["handled"], "last_error": _state["last_error"], "version": 1, "now": time.time()}


# ── Telegram ─────────────────────────────────────────────────────────────────────────────────────────────
_primed = {"at": 0.0}


def prime_roots() -> None:
    """Fait établir une connexion par Windows (SChannel) : il télécharge alors la racine manquante dans son magasin,
    que Python lit ensuite. Au plus une fois toutes les 10 min."""
    if time.time() - _primed["at"] < 600:
        return
    _primed["at"] = time.time()
    ps = "try { Invoke-WebRequest -UseBasicParsing -Uri 'https://api.telegram.org' -TimeoutSec 15 | Out-Null } catch {}"
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=40, check=False)
    log("magasin de certificats Windows amorcé (api.telegram.org)")


def tg(method: str, params: dict, timeout: float = 15.0) -> dict:
    url = f"https://api.telegram.org/bot{CFG['bot_token']}/{method}"
    r = urllib.request.Request(url, data=json.dumps(params).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        if not isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
            raise
        prime_roots()
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))


def send(text: str, silent: bool = False) -> None:
    try:
        tg("sendMessage", {"chat_id": CFG["chat_id"], "text": text[:4000], "disable_notification": silent})
    except Exception as e:
        log(f"envoi Telegram : {e}")


def set_brief(b: dict) -> None:
    """Infos importantes envoyées par le Mac (Aujourd'hui, alertes, publications) : gardées pour la page mobile."""
    with _lock:
        _brief.update(data=b, at=time.time())
    try:
        BRIEF.write_text(json.dumps({"at": _brief["at"], "data": b}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def load_brief() -> None:
    try:
        d = json.loads(BRIEF.read_text(encoding="utf-8"))
        _brief.update(data=d.get("data"), at=d.get("at"))
    except (OSError, ValueError):
        pass


def all_snapshots_cached() -> list[dict]:
    with _lock:
        if _all["data"] is not None and time.time() - _all["at"] < SNAP_TTL:
            return _all["data"]
    data = all_snapshots()
    with _lock:
        _all.update(at=time.time(), data=data)
    return data


def mirrors() -> list[dict]:
    """Liens de la page mobile sur chaque veille (celle-ci d'abord) : si l'une tombe, l'autre répond."""
    vt = CFG.get("view_token") or ""
    me = {"label": CFG.get("label") or CFG.get("node_id"), "host": CFG.get("bind"), "port": CFG.get("listen_port")}
    nodes = [me, *[{"label": p.get("label") or p["id"], "host": p["host"], "port": p.get("port", CFG.get("listen_port"))}
                   for p in CFG.get("peers") or []]]
    return [{"label": n["label"], "url": f"http://{n['host']}:{n['port']}/m?k={vt}"} for n in nodes if n["host"] and vt]


def text_mobile() -> str:
    links = mirrors()
    if not links:
        return "Page mobile indisponible : pas de jeton de lecture dans la configuration de la veille."
    lines = [f"{m['label']}{' (secours)' if i else ''} : {m['url']}" for i, m in enumerate(links)]
    return ("Horacle mobile, lecture seule, via Tailscale :\n" + "\n".join(lines)
            + "\nSur iPhone : ouvrir le premier lien dans Safari, puis Partager › Sur l'écran d'accueil. "
              "Le second sert si le premier serveur ne répond pas.")


def _png(size: int = 180) -> bytes:
    """Icône de l'écran d'accueil : carré blanc sur fond noir (la marque de la barre Horacle), sans dépendance."""
    import struct
    import zlib
    a, b = size * 3 // 8, size * 5 // 8
    rows = b"".join(b"\x00" + b"".join(b"\xff\xff\xff" if a <= x < b and a <= y < b else b"\x00\x00\x00"
                                        for x in range(size)) for y in range(size))

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


ICON_PNG = _png()
MANIFEST = json.dumps({"name": "Horacle", "short_name": "Horacle", "display": "standalone",
                       "background_color": "#000000", "theme_color": "#000000",
                       "icons": [{"src": "/m/icon.png", "sizes": "180x180", "type": "image/png"}]})


def mobile_data() -> dict:
    """Comptes, positions et infos importantes, à plat pour la page mobile. Chiffres de MT5 tels quels."""
    accounts, positions, offline = [], [], []
    for s in all_snapshots_cached():
        if not s.get("instances"):
            offline.append({"label": s.get("label"), "error": str(s.get("error") or "")[:120]})
            continue
        for inst in s["instances"]:
            acc, term, today = inst.get("account") or {}, inst.get("terminal") or {}, inst.get("today") or {}
            accounts.append({"node": s.get("label"), "login": acc.get("login"), "type": acc.get("account_type"),
                             "currency": acc.get("currency") or "USD", "balance": acc.get("balance"),
                             "equity": acc.get("equity"), "floating": acc.get("profit"),
                             "realized_today": today.get("realized_pnl"), "opened": today.get("opened_count"),
                             "closed": today.get("closed_count"), "connected": term.get("connected"),
                             "autotrading": term.get("trade_allowed"), "ok": inst.get("ok"),
                             "error": None if inst.get("ok") else str(inst.get("error") or "")[:120]})
            for p in inst.get("positions") or []:
                positions.append({"node": s.get("label"), "login": acc.get("login"), **{k: p.get(k) for k in (
                    "symbol", "type", "volume", "price_open", "price_current", "sl", "tp", "profit", "time", "ticket")}})
    with _lock:
        brief, brief_at = _brief["data"], _brief["at"]
    return {"ok": True, "node": CFG["node_id"], "label": CFG.get("label"), "leader": _state["leader"], "mac": mac_txt(),
            "mirrors": mirrors(),
            "now": time.time(), "accounts": accounts, "positions": positions, "offline": offline,
            "totals": {"equity": sum(float(a["equity"] or 0) for a in accounts),
                       "balance": sum(float(a["balance"] or 0) for a in accounts),
                       "floating": sum(float(p["profit"] or 0) for p in positions), "n_positions": len(positions)},
            "by_type": by_type(accounts, positions),
            "brief": brief, "brief_age_s": None if brief_at is None else round(time.time() - brief_at)}


def by_type(accounts: list[dict], positions: list[dict]) -> list[dict]:
    """Totaux séparés par nature de compte : additionner un compte démo et un compte réel ne veut rien dire."""
    out = {}
    kind = {a["login"]: a.get("type") or "—" for a in accounts}
    for a in accounts:
        t = out.setdefault(a.get("type") or "—", {"type": a.get("type") or "—", "equity": 0.0, "balance": 0.0, "floating": 0.0,
                                                   "realized_today": 0.0, "n_accounts": 0, "n_positions": 0})
        t["equity"] += float(a["equity"] or 0)
        t["balance"] += float(a["balance"] or 0)
        t["realized_today"] += float(a["realized_today"] or 0)
        t["n_accounts"] += 1
    for p in positions:
        t = out.get(kind.get(p["login"], "—"))
        if t:
            t["floating"] += float(p["profit"] or 0)
            t["n_positions"] += 1
    return sorted(out.values(), key=lambda t: (t["type"] != "Réel", t["type"]))


def all_snapshots() -> list[dict]:
    snaps = [local_snapshot()]
    for p in CFG["peers"]:
        try:
            s = _req(f"http://{p['host']}:{p.get('port', CFG['listen_port'])}/snapshot", timeout=70)
        except Exception as e:
            s = {"ok": False, "error": f"injoignable ({type(e).__name__})", "instances": [], "positions": []}
        s.setdefault("node", p["id"])
        s.setdefault("label", p.get("label") or p["id"])
        snaps.append(s)
    return snaps


def _money(x) -> str:
    return f"{float(x or 0):,.2f}".replace(",", " ")


def text_positions(snaps: list[dict]) -> str:
    n = sum(len(s.get("positions") or []) for s in snaps)
    pnl = sum(float(p.get("profit") or 0) for s in snaps for p in s.get("positions") or [])
    out = [f"Positions (veille {CFG.get('label')}) · {n} ouverte(s) · PnL {pnl:+.2f} $"]
    for s in snaps:
        if not s.get("ok") and not s.get("instances"):
            out.append(f"\n{s.get('label')} : hors ligne ({str(s.get('error') or '—')[:80]})")
            continue
        for inst in s.get("instances") or []:
            acc = inst.get("account") or {}
            pos = inst.get("positions") or []
            out.append(f"\n{s.get('label')} #{acc.get('login', '—')} {acc.get('account_type', '')} · équité {_money(acc.get('equity'))} $")
            if not inst.get("ok"):
                out.append(f"  instance en erreur : {str(inst.get('error') or '—')[:80]}")
            elif not pos:
                out.append("  aucune position")
            for p in pos[:10]:
                out.append(f"  {p['symbol']} {p['type']} {p['volume']} @ {p['price_open']} → {p['price_current']} | "
                           f"{float(p.get('profit') or 0):+.2f} $ (#{p['ticket']})")
    return "\n".join(out)


def text_status(snaps: list[dict]) -> str:
    out = [f"Statut (veille {CFG.get('label')}, Mac {mac_txt()})"]
    for s in snaps:
        if not s.get("instances"):
            out.append(f"\n{s.get('label')} : {'hors ligne' if not s.get('ok') else 'aucun MT5'} ({str(s.get('error') or '—')[:80]})")
            continue
        for inst in s["instances"]:
            acc, term = inst.get("account") or {}, inst.get("terminal") or {}
            today = inst.get("today") or {}
            out.append(f"\n{s.get('label')} #{acc.get('login', '—')} {acc.get('account_type', '')}\n"
                       f"  Solde {_money(acc.get('balance'))} $ · Équité {_money(acc.get('equity'))} $ · Flottant {float(acc.get('profit') or 0):+.2f} $\n"
                       f"  Broker {'OK' if term.get('connected') else 'OFF'} · AutoTrading {'OUI' if term.get('trade_allowed') else 'NON'}"
                       f" · Jour {today.get('opened_count', 0)}/{today.get('closed_count', 0)} ({float(today.get('realized_pnl') or 0):+.2f} $)")
    return "\n".join(out)


def mac_txt() -> str:
    a = ages().get("mac")
    return "jamais vu" if a is None else f"silencieux depuis {int(a // 60)} min" if a > CFG["stale_s"] else "en ligne"


def text_vps() -> str:
    out = [f"Veille {CFG.get('label')} (priorité {CFG['priority']}) · {'active' if _state['leader'] else 'en attente'}",
           f"Mac : {mac_txt()}"]
    for p in CFG["peers"]:
        try:
            h = _req(f"http://{p['host']}:{p.get('port', CFG['listen_port'])}/health", timeout=8)
            out.append(f"{p.get('label') or p['id']} : joignable · veille {'active' if h.get('leader') else 'en attente'}")
        except Exception as e:
            out.append(f"{p.get('label') or p['id']} : injoignable ({type(e).__name__})")
    return "\n".join(out)


HELP = ("Mode veille : le Mac est fermé, les serveurs répondent.\n"
        "/positions · positions de tous les comptes\n/status · soldes, broker, AutoTrading\n"
        "/vps · état de la veille et des nœuds\n/mobile · liens de la page mobile\n/help · cette aide\n"
        "Les autres commandes (backtests, logs, écosystème, redémarrage MT5) attendent le retour du Mac.")


def handle(text: str) -> str | None:
    cmd = (text or "").strip().split(maxsplit=1)
    if not cmd:
        return None
    c = cmd[0].split("@")[0].lower().lstrip("/")
    if c in ("positions", "pos", "position"):
        return text_positions(all_snapshots())
    if c in ("status", "start", "statut", "ftmo", "trades", "today"):
        return text_status(all_snapshots())
    if c == "vps":
        return text_vps()
    if c in ("mobile", "lien", "liens", "app"):
        return text_mobile()
    if c in ("help", "aide"):
        return HELP
    if c in ("backtests", "jobs", "logs", "ea", "ecosystem", "services", "apply", "restart_mt5", "mute", "temp"):
        return f"/{c} indisponible en veille : le Mac est {mac_txt()}. Disponibles : /positions /status /vps /mobile /help"
    return None


def poll_once() -> None:
    params = {"timeout": 20, "allowed_updates": ["message"]}
    if _state["offset"] is not None:
        params["offset"] = _state["offset"]
    d = tg("getUpdates", params, timeout=35)
    for u in d.get("result") or []:
        _state["offset"] = int(u["update_id"]) + 1
        msg = u.get("message") or {}
        if str((msg.get("chat") or {}).get("id")) != str(CFG["chat_id"]):
            continue
        if time.time() - float(msg.get("date") or 0) > 600:
            continue  # message ancien : laissé sans réponse
        reply = handle(msg.get("text") or "")
        if reply:
            send(reply)
            _state["handled"] += 1


def release() -> None:
    """Confirme les messages lus avant de rendre la main : le Mac ne les reçoit pas une seconde fois."""
    if _state["offset"] is not None:
        try:
            tg("getUpdates", {"offset": _state["offset"], "timeout": 0}, timeout=10)
        except Exception as e:
            log(f"confirmation avant passage de main : {e}")
    _state.update(leader=False, since=None, known=None)
    log("veille rendue : un membre prioritaire est revenu")


def telegram_loop() -> None:
    while True:
        try:
            lead = should_lead()
            if lead and not _state["leader"]:
                _state.update(leader=True, since=time.time(), offset=None, known=None)
                log("veille prise : aucun membre prioritaire ne bat")
                if CFG["announce"]:
                    send(f"Veille {CFG.get('label')} : le Mac est {mac_txt()}, je réponds au bot. /help", silent=True)
            elif not lead and _state["leader"]:
                release()
            if _state["leader"]:
                poll_once()
                _state["last_error"] = None
            else:
                time.sleep(5)
        except urllib.error.HTTPError as e:
            _state["last_error"] = f"Telegram HTTP {e.code}"
            time.sleep(10 if e.code == 409 else 5)  # 409 : un autre lecteur (le Mac qui se réveille)
        except Exception as e:
            _state["last_error"] = f"{type(e).__name__}: {e}"
            log(f"boucle Telegram : {e}")
            time.sleep(5)


def watch_loop() -> None:
    """En veille active : notifie ouvertures et clôtures de positions sur tous les nœuds."""
    while True:
        time.sleep(WATCH_S)
        if not _state["leader"]:
            continue
        try:
            snaps = all_snapshots()
            cur = {}
            for s in snaps:
                if not s.get("instances"):
                    continue  # nœud injoignable : ne pas conclure à des clôtures
                for p in s.get("positions") or []:
                    cur[f"{s['node']}:{p.get('account_login')}:{p['ticket']}"] = (s.get("label"), p)
            known = _state["known"]
            reachable = {s["node"] for s in snaps if s.get("instances")}
            if known is not None:
                for k, (lab, p) in cur.items():
                    if k not in known:
                        send(f"Ouverture · {lab} #{p.get('account_login')} : {p['symbol']} {p['type']} {p['volume']} @ {p['price_open']}"
                             f" · SL {p.get('sl') or '—'} / TP {p.get('tp') or '—'} (veille)")
                for k, (lab, p) in known.items():
                    if k not in cur and k.split(":")[0] in reachable:
                        send(f"Clôture · {lab} #{p.get('account_login')} : {p['symbol']} {p['type']} {p['volume']}"
                             f" · dernier PnL {float(p.get('profit') or 0):+.2f} $ (veille)")
            _state["known"] = cur
        except Exception as e:
            log(f"surveillance : {e}")


def beat_loop() -> None:
    while True:
        for p in CFG["peers"]:
            try:
                _req(f"http://{p['host']}:{p.get('port', CFG['listen_port'])}/heartbeat",
                     {"from": CFG["node_id"], "ts": time.time(), "leader": _state["leader"]}, timeout=8)
            except Exception:  # noqa: S110 - pair éteint : son silence est l'information
                pass
        time.sleep(BEAT_S)


MOBILE_HTML = (HERE / "mobile.html").read_text(encoding="utf-8") if (HERE / "mobile.html").exists() else "<p>mobile.html absent</p>"


def main() -> None:
    load_brief()
    log(f"démarrage veille {CFG['node_id']} (priorité {CFG['priority']}, écoute {CFG['bind']}:{CFG['listen_port']})")
    srv = ThreadingHTTPServer((CFG["bind"], int(CFG["listen_port"])), Handler)
    for fn in (beat_loop, telegram_loop, watch_loop):
        threading.Thread(target=fn, daemon=True).start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
