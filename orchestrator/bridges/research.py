"""Research Platform : API HTTP-MCP sur :8001 (`/mcp/*`). Voir `Research Platform/MCP_DOCUMENTATION.md`."""

from __future__ import annotations

import ast

from .. import httpclient as httpx
from . import cached, safe

BASE = "http://127.0.0.1:8001"
TIMEOUT = 8.0


# Fenêtres de lecture, communes à la vue Recherche et au digest (l'UI affiche ces valeurs, pas des libellés figés)
WINDOWS = {"top_hours": 24, "institutional_days": 3, "board_days": 7, "latest_days": 2, "latest_n": 10}


def _get(path: str, **params) -> dict:
    r = httpx.get(f"{BASE}{path}", params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _list(v) -> list:
    """La recherche arXiv renvoie parfois une liste sérialisée en chaîne (« ['Equities'] »)."""
    if isinstance(v, str):
        try:
            v = ast.literal_eval(v)
        except (ValueError, SyntaxError):
            return [v] if v else []
    return list(v or [])


def _paper(p: dict) -> dict:
    return {
        "ref": p.get("ref"),
        "title": p.get("title"),
        "source": p.get("institution") or p.get("source"),
        "category": p.get("category"),
        "zone": p.get("zone"),
        "published": p.get("published_date"),
        "sentiment": p.get("sentiment_label"),
        "impact": p.get("impact_score"),
        "url": p.get("source_url"),
        "pdf": p.get("pdf_url"),
    }


@safe
@cached(120, swr=1800)
def overview() -> dict:
    stats = _get("/mcp/get_stats", horizon_days=1)
    health = _get("/mcp/platform_health")
    return {
        "ok": True,
        "total": stats.get("total"),
        "in_24h": stats.get("in_window"),
        "with_full_text": stats.get("with_full_text"),
        "sentiment": stats.get("sentiment"),
        "health": {"overall": health.get("overall"), "counts": health.get("counts"),
                   "zones": health.get("zones_summary")},
        "failing": [
            {"name": s["name"], "status": s["status"], "days_since_last": s.get("days_since_last"),
             "error": s.get("last_error"), "fix": s.get("fix")}
            for s in health.get("sources", []) if s.get("status") == "error"
        ][:25],
    }


@safe
@cached(180, swr=1800)
def top_papers(hours: int = 24, limit: int = 12) -> dict:
    days = max(1, round(hours / 24))
    d = _get("/mcp/papers_search", horizon_days=days, sort="impact", limit=limit)
    return {"ok": True, "total": d.get("total"), "papers": [_paper(p) for p in d.get("papers", [])]}


@safe
@cached(120, swr=1800)
def latest(limit: int = 10, days: int = 2) -> dict:
    """Dernières publications ingérées, toutes catégories, par date."""
    d = _get("/mcp/papers_search", horizon_days=days, sort="date", limit=limit)
    return {"ok": True, "total": d.get("total"), "papers": [_paper(p) for p in d.get("papers", [])]}


@safe
@cached(300, swr=1800)
def institutional(days: int = 3, limit: int = 12) -> dict:
    """Publications des banques centrales, multilatérales et académiques : les « PDF » de la plateforme."""
    d = _get("/mcp/papers_search", horizon_days=days, sort="date", limit=limit,
             categories=["central_bank", "multilateral", "academic"])
    return {"ok": True, "total": d.get("total"), "papers": [_paper(p) for p in d.get("papers", [])]}


@safe
@cached(1800, swr=1800)
def arxiv_latest(limit: int = 10) -> dict:
    d = _get("/mcp/quant_search", sort="date", limit=limit)
    papers = []
    for p in d.get("papers", []):
        aid = p.get("id", "")
        papers.append({
            "id": aid,
            "title": p.get("title"),
            "authors": p.get("authors"),
            "published": p.get("published") or p.get("updated"),
            "url": p.get("abs_url") or f"https://arxiv.org/abs/{aid}",
            "pdf": p.get("pdf_url") or f"https://arxiv.org/pdf/{aid}",
            "category": p.get("primary_cat"),
            "tags": _list(p.get("strategies")) + _list(p.get("assets")) + _list(p.get("methods")),
        })
    return {"ok": True, "query": d.get("query"), "papers": papers}


@safe
@cached(600, swr=1800)
def board(days: int = 7) -> dict:
    d = _get("/mcp/get_board", days=days)
    return {"ok": True, "global": d.get("global_indicator"),
            "blocs": [{k: b.get(k) for k in ("bloc", "count", "score", "regime", "positive", "negative")}
                      for b in d.get("blocs", [])]}


@safe
@cached(300, swr=1800)
def macro_board(days: int = 14) -> dict:
    """Tableau de faits macro datés par zone (`/api/macro/board`)."""
    d = _get("/api/macro/board", days=days)
    return {
        "ok": True,
        "window_days": d.get("window_days", days),
        "generated_utc": d.get("generated_utc"),
        "facts_in_window": d.get("facts_in_window"),
        "rows": d.get("rows") if isinstance(d.get("rows"), list) else [],
    }


@safe
@cached(600, swr=1800)
def events(limit: int = 10) -> dict:
    d = _get("/mcp/get_events", limit=limit)
    return {"ok": True, "error": d.get("error"), "events": d.get("events", [])}


@safe
def ingest() -> dict:
    r = httpx.post(f"{BASE}/mcp/ingest_trigger", timeout=TIMEOUT)
    r.raise_for_status()
    return {"ok": True, "result": r.json()}


CATALOG_HOURS = 24  # fenêtre par défaut du catalogue d'articles (le daily lit 24 h, le weekly 168 h)
CATALOG_TIMEOUT = 60.0  # le catalogue calcule les embeddings des nouveaux articles à la demande


def _catalog_params(hours: int, min_score: float | None, types: str | None, zone: str | None, collapse: bool) -> dict:
    p: dict = {"hours": max(1, min(int(hours), 24 * 14)), "collapse": str(bool(collapse)).lower()}
    if min_score is not None:
        p["min_score"] = min_score
    if types:
        p["types"] = types
    if zone:
        p["zone"] = zone
    return p


@safe
@cached(300, swr=1800)
def articles(hours: int = CATALOG_HOURS, min_score: float | None = None, types: str | None = None,
             zone: str | None = None, collapse: bool = False) -> dict:
    """Catalogue des articles (`/mcp/articles_catalog`) : classement Qwen, type, zones, accès au texte, doublons."""
    r = httpx.get(f"{BASE}/mcp/articles_catalog", timeout=CATALOG_TIMEOUT,
                  params={**_catalog_params(hours, min_score, types, zone, collapse), "format": "json"})
    r.raise_for_status()
    d = r.json()
    return {"ok": True, "window": d.get("window"), "filters": d.get("filters"), "coverage": d.get("coverage"),
            "count": d.get("count"), "articles": d.get("articles") if isinstance(d.get("articles"), list) else [],
            "method": d.get("method")}


@safe
def articles_csv(hours: int = CATALOG_HOURS, min_score: float | None = None, types: str | None = None,
                 zone: str | None = None, collapse: bool = False) -> dict:
    """Même catalogue en CSV (rank, ref, score, type, themes, zones, assets, access, … , title, url), tel quel."""
    r = httpx.get(f"{BASE}/mcp/articles_catalog", timeout=CATALOG_TIMEOUT,
                  params={**_catalog_params(hours, min_score, types, zone, collapse), "format": "csv"})
    r.raise_for_status()
    return {"ok": True, "csv": r.text, "rows": max(0, r.text.count("\n") - 1)}


@safe
def search(q: str = "", days: int = 30, limit: int = 25) -> dict:
    """Recherche d'articles (`/mcp/papers_search`) pour la palette des cartes causales : réf, titre, source, date, lien."""
    params = {"horizon_days": max(1, min(int(days), 365)), "sort": "date" if not q else "impact",
              "limit": max(1, min(int(limit), 60))}
    if q.strip():
        params["q"] = q.strip()[:200]
    d = _get("/mcp/papers_search", **params)
    papers = d.get("papers", []) if isinstance(d, dict) else d
    return {"ok": True, "papers": [{"ref": p.get("ref"), "title": p.get("title"), "source": p.get("source"),
                                    "url": p.get("source_url"), "published": p.get("published_date"),
                                    "zones": p.get("area") or [], "impact": p.get("impact_score"),
                                    "depth": p.get("content_depth")} for p in papers or []]}


@safe
def cite(ref: str) -> dict:
    """Fiche d'un article (`/mcp/cite`) : titre, source, date, lien d'origine. Sert à résoudre une source RP-xxxxxxxx."""
    d = _get("/mcp/cite", paper_id=ref)
    return {"ok": True, "ref": d.get("ref") or ref, "title": d.get("title"), "url": d.get("url"),
            "source": d.get("source"), "published": d.get("published_date")}
