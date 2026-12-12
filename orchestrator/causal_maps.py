"""Cartes causales de Macro Research › Recherche macro.

Format : JSON Canvas 1.0 (jsoncanvas.org, celui d'Obsidian) ; le sens macro vit sous la clé `horacle` de chaque
nœud et de chaque flèche, que les autres lecteurs JSON Canvas ignorent.

- nœud `text` : `horacle.kind` = variable (un taux, un écart, un flux), instrument (EURUSD), note (pense-bête) ;
  `horacle.state` = up | down | flat (ce que l'on observe ou suppose) ;
- nœud `link` : une source (article `[RP-xxxxxxxx]`, page web, lien interne `#macro/theses/EURUSD`) ;
- nœud `file` : une image déposée (`/api/maps/assets/<nom>`) ;
- nœud `group` : un cadre qui range des nœuds ;
- flèche : `horacle.sign` = "+" (varie dans le même sens) | "-" (sens contraire) | absent (simple renvoi, sans
  causalité) ; `mechanism` (le canal en mots), `proof` = valide | documente | hypothese, `refs` (RP-…, model:EF,
  model:M3v4, url), `horizon` (texte libre : « 1-3 mois »).

La propagation suit les flèches signées depuis un ou plusieurs chocs : le signe d'un chemin est le produit des
signes, sa force est celle de son maillon le plus faible. Deux chemins de signes opposés vers un même nœud le
rendent « ambigu » : la carte montre le conflit au lieu de le trancher par un veto.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import defaultdict
from pathlib import Path

from . import analysis_engine, store
from .registry import DATA_DIR

ASSETS = DATA_DIR / "maps_assets"
NODE_TYPES = ("text", "link", "file", "group")
KINDS = ("variable", "instrument", "note", "source", "image", "group")
STATES = ("up", "down", "flat")
SIGNS = ("+", "-")
PROOFS = ("valide", "documente", "hypothese")  # du plus fort au plus faible
PROOF_LABEL = {"valide": "validé", "documente": "documenté", "hypothese": "hypothèse"}
SIDES = ("top", "right", "bottom", "left")
COLORS = re.compile(r"^(#[0-9a-fA-F]{6}|[1-6])$")
REF = re.compile(r"RP-[0-9a-f]{8}")
IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
MAX_NODES, MAX_EDGES, MAX_TEXT = 400, 800, 4000
# résolution d'une source RP-xxxxxxxx (lien d'origine, titre) : posée par main.py (Research Platform), absente en test
RESOLVER = None


class Invalid(ValueError):
    """Carte refusée : le message dit quoi corriger."""


# ---------------------------------------------------------------- validation


def _int(v, name: str, lo: int = -100000, hi: int = 100000) -> int:
    try:
        x = round(float(v))
    except (TypeError, ValueError):
        raise Invalid(f"{name} : nombre attendu") from None
    return max(lo, min(hi, x))


def _str(v, n: int = MAX_TEXT) -> str:
    return str(v if v is not None else "")[:n]


def _url_ok(u: str) -> bool:
    u = u.strip()
    return bool(re.match(r"^(https?://|#|/api/maps/assets/)", u) or REF.fullmatch(u))


def normalize(doc: dict) -> dict:
    """Valide et nettoie une carte (JSON Canvas + `horacle`). Lève Invalid avec un message lisible."""
    if not isinstance(doc, dict):
        raise Invalid("la carte doit être un objet {nodes, edges}")
    nodes_in, edges_in = doc.get("nodes") or [], doc.get("edges") or []
    if not isinstance(nodes_in, list) or not isinstance(edges_in, list):
        raise Invalid("nodes et edges doivent être des listes")
    if len(nodes_in) > MAX_NODES or len(edges_in) > MAX_EDGES:
        raise Invalid(f"au plus {MAX_NODES} nœuds et {MAX_EDGES} flèches")
    nodes, ids = [], set()
    for i, n in enumerate(nodes_in):
        if not isinstance(n, dict):
            raise Invalid(f"nœud {i} : objet attendu")
        nid = _str(n.get("id") or uuid.uuid4().hex[:12], 64)
        if nid in ids:
            raise Invalid(f"identifiant de nœud en double : {nid}")
        ids.add(nid)
        typ = n.get("type") or "text"
        if typ not in NODE_TYPES:
            raise Invalid(f"nœud {nid} : type {typ!r} (text, link, file, group)")
        out = {"id": nid, "type": typ, "x": _int(n.get("x", 0), "x"), "y": _int(n.get("y", 0), "y"),
               "width": _int(n.get("width", 220), "width", 40, 4000), "height": _int(n.get("height", 70), "height", 30, 4000)}
        if n.get("color") and COLORS.match(str(n["color"])):
            out["color"] = str(n["color"])
        h = n.get("horacle") if isinstance(n.get("horacle"), dict) else {}
        hh: dict = {}
        if typ == "text":
            out["text"] = _str(n.get("text"))
            kind = h.get("kind") or "variable"
            if kind not in ("variable", "instrument", "note"):
                raise Invalid(f"nœud {nid} : kind {kind!r} (variable, instrument, note)")
            hh["kind"] = kind
            if h.get("state") in STATES:
                hh["state"] = h["state"]
            # maillon vivant : fait du Hub lu par le moteur d'analyse, état affirmé ou seuil confronté au réel
            try:
                b = analysis_engine.norm_bind(h.get("bind"), nid)
                x = analysis_engine.norm_expect(h.get("expect"), nid)
            except analysis_engine.Invalid as e:
                raise Invalid(str(e)) from None
            if b and kind != "note":
                hh["bind"] = b
                if x:
                    hh["expect"] = x
        elif typ == "link":
            url = _str(n.get("url"), 1000).strip()
            if not _url_ok(url):
                raise Invalid(f"nœud {nid} : lien http(s), interne (#…) ou RP-xxxxxxxx attendu")
            out["url"] = url
            hh["kind"] = "source"
            if h.get("title"):
                hh["title"] = _str(h["title"], 300)
            m = REF.search(url) or REF.search(str(h.get("ref") or ""))
            if m:
                hh["ref"] = m.group(0)
        elif typ == "file":
            f = _str(n.get("file"), 300)
            if not re.fullmatch(r"/api/maps/assets/[0-9a-f]{16}\.[a-z]{3,4}", f):
                raise Invalid(f"nœud {nid} : image déposée par /api/maps/assets attendue")
            out["file"] = f
            hh["kind"] = "image"
        else:
            out["label"] = _str(n.get("label"), 200)
            hh["kind"] = "group"
        if h.get("note"):
            hh["note"] = _str(h["note"], 1000)
        if h.get("link") and _url_ok(str(h["link"])):
            hh["link"] = _str(h["link"], 1000)
        out["horacle"] = hh
        nodes.append(out)
    edges, eids = [], set()
    for i, e in enumerate(edges_in):
        if not isinstance(e, dict):
            raise Invalid(f"flèche {i} : objet attendu")
        eid = _str(e.get("id") or uuid.uuid4().hex[:12], 64)
        if eid in eids:
            raise Invalid(f"identifiant de flèche en double : {eid}")
        eids.add(eid)
        a, b = e.get("fromNode"), e.get("toNode")
        if a not in ids or b not in ids:
            raise Invalid(f"flèche {eid} : fromNode et toNode doivent désigner des nœuds de la carte")
        if a == b:
            raise Invalid(f"flèche {eid} : un nœud ne peut pas pointer sur lui-même")
        out = {"id": eid, "fromNode": a, "toNode": b, "toEnd": "arrow" if e.get("toEnd", "arrow") != "none" else "none"}
        for k in ("fromSide", "toSide"):
            if e.get(k) in SIDES:
                out[k] = e[k]
        h = e.get("horacle") if isinstance(e.get("horacle"), dict) else {}
        hh = {}
        if h.get("sign") in SIGNS:
            hh["sign"] = h["sign"]
            hh["proof"] = h.get("proof") if h.get("proof") in PROOFS else "hypothese"
        if h.get("mechanism"):
            hh["mechanism"] = _str(h["mechanism"], 300)
        if h.get("horizon"):
            hh["horizon"] = _str(h["horizon"], 40)
        refs = h.get("refs") or []
        if isinstance(refs, str):
            refs = [r for r in re.split(r"[\s,;]+", refs) if r]
        hh["refs"] = [_str(r, 300) for r in refs if isinstance(r, str) and r.strip()][:12]
        out["horacle"] = hh
        out["label"] = edge_label(hh) or _str(e.get("label"), 200)
        if e.get("color") and COLORS.match(str(e["color"])):
            out["color"] = str(e["color"])
        edges.append(out)
    res = {"nodes": nodes, "edges": edges}
    try:
        meta = analysis_engine.norm_meta(doc.get("analysis"))
    except analysis_engine.Invalid as e:
        raise Invalid(str(e)) from None
    if meta:
        meta["invalidation_nodes"] = [x for x in meta["invalidation_nodes"] if x in ids]
        res["analysis"] = meta
    return res


def edge_label(h: dict) -> str:
    """Libellé affiché d'une flèche : signe puis mécanisme."""
    s = {"+": "+", "-": "−"}.get(h.get("sign") or "", "")
    return " ".join(x for x in (s, h.get("mechanism") or "") if x).strip()


# ---------------------------------------------------------------- lecture


def _plain(t: str, n: int = 140) -> str:
    t = re.sub(r"[#*_`>\[\]]", "", t or "").replace("\n", " ").strip()
    return t[:n] + ("…" if len(t) > n else "")


def node_name(n: dict) -> str:
    if n["type"] == "text":
        return _plain(n.get("text", ""), 80) or n["id"]
    if n["type"] == "link":
        return n["horacle"].get("title") or n["horacle"].get("ref") or n.get("url", "")
    if n["type"] == "file":
        return "image " + n["id"]
    return n.get("label") or n["id"]


ARROW = {"up": "↑", "down": "↓", "flat": "="}


def to_text(doc: dict, title: str = "", meta: dict | None = None) -> str:
    """Rendu lisible par un LLM : variables, chaînes causales, sources, notes et boucles de rétroaction."""
    nodes = {n["id"]: n for n in doc["nodes"]}
    groups = [n for n in doc["nodes"] if n["type"] == "group"]

    def group_of(n):
        for g in groups:
            if g is not n and g["x"] <= n["x"] and g["y"] <= n["y"] and n["x"] + n["width"] <= g["x"] + g["width"] \
                    and n["y"] + n["height"] <= g["y"] + g["height"]:
                return g.get("label") or g["id"]
        return ""

    out = []
    if title:
        m = meta or {}
        out.append(f"Carte « {title} »" + (f" (v{m['version']}, mise à jour {m.get('updated_at', '')[:16]})" if m.get("version") else ""))
        if m.get("summary"):
            out.append(f"Résumé : {m['summary']}")
        if m.get("thesis"):
            out.append(f"Thèse liée : {m['thesis']}")
    var = [n for n in doc["nodes"] if n["type"] == "text" and n["horacle"].get("kind") in ("variable", "instrument")]
    if var:
        out.append("Variables :")
        for n in var:
            st = ARROW.get(n["horacle"].get("state", ""), "")
            g = group_of(n)
            out.append(f"- [{n['id']}] {node_name(n)}" + (" (instrument)" if n["horacle"]["kind"] == "instrument" else "")
                       + (f" état {st}" if st else "") + (f" · groupe {g}" if g else ""))
    causal = [e for e in doc["edges"] if e["horacle"].get("sign")]
    if causal:
        out.append("Liens causaux (A —signe→ B : si A monte, B monte (+) ou baisse (−)) :")
        for e in causal:
            h = e["horacle"]
            a, b = nodes[e["fromNode"]], nodes[e["toNode"]]
            extra = [PROOF_LABEL[h["proof"]]] + (h.get("refs") or []) + ([h["horizon"]] if h.get("horizon") else [])
            out.append(f"- {node_name(a)} —({'+' if h['sign'] == '+' else '−'})→ {node_name(b)}"
                       + (f" : {h['mechanism']}" if h.get("mechanism") else "") + f" [{' · '.join(extra)}]")
    plain = [e for e in doc["edges"] if not e["horacle"].get("sign")]
    if plain:
        out.append("Renvois (sans causalité) :")
        for e in plain:
            out.append(f"- {node_name(nodes[e['fromNode']])} → {node_name(nodes[e['toNode']])}"
                       + (f" : {e['label']}" if e.get("label") else ""))
    src = [n for n in doc["nodes"] if n["type"] == "link"]
    if src:
        out.append("Sources :")
        for n in src:
            ref = n["horacle"].get("ref")
            out.append(f"- {('[' + ref + '] ') if ref else ''}{n['horacle'].get('title') or ''} {n['url']}".strip())
    notes = [n for n in doc["nodes"] if n["type"] == "text" and n["horacle"].get("kind") == "note"]
    if notes:
        out.append("Notes :")
        out += [f"- {_plain(n.get('text', ''), 400)}" for n in notes]
    imgs = [n for n in doc["nodes"] if n["type"] == "file"]
    if imgs:
        out.append(f"Images : {len(imgs)} ({', '.join(n['file'] for n in imgs[:6])})")
    loops = feedback_loops(doc)
    if loops:
        out.append("Boucles de rétroaction :")
        for lp in loops[:8]:
            out.append(f"- {'renforcement' if lp['type'] == 'R' else 'équilibrage'} : {' → '.join(lp['names'])}")
    return "\n".join(out)


def _graph(doc: dict):
    g = defaultdict(list)
    for e in doc["edges"]:
        if e["horacle"].get("sign"):
            g[e["fromNode"]].append(e)
    return g


def feedback_loops(doc: dict, max_len: int = 6) -> list[dict]:
    """Cycles signés (R = renforcement si le produit des signes est +, B = équilibrage sinon)."""
    g, nodes, seen, loops = _graph(doc), {n["id"]: n for n in doc["nodes"]}, set(), []

    def walk(start, cur, path, sign):
        if len(path) > max_len:
            return
        for e in g.get(cur, []):
            s = sign * (1 if e["horacle"]["sign"] == "+" else -1)
            nxt = e["toNode"]
            if nxt == start:
                key = frozenset(path)
                if key not in seen:
                    seen.add(key)
                    loops.append({"type": "R" if s > 0 else "B", "nodes": path[:],
                                  "names": [node_name(nodes[x]) for x in path + [start]]})
            elif nxt not in path and nxt > start:
                walk(start, nxt, path + [nxt], s)

    for nid in sorted(g):
        walk(nid, nid, [nid], 1)
    return loops


def propagate(doc: dict, shocks: dict[str, int], max_depth: int = 8) -> dict:
    """Effet d'un ou plusieurs chocs (+1 hausse, -1 baisse) le long des flèches signées.

    Chaque nœud atteint reçoit ses chemins (signe = produit des signes, force = maillon le plus faible) ; sa
    direction est nette si tous les chemins concordent, « ambigu » sinon, avec la force des deux camps."""
    nodes, g = {n["id"]: n for n in doc["nodes"]}, _graph(doc)
    rank = {p: i for i, p in enumerate(PROOFS)}
    paths = defaultdict(list)

    def walk(cur, sign, trail, weakest, depth):
        if depth >= max_depth:
            return
        for e in g.get(cur, []):
            nxt = e["toNode"]
            if nxt in trail:
                continue
            s = sign * (1 if e["horacle"]["sign"] == "+" else -1)
            p = e["horacle"].get("proof", "hypothese")
            w = p if rank[p] > rank[weakest] else weakest
            t = trail + [nxt]
            paths[nxt].append({"sign": s, "weakest": w, "nodes": t, "names": [node_name(nodes[x]) for x in t],
                               "edges": len(t) - 1})
            walk(nxt, s, t, w, depth + 1)

    for nid, s in shocks.items():
        walk(nid, 1 if s > 0 else -1, [nid], "valide", 0)
    result = {}
    for nid, ps in paths.items():
        if nid in shocks:
            continue
        up = [p for p in ps if p["sign"] > 0]
        dn = [p for p in ps if p["sign"] < 0]
        best = lambda xs: min((rank[p["weakest"]] for p in xs), default=None)
        if up and dn:
            d = "ambigu"
        else:
            d = "up" if up else "down"
        bu, bd = best(up), best(dn)
        result[nid] = {"name": node_name(nodes[nid]), "direction": d, "kind": nodes[nid]["horacle"].get("kind"),
                       "up_paths": len(up), "down_paths": len(dn),
                       "strongest_up": PROOFS[bu] if bu is not None else None,
                       "strongest_down": PROOFS[bd] if bd is not None else None,
                       "paths": sorted(ps, key=lambda p: (rank[p["weakest"]], p["edges"]))[:6]}
    return {"shocks": {k: ("up" if v > 0 else "down") for k, v in shocks.items()},
            "nodes": result,
            "instruments": {k: v for k, v in result.items() if v["kind"] == "instrument"}}


# ---------------------------------------------------------------- édition par opérations (agents)


def _find(doc: dict, key: str) -> dict | None:
    key = str(key or "").strip()
    for n in doc["nodes"]:
        if n["id"] == key:
            return n
    low = key.lower()
    for n in doc["nodes"]:
        if node_name(n).lower() == low:
            return n
    return None


def _place(doc: dict, near: dict | None, w: int, h: int) -> tuple[int, int]:
    """Position libre : à droite du nœud voisin s'il y en a un, sinon sous la carte."""
    occ = [(n["x"], n["y"], n["width"], n["height"]) for n in doc["nodes"] if n["type"] != "group"]

    def free(x, y):
        return all(x + w + 30 <= ox or ox + ow + 30 <= x or y + h + 24 <= oy or oy + oh + 24 <= y for ox, oy, ow, oh in occ)

    if near:
        x0, y0 = near["x"] + near["width"] + 120, near["y"]
    else:
        x0 = 0
        y0 = max((y + hh for _, y, _, hh in occ), default=-120) + 60
    for k in range(60):
        for dy in (0, 1, -1):
            y = y0 + dy * (k * (h + 30))
            if free(x0, y):
                return x0, y
        if not near:
            break
    return x0, y0 + 60 * 61


def apply_ops(doc: dict, ops: list[dict]) -> tuple[dict, list[str]]:
    """Applique des opérations d'agent à une carte, sans coordonnées à fournir.

    add_node {label, kind=variable|instrument|note, state, near, text, url (→ nœud source), title, id}
    add_edge {from, to, sign, mechanism, proof, refs, horizon}  (from/to = id ou libellé exact)
    update_node {id|label, label, state, kind, text, url, title}
    update_edge {id | from+to, sign, mechanism, proof, refs, horizon}
    remove {id|label}  (un nœud emporte ses flèches)
    add_node / update_node acceptent aussi bind {type, symbol|code|ccy|zone, h, field, q} (maillon vivant, fait du Hub)
    et expect {op, value} ; bind: null retire la liaison.
    set_analysis {question, trigger, priced, measure, expressions, horizon_date, invalidation, invalidation_nodes, base_rate, status} : la fiche
    """
    doc = json.loads(json.dumps(doc))
    log = []
    for i, op in enumerate(ops or []):
        kind = op.get("op")
        if kind == "add_node":
            near = _find(doc, op.get("near")) if op.get("near") else None
            if op.get("url"):
                url, title, ref = str(op["url"]).strip(), op.get("title") or op.get("label") or "", None
                if REF.fullmatch(url) and RESOLVER:  # RP-xxxxxxxx → lien d'origine et titre, la réf reste attachée
                    ref, info = url, RESOLVER(url) or {}
                    if info.get("ok") is not False and info.get("url"):
                        url, title = info["url"], title or info.get("title") or ""
                n = {"id": op.get("id") or uuid.uuid4().hex[:12], "type": "link", "url": url, "width": 260, "height": 80,
                     "horacle": {"kind": "source", "title": title, **({"ref": ref} if ref else {})}}
            else:
                k = op.get("kind") or "variable"
                text = op.get("text") or op.get("label") or ""
                n = {"id": op.get("id") or uuid.uuid4().hex[:12], "type": "text", "text": text,
                     "width": 240 if k != "note" else 260, "height": 70 if k != "note" else 110,
                     "horacle": {"kind": k, **({"state": op["state"]} if op.get("state") in STATES else {}),
                                 **({"bind": op["bind"]} if op.get("bind") else {}),
                                 **({"expect": op["expect"]} if op.get("expect") else {})}}
                if k == "note":
                    n["color"] = "3"
            if _find(doc, n["id"]):
                raise Invalid(f"op {i} : le nœud {n['id']} existe déjà")
            n["x"], n["y"] = _place(doc, near, n["width"], n["height"])
            doc["nodes"].append(n)
            log.append(f"nœud ajouté {n['id']} : {node_name(normalize({'nodes': [n], 'edges': []})['nodes'][0])}")
        elif kind == "add_edge":
            a, b = _find(doc, op.get("from")), _find(doc, op.get("to"))
            if not a or not b:
                raise Invalid(f"op {i} : from/to introuvable ({op.get('from')!r} → {op.get('to')!r})")
            h = {k: op[k] for k in ("sign", "mechanism", "proof", "refs", "horizon") if op.get(k) is not None}
            e = {"id": op.get("id") or uuid.uuid4().hex[:12], "fromNode": a["id"], "toNode": b["id"], "horacle": h}
            doc["edges"].append(e)
            log.append(f"flèche ajoutée {e['id']} : {node_name(a)} → {node_name(b)}")
        elif kind == "update_node":
            n = _find(doc, op.get("id") or op.get("label_match") or op.get("match"))
            if not n:
                raise Invalid(f"op {i} : nœud introuvable")
            h = n.setdefault("horacle", {})
            if op.get("label") is not None and n["type"] == "text":
                n["text"] = op["label"]
            if op.get("text") is not None and n["type"] == "text":
                n["text"] = op["text"]
            if op.get("label") is not None and n["type"] == "group":
                n["label"] = op["label"]
            if op.get("url") and n["type"] == "link":
                n["url"] = op["url"]
            if op.get("title") is not None:
                h["title"] = op["title"]
            if "state" in op:
                if op["state"] in STATES:
                    h["state"] = op["state"]
                else:
                    h.pop("state", None)
            if op.get("kind") in ("variable", "instrument", "note") and n["type"] == "text":
                h["kind"] = op["kind"]
            for k in ("bind", "expect"):
                if k in op:
                    if op[k] in (None, "", {}):
                        h.pop(k, None)
                    else:
                        h[k] = op[k]
            log.append(f"nœud modifié {n['id']}")
        elif kind == "update_edge":
            e = next((x for x in doc["edges"] if x["id"] == op.get("id")), None)
            if not e and op.get("from") and op.get("to"):
                a, b = _find(doc, op["from"]), _find(doc, op["to"])
                e = next((x for x in doc["edges"] if a and b and x["fromNode"] == a["id"] and x["toNode"] == b["id"]), None)
            if not e:
                raise Invalid(f"op {i} : flèche introuvable")
            h = e.setdefault("horacle", {})
            for k in ("sign", "mechanism", "proof", "refs", "horizon"):
                if k in op:
                    if op[k] in (None, ""):
                        h.pop(k, None)
                    else:
                        h[k] = op[k]
            log.append(f"flèche modifiée {e['id']}")
        elif kind == "set_analysis":
            cur = dict(doc.get("analysis") or {})
            cur.update({k: v for k, v in op.items() if k != "op"})
            doc["analysis"] = cur
            log.append("fiche de l'analyse mise à jour")
        elif kind == "remove":
            key = op.get("id") or op.get("label")
            n = _find(doc, key)
            if n:
                doc["nodes"] = [x for x in doc["nodes"] if x is not n]
                doc["edges"] = [x for x in doc["edges"] if n["id"] not in (x["fromNode"], x["toNode"])]
                log.append(f"nœud retiré {n['id']}")
            else:
                before = len(doc["edges"])
                doc["edges"] = [x for x in doc["edges"] if x["id"] != key]
                if len(doc["edges"]) == before:
                    raise Invalid(f"op {i} : rien à retirer pour {key!r}")
                log.append(f"flèche retirée {key}")
        else:
            raise Invalid(f"op {i} : op inconnue {kind!r} (add_node, add_edge, update_node, update_edge, set_analysis, remove)")
    return normalize(doc), log


# ---------------------------------------------------------------- stockage


def _row(r, full: bool = True) -> dict:
    d = {k: r[k] for k in ("id", "title", "summary", "thesis", "version", "author", "created_at", "updated_at")}
    d["tags"] = json.loads(r["tags"] or "[]")
    doc = json.loads(r["doc"])
    d["counts"] = {"nodes": len(doc["nodes"]), "edges": len(doc["edges"]),
                   "causal": sum(1 for e in doc["edges"] if e.get("horacle", {}).get("sign"))}
    if full:
        d["doc"] = doc
    return d


def list_maps(q: str = "", thesis: str = "", docs: bool = False) -> dict:
    sql, args = "SELECT * FROM causal_maps WHERE archived=0", []
    if thesis:
        sql += " AND upper(thesis)=upper(?)"
        args.append(thesis)
    with store._connect() as con:
        rows = [_row(r, full=docs) for r in con.execute(sql + " ORDER BY updated_at DESC", args)]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in (r["title"] + " " + (r["summary"] or "") + " " + " ".join(r["tags"]) + " "
                                          + (r["thesis"] or "")).lower()]
    return {"ok": True, "maps": rows}


def get_map(mid: str) -> dict | None:
    with store._connect() as con:
        r = con.execute("SELECT * FROM causal_maps WHERE id=? AND archived=0", (mid,)).fetchone()
    return _row(r) if r else None


def save_map(body: dict, mid: str | None = None) -> dict:
    """Crée ou remplace une carte. `version` (si fourni) doit être la version courante : sinon conflit (409)."""
    title = _str(body.get("title"), 160).strip()
    doc = normalize(body.get("doc") or {"nodes": [], "edges": []})
    now = store.now_utc()
    tags = body.get("tags") or []
    if isinstance(tags, str):
        tags = [t for t in re.split(r"[,;]\s*", tags) if t]
    tags = [_str(t, 40) for t in tags][:12]
    author = _str(body.get("author") or "léo", 40)
    with store._LOCK, store._connect() as con:
        cur = con.execute("SELECT * FROM causal_maps WHERE id=?", (mid,)).fetchone() if mid else None
        if mid and not cur:
            raise KeyError(mid)
        if cur:
            exp = body.get("version")
            if exp is not None and int(exp) != cur["version"]:
                raise ConflictError(cur["version"])
            ver = cur["version"] + 1
            con.execute("UPDATE causal_maps SET title=?, summary=?, thesis=?, tags=?, doc=?, version=?, author=?, updated_at=? "
                        "WHERE id=?",
                        (title or cur["title"], _str(body["summary"], 600) if "summary" in body else cur["summary"],
                         _str(body["thesis"], 80) if "thesis" in body else cur["thesis"],
                         json.dumps(tags) if "tags" in body else cur["tags"], json.dumps(doc, ensure_ascii=False),
                         ver, author, now, mid))
        else:
            if not title:
                raise Invalid("titre requis")
            mid = uuid.uuid4().hex[:10]
            ver = 1
            con.execute("INSERT INTO causal_maps(id,title,summary,thesis,tags,doc,version,author,created_at,updated_at,archived) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,0)",
                        (mid, title, _str(body.get("summary"), 600), _str(body.get("thesis"), 80) or None, json.dumps(tags),
                         json.dumps(doc, ensure_ascii=False), ver, author, now, now))
        con.execute("INSERT OR REPLACE INTO causal_map_versions(map_id,version,doc,author,note,created_at) VALUES (?,?,?,?,?,?)",
                    (mid, ver, json.dumps(doc, ensure_ascii=False), author, _str(body.get("note"), 300), now))
        # on garde les 60 dernières versions
        con.execute("DELETE FROM causal_map_versions WHERE map_id=? AND version<=?", (mid, ver - 60))
    return get_map(mid)


class ConflictError(Exception):
    def __init__(self, current: int):
        super().__init__(f"la carte a changé entre-temps (version courante {current}) : relire puis réessayer")
        self.current = current


def archive_map(mid: str) -> bool:
    with store._LOCK, store._connect() as con:
        return con.execute("UPDATE causal_maps SET archived=1, updated_at=? WHERE id=?", (store.now_utc(), mid)).rowcount > 0


def versions(mid: str) -> list[dict]:
    with store._connect() as con:
        return [{"version": r["version"], "author": r["author"], "note": r["note"], "created_at": r["created_at"]}
                for r in con.execute("SELECT version,author,note,created_at FROM causal_map_versions WHERE map_id=? "
                                     "ORDER BY version DESC", (mid,))]


def version_doc(mid: str, ver: int) -> dict | None:
    with store._connect() as con:
        r = con.execute("SELECT doc FROM causal_map_versions WHERE map_id=? AND version=?", (mid, ver)).fetchone()
    return json.loads(r["doc"]) if r else None


def edit(mid: str, ops: list[dict], author: str = "agent", note: str = "", version: int | None = None) -> dict:
    m = get_map(mid)
    if not m:
        raise KeyError(mid)
    doc, log = apply_ops(m["doc"], ops)
    saved = save_map({"doc": doc, "author": author, "note": note or "; ".join(log)[:300],
                      "version": m["version"] if version is None else version}, mid)
    return {"ok": True, "map": saved, "log": log}


def save_asset(name: str, data: bytes) -> str:
    ext = Path(name or "").suffix.lower()
    if ext not in IMG_EXT:
        raise Invalid(f"image attendue ({', '.join(sorted(IMG_EXT))})")
    if len(data) > 8 * 1024 * 1024:
        raise Invalid("image trop lourde (8 Mo au plus)")
    if ext == ".jpeg":
        ext = ".jpg"
    h = hashlib.sha256(data).hexdigest()[:16]
    ASSETS.mkdir(parents=True, exist_ok=True)
    p = ASSETS / f"{h}{ext}"
    if not p.exists():
        p.write_bytes(data)
    return f"/api/maps/assets/{p.name}"


def asset_path(name: str) -> Path | None:
    if not re.fullmatch(r"[0-9a-f]{16}\.(png|jpg|gif|webp|svg)", name or ""):
        return None
    p = ASSETS / name
    return p if p.exists() else None
