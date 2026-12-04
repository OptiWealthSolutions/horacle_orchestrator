"""Hub Learning & PolyGlot FR -> EN/ES dans Horacle Orchestrator.

Stocke les sujets, évaluations SRS et vocabulaire dans `data/orchestrator.db`
(tables `polyglot_articles`, `polyglot_evaluations`, `polyglot_vocab`) sans jamais
toucher à `horacle.db`. Fait le lien avec Productivité et Apply Tracker pour
constituer un hub évolutif.
"""

from __future__ import annotations

import json
import logging
import random
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import httpx

from . import store

log = logging.getLogger("orchestrator.learning")

SRS_INTERVALS = (7, 30, 90, 180, 365)
DAILY_LIMIT = 3
LEGACY_CONTENT_PATH = (
    Path.home() / "Projets" / "horacle_ecosystem" / "legacy" / "learning_polyglot" / "content.json"
)
WIKI_UA = "HoracleOrchestrator/1.0 (https://github.com/OptiWealthSolutions; personal learning hub)"
_ALLOWED_WIKI_HOST_RE = re.compile(r"^(fr|en|es)\.wikipedia\.org$", re.IGNORECASE)


def build_prompts(title: str, why_to_read: str = "") -> tuple[str, str]:
    ctx = f" — {why_to_read}" if why_to_read else ""
    base = (
        f"Sujet : {title}{ctx}\n\n"
        "Règles :\n"
        "1. Phrases courtes et naturelles. Une seule question à la fois.\n"
        "2. Quand je fais une erreur, reformule ma phrase de façon idiomatique puis explique brièvement la correction en français.\n"
        "3. Challenge mes arguments avec rigueur intellectuelle.\n"
        "4. Commence par me demander mon avis ou ce que j'ai retenu de ce sujet."
    )
    en = f"Tu es un partenaire de conversation et d'entretien en anglais (finance/culture). Tu parles uniquement en EN.\n\n{base}"
    es = f"Tu es un partenaire de conversation en espagnol. Tu parles uniquement en ES.\n\n{base}"
    return en, es


# Nouveau lot de sujets (macro, finance quant, géopolitique, histoire monétaire, IA, philo)
CURATED_NEW_TOPICS: list[dict] = [
    {
        "title": "Dilemme de Triffin",
        "domain": "Macroéconomie",
        "importance": "Essentiel",
        "why_to_read": "Pourquoi la monnaie de réserve mondiale porte une contradiction structurelle entre liquidité et confiance.",
        "fr": "Dilemme_de_Triffin", "en": "Triffin_dilemma", "es": "Dilema_de_Triffin",
    },
    {
        "title": "Accords de Bretton Woods",
        "domain": "Histoire monétaire",
        "importance": "Essentiel",
        "why_to_read": "L'architecture monétaire d'après-guerre, l'étalon-or-dollar et la rupture de 1971.",
        "fr": "Accords_de_Bretton_Woods", "en": "Bretton_Woods_system", "es": "Acuerdos_de_Bretton_Woods",
    },
    {
        "title": "Hypothèse des marchés efficients",
        "domain": "Finance Quant",
        "importance": "Essentiel",
        "why_to_read": "Les limites théoriques d'Eugene Fama face aux anomalies comportementales et au trading systématique.",
        "fr": "Hypothèse_des_marchés_financiers_efficients", "en": "Efficient-market_hypothesis", "es": "Hipótesis_del_mercado_eficiente",
    },
    {
        "title": "Modèle Black-Scholes",
        "domain": "Finance Quant",
        "importance": "Essentiel",
        "why_to_read": "L'équation fondamentale du pricing d'options et ses hypothèses de volatilité constante.",
        "fr": "Modèle_Black-Scholes", "en": "Black–Scholes_model", "es": "Modelo_de_Black-Scholes",
    },
    {
        "title": "Opération de portage (Carry Trade)",
        "domain": "Macroéconomie",
        "importance": "Essentiel",
        "why_to_read": "Comment les différentiels de taux (USD/JPY) déclenchent des débouclages violents de volatilité.",
        "fr": "Portage_(finance)", "en": "Carry_(investment)", "es": "Carry_trade",
    },
    {
        "title": "Répression financière",
        "domain": "Macroéconomie",
        "importance": "Essentiel",
        "why_to_read": "Comment les États réduisent la dette réelle via taux bas réglementés et inflation modérée.",
        "fr": "Répression_financière", "en": "Financial_repression", "es": "Represión_financiera",
    },
    {
        "title": "Courbe de Phillips",
        "domain": "Macroéconomie",
        "importance": "Solide",
        "why_to_read": "L'arbitrage inflation/chômage et pourquoi il se brise lors des chocs d'offre.",
        "fr": "Courbe_de_Phillips", "en": "Phillips_curve", "es": "Curva_de_Phillips",
    },
    {
        "title": "Krach de 1929",
        "domain": "Histoire monétaire",
        "importance": "Essentiel",
        "why_to_read": "Mécanique d'un levier excessif, déflation par la dette et erreurs initiales de la Fed.",
        "fr": "Krach_de_1929", "en": "Wall_Street_crash_of_1929", "es": "Crac_del_29",
    },
    {
        "title": "Crise des subprimes",
        "domain": "Histoire monétaire",
        "importance": "Essentiel",
        "why_to_read": "Titrisation, corrélation des défauts et risque systémique bancaire en 2008.",
        "fr": "Crise_des_subprimes", "en": "Subprime_mortgage_crisis", "es": "Crisis_de_las_hipotecas_subprime",
    },
    {
        "title": "Théorème de Bayes",
        "domain": "Sciences & Maths",
        "importance": "Essentiel",
        "why_to_read": "Mettre à jour ses croyances face à de nouvelles données : cœur du quant et de la décision.",
        "fr": "Théorème_de_Bayes", "en": "Bayes'_theorem", "es": "Teorema_de_Bayes",
    },
    {
        "title": "Critère de Kelly",
        "domain": "Finance Quant",
        "importance": "Essentiel",
        "why_to_read": "Optimiser le sizing des positions pour maximiser la croissance géométrique sans ruine.",
        "fr": "Formule_de_Kelly", "en": "Kelly_criterion", "es": "Criterio_de_Kelly",
    },
    {
        "title": "Dilemme du prisonnier",
        "domain": "Sciences & Maths",
        "importance": "Solide",
        "why_to_read": "Théorie des jeux : pourquoi la rationalité individuelle produit souvent un équilibre sous-optimal.",
        "fr": "Dilemme_du_prisonnier", "en": "Prisoner's_dilemma", "es": "Dilema_del_prisionero",
    },
    {
        "title": "Détroit d'Ormuz",
        "domain": "Géopolitique",
        "importance": "Essentiel",
        "why_to_read": "Goulot d'étranglement énergétique mondial et impact direct sur le brut et l'inflation.",
        "fr": "Détroit_d'Ormuz", "en": "Strait_of_Hormuz", "es": "Estrecho_de_Ormuz",
    },
    {
        "title": "Nouvelle route de la soie",
        "domain": "Géopolitique",
        "importance": "Solide",
        "why_to_read": "Stratégie d'infrastructures chinoise, corridors commerciaux et dette souveraine émergente.",
        "fr": "Nouvelle_route_de_la_soie", "en": "Belt_and_Road_Initiative", "es": "Iniciativa_de_la_Franja_y_la_Ruta",
    },
    {
        "title": "TSMC et la géopolitique des semi-conducteurs",
        "domain": "Géopolitique",
        "importance": "Essentiel",
        "why_to_read": "Concentration industrielle taïwanaise au cœur de la rivalité technologique sino-américaine.",
        "fr": "TSMC", "en": "TSMC", "es": "TSMC",
    },
    {
        "title": "Réalisme (relations internationales)",
        "domain": "Géopolitique",
        "importance": "Solide",
        "why_to_read": "Comprendre l'anarchie internationale, l'équilibre des puissances et les réflexes des États.",
        "fr": "Réalisme_(relations_internationales)", "en": "Realism_(international_relations)", "es": "Realismo_en_relaciones_internacionales",
    },
    {
        "title": "Architecture Transformer (IA)",
        "domain": "Techno & IA",
        "importance": "Essentiel",
        "why_to_read": "Comment l'auto-attention a rendu possibles les grands modèles de langage modernes.",
        "fr": "Transformeur_(apprentissage_automatique)", "en": "Transformer_(deep_learning_architecture)", "es": "Transformer_(modelo_de_aprendizaje_automático)",
    },
    {
        "title": "Alignement de l'intelligence artificielle",
        "domain": "Techno & IA",
        "importance": "Solide",
        "why_to_read": "Aligner les objectifs d'optimisation des systèmes autonomes avec l'intention humaine.",
        "fr": "Alignement_de_l'intelligence_artificielle", "en": "AI_alignment", "es": "Alineación_de_la_inteligencia_artificial",
    },
    {
        "title": "Paradoxe de Jevons",
        "domain": "Macroéconomie",
        "importance": "Solide",
        "why_to_read": "Pourquoi les gains d'efficacité énergétique (ou de calcul IA) augmentent la demande totale.",
        "fr": "Paradoxe_de_Jevons", "en": "Jevons_paradox", "es": "Paradoja_de_Jevons",
    },
    {
        "title": "Rasoir d'Ockham",
        "domain": "Philosophie",
        "importance": "Solide",
        "why_to_read": "Éviter le sur-apprentissage (overfitting) : préférer l'hypothèse parcimonieuse.",
        "fr": "Rasoir_d'Ockham", "en": "Occam's_razor", "es": "Navaja_de_Ockham",
    },
    {
        "title": "Éthique à Nicomaque",
        "domain": "Philosophie",
        "importance": "Solide",
        "why_to_read": "La vertu comme juste milieu et la discipline par l'habitude chez Aristote.",
        "fr": "Éthique_à_Nicomaque", "en": "Nicomachean_Ethics", "es": "Ética_nicomáquea",
    },
    {
        "title": "Bataille de Stalingrad",
        "domain": "Histoire",
        "importance": "Essentiel",
        "why_to_read": "Logistique, attrition industrielle et point de bascule stratégique de la Seconde Guerre mondiale.",
        "fr": "Bataille_de_Stalingrad", "en": "Battle_of_Stalingrad", "es": "Batalla_de_Stalingrado",
    },
    {
        "title": "Tulipomanie",
        "domain": "Histoire monétaire",
        "importance": "Solide",
        "why_to_read": "Anatomie historique de la première grande bulle spéculative documentée (1637).",
        "fr": "Tulipomanie", "en": "Tulip_mania", "es": "Tulipomanía",
    },
    {
        "title": "Système monétaire européen",
        "domain": "Macroéconomie",
        "importance": "Solide",
        "why_to_read": "De la crise du MCE de 1992 (Soros vs BoE) jusqu'à l'architecture de l'euro.",
        "fr": "Système_monétaire_européen", "en": "European_Monetary_System", "es": "Sistema_Monetario_Europeo",
    },
]

_DISCOVERY_SEEDS: dict[str, tuple[str, list[str]]] = {
    "macro": ("Macroéconomie", ["politique monétaire", "inflation", "banque centrale", "taux d'intérêt", "dette publique", "liquidité", "déflation", "balance des paiements", "stagflation"]),
    "finance": ("Finance Quant", ["gestion de portefeuille", "arbitrage", "produits dérivés", "volatilité", "fonds spéculatif", "value at risk", "modèle CAPM", "courbe des taux", "gestion d'actifs"]),
    "geopolitics": ("Géopolitique", ["géopolitique", "puissance maritime", "sanctions économiques", "commerce international", "semi-conducteurs", "terres rares", "énergie nucléaire", "OPEP"]),
    "science": ("Sciences & IA", ["entropie", "mécanique quantique", "théorie du chaos", "apprentissage par renforcement", "processus stochastique", "cryptographie", "neuroplasticité"]),
    "philosophy": ("Philosophie", ["épistémologie", "stoïcisme", "rationalisme", "utilitarisme", "empirisme", "logique modale", "phénoménologie"]),
    "history": ("Histoire", ["guerre froide", "révolution industrielle", "plan Marshall", "route des Indes", "Empire byzantin", "traités de Westphalie"]),
}


def _wiki_url(lang: str, slug: str) -> str:
    clean = str(slug or "").strip().replace(" ", "_")
    return f"https://{lang}.wikipedia.org/wiki/{quote(clean, safe='_()-:,')}" if clean else ""


def _compute_streaks(eval_days: list[str], reference_day: str | None = None) -> tuple[int, int]:
    if not eval_days:
        return 0, 0
    days = sorted({date.fromisoformat(d) for d in eval_days if d})
    if not days:
        return 0, 0

    best = 1
    run = 1
    for i in range(1, len(days)):
        if (days[i] - days[i - 1]).days == 1:
            run += 1
            best = max(best, run)
        else:
            run = 1

    ref = date.fromisoformat(reference_day) if reference_day else date.today()
    day_set = set(days)
    if ref in day_set:
        cursor = ref
    elif (ref - timedelta(days=1)) in day_set:
        cursor = ref - timedelta(days=1)
    else:
        return 0, best

    cur = 0
    while cursor in day_set:
        cur += 1
        cursor -= timedelta(days=1)
    return cur, best


def ensure_catalog_seeded() -> int:
    """Initialise `polyglot_articles` avec le nouveau lot + l'éventuel catalogue historique."""
    store.init()
    now = store.now_utc()
    inserted = 0
    with store._LOCK, store._connect() as con:
        existing_titles = {r[0] for r in con.execute("SELECT title FROM polyglot_articles")}
        has_any = len(existing_titles) > 0

        for idx, item in enumerate(CURATED_NEW_TOPICS):
            title = item["title"]
            if title in existing_titles:
                continue
            p_en, p_es = build_prompts(title, item.get("why_to_read", ""))
            status = "QUEUED" if (not has_any and idx < DAILY_LIMIT) else "NEW"
            con.execute(
                """
                INSERT INTO polyglot_articles (
                    title, domain, importance, why_to_read,
                    url_fr, url_en, url_es, prompt_en, prompt_es,
                    current_step, status, review_count, source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'fr', ?, 0, 'curated_new', ?)
                """,
                (
                    title,
                    item["domain"],
                    item.get("importance", "Solide"),
                    item.get("why_to_read", ""),
                    _wiki_url("fr", item["fr"]),
                    _wiki_url("en", item["en"]),
                    _wiki_url("es", item["es"]),
                    p_en,
                    p_es,
                    status,
                    now,
                ),
            )
            existing_titles.add(title)
            inserted += 1

        if LEGACY_CONTENT_PATH.is_file():
            try:
                raw = json.loads(LEGACY_CONTENT_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    for art in raw:
                        title = str(art.get("title") or "").strip()
                        if not title or title in existing_titles:
                            continue
                        urls = art.get("urls") or {}
                        prompts = art.get("prompts") or {}
                        p_en, p_es = build_prompts(title, art.get("why_to_read") or "")
                        con.execute(
                            """
                            INSERT INTO polyglot_articles (
                                title, domain, importance, why_to_read,
                                url_fr, url_en, url_es, prompt_en, prompt_es,
                                current_step, status, review_count, source, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'fr', 'NEW', 0, 'legacy', ?)
                            """,
                            (
                                title,
                                str(art.get("domain") or "Général"),
                                str(art.get("importance") or "Solide"),
                                str(art.get("why_to_read") or ""),
                                str(urls.get("fr") or ""),
                                str(urls.get("en") or ""),
                                str(urls.get("es") or ""),
                                str(prompts.get("en") or p_en),
                                str(prompts.get("es") or p_es),
                                now,
                            ),
                        )
                        existing_titles.add(title)
                        inserted += 1
            except (OSError, ValueError) as e:
                log.warning("import legacy content.json ignoré : %s", e)
    return inserted


def _row_to_article(row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "domain": row["domain"],
        "importance": row["importance"],
        "why_to_read": row["why_to_read"],
        "url_fr": row["url_fr"],
        "url_en": row["url_en"],
        "url_es": row["url_es"],
        "prompt_en": row["prompt_en"],
        "prompt_es": row["prompt_es"],
        "current_step": row["current_step"],
        "chosen_lang": row["chosen_lang"],
        "status": row["status"],
        "review_count": int(row["review_count"] or 0),
        "next_review": row["next_review"],
        "source": row["source"],
        "created_at": row["created_at"],
    }


def _top_up_daily_unlocked(con, today: str) -> list[dict]:
    def fetch_ready():
        return con.execute(
            """
            SELECT * FROM polyglot_articles
            WHERE status = 'QUEUED'
               OR (status = 'SCHEDULED' AND next_review IS NOT NULL AND next_review <= ?)
            ORDER BY CASE WHEN status = 'QUEUED' THEN 0 ELSE 1 END ASC,
                     COALESCE(next_review, '9999-12-31') ASC, id ASC
            LIMIT ?
            """,
            (today, DAILY_LIMIT),
        ).fetchall()

    rows = fetch_ready()
    if len(rows) < DAILY_LIMIT:
        needed = DAILY_LIMIT - len(rows)
        picked = con.execute(
            """
            SELECT id FROM polyglot_articles
            WHERE status = 'NEW'
            ORDER BY CASE source
                       WHEN 'wikipedia' THEN 0
                       WHEN 'custom' THEN 1
                       WHEN 'curated_new' THEN 2
                       ELSE 3
                     END ASC, id ASC
            LIMIT ?
            """,
            (needed,),
        ).fetchall()
        for r in picked:
            con.execute(
                "UPDATE polyglot_articles SET status = 'QUEUED', current_step = 'fr', chosen_lang = NULL WHERE id = ?",
                (r["id"],),
            )
        rows = fetch_ready()
    return [_row_to_article(r) for r in rows]


def _hub_links_snapshot() -> dict:
    """Agrège Productivité du jour et Apply Tracker pour ancrer le Hub Learning."""
    prod = {"available": False}
    apply = {"available": False}
    try:
        from . import registry
        from .bridges import activity as activity_bridge
        snap = activity_bridge.overview(registry.load(), period="today")
        if isinstance(snap, dict) and snap.get("ok"):
            kp = snap.get("kpis") or {}
            prod = {
                "available": True,
                "focus_minutes": round(float(kp.get("value_s") or 0.0) / 60.0),
                "waste_minutes": round(float(kp.get("waste_s") or 0.0) / 60.0),
                "value_ratio": kp.get("value_ratio"),
            }
    except Exception as exc:
        log.debug("productivité indisponible : %s", exc)
    try:
        from . import apply_reminder
        plan = apply_reminder.build_daily_plan(refresh=False)
        if isinstance(plan, dict) and plan.get("ok"):
            sent = int(plan.get("applied_today") or 0)
            target = int(plan.get("daily_target") or 3)
            apply = {
                "available": True,
                "sent_today": sent,
                "daily_target": target,
                "remaining": max(0, target - sent),
                "eligible_count": int(plan.get("eligible_count") or 0),
            }
    except Exception as exc:
        log.debug("apply tracker indisponible : %s", exc)
    return {"productivity": prod, "apply": apply}


def overview() -> dict:
    """Retourne l'état complet de l'onglet Learning › PolyGlot."""
    ensure_catalog_seeded()
    today = date.today().isoformat()
    with store._LOCK, store._connect() as con:
        daily = _top_up_daily_unlocked(con, today)
        eval_days = [r["day_key"] for r in con.execute("SELECT DISTINCT day_key FROM polyglot_evaluations").fetchall()]
        streak, best_streak = _compute_streaks(eval_days, today)

        total_articles = int(con.execute("SELECT COUNT(*) FROM polyglot_articles").fetchone()[0])
        new_count = int(con.execute("SELECT COUNT(*) FROM polyglot_articles WHERE status = 'NEW'").fetchone()[0])
        scheduled_count = int(con.execute("SELECT COUNT(*) FROM polyglot_articles WHERE status = 'SCHEDULED'").fetchone()[0])
        eval_count = int(con.execute("SELECT COUNT(*) FROM polyglot_evaluations").fetchone()[0])

        domain_rows = con.execute(
            """
            SELECT a.domain, COUNT(e.id) AS evals,
                   ROUND(AVG((e.oral_score + e.written_score) / 2.0), 1) AS avg_score
            FROM polyglot_articles a
            LEFT JOIN polyglot_evaluations e ON e.article_id = a.id
            GROUP BY a.domain
            ORDER BY evals DESC, a.domain ASC
            """
        ).fetchall()

        vocab_rows = con.execute(
            "SELECT id, word, translation, lang, article_id, note, created_at FROM polyglot_vocab ORDER BY id DESC LIMIT 80"
        ).fetchall()

        history_rows = con.execute(
            """
            SELECT e.id, e.article_id, a.title, a.domain, e.lang, e.oral_score, e.written_score, e.day_key, e.created_at
            FROM polyglot_evaluations e
            JOIN polyglot_articles a ON a.id = e.article_id
            ORDER BY e.id DESC LIMIT 25
            """
        ).fetchall()

        catalog_rows = con.execute(
            "SELECT * FROM polyglot_articles ORDER BY CASE status WHEN 'QUEUED' THEN 0 WHEN 'NEW' THEN 1 ELSE 2 END, id DESC LIMIT 120"
        ).fetchall()

    return {
        "ok": True,
        "today": today,
        "daily": daily,
        "streak": streak,
        "best_streak": best_streak,
        "stats": {
            "total": total_articles,
            "new": new_count,
            "scheduled": scheduled_count,
            "evaluations": eval_count,
            "vocab": len(vocab_rows),
        },
        "domains": [{"domain": r["domain"], "evals": int(r["evals"]), "avg_score": r["avg_score"]} for r in domain_rows],
        "vocab": [dict(r) for r in vocab_rows],
        "history": [dict(r) for r in history_rows],
        "catalog": [_row_to_article(r) for r in catalog_rows],
        "themes": [{"id": "all", "label": "Aléatoire / Multi-thèmes"}]
        + [{"id": k, "label": v[0]} for k, v in _DISCOVERY_SEEDS.items()],
        "hub_links": _hub_links_snapshot(),
    }


def draw_new_daily() -> dict:
    """Remplace les sujets en file non encore évalués par 3 nouveaux sujets."""
    ensure_catalog_seeded()
    today = date.today().isoformat()
    with store._LOCK, store._connect() as con:
        avail = int(con.execute("SELECT COUNT(*) FROM polyglot_articles WHERE status = 'NEW'").fetchone()[0])
        if avail == 0:
            return {"ok": False, "error": "Plus de sujets inédits dans le catalogue — utilise « Découvrir via Wikipédia »."}
        con.execute("UPDATE polyglot_articles SET status = 'NEW', current_step = 'fr', chosen_lang = NULL WHERE status = 'QUEUED'")
        picked = con.execute(
            """
            SELECT id FROM polyglot_articles
            WHERE status = 'NEW'
            ORDER BY CASE source WHEN 'wikipedia' THEN 0 WHEN 'custom' THEN 1 WHEN 'curated_new' THEN 2 ELSE 3 END ASC,
                     RANDOM()
            LIMIT ?
            """,
            (DAILY_LIMIT,),
        ).fetchall()
        for r in picked:
            con.execute("UPDATE polyglot_articles SET status = 'QUEUED', current_step = 'fr', chosen_lang = NULL WHERE id = ?", (r["id"],))
        daily = _top_up_daily_unlocked(con, today)
    return {"ok": True, "daily": daily, "count": len(daily)}


def complete_step(article_id: int, target_lang: str = "en", oral_score: int = 4, written_score: int = 4) -> dict:
    ensure_catalog_seeded()
    today = date.today().isoformat()
    now = store.now_utc()
    oral = max(1, min(5, int(oral_score)))
    written = max(1, min(5, int(written_score)))

    with store._LOCK, store._connect() as con:
        art = con.execute("SELECT * FROM polyglot_articles WHERE id = ?", (article_id,)).fetchone()
        if not art:
            raise KeyError(f"Sujet #{article_id} introuvable")
        if art["current_step"] == "fr":
            chosen = "es" if (target_lang == "es" and art["url_es"]) else ("en" if art["url_en"] else "es")
            con.execute(
                "UPDATE polyglot_articles SET current_step = ?, chosen_lang = ?, status = 'QUEUED' WHERE id = ?",
                (chosen, chosen, article_id),
            )
            return {"ok": True, "step_completed": "fr", "next_step": chosen}

        lang = art["current_step"]
        con.execute(
            "INSERT INTO polyglot_evaluations (article_id, lang, oral_score, written_score, day_key, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (article_id, lang, oral, written, today, now),
        )
        rc = int(art["review_count"] or 0)
        days = SRS_INTERVALS[min(rc, len(SRS_INTERVALS) - 1)]
        next_rev = (date.today() + timedelta(days=days)).isoformat()
        con.execute(
            "UPDATE polyglot_articles SET status = 'SCHEDULED', review_count = ?, next_review = ?, current_step = 'fr', chosen_lang = NULL WHERE id = ?",
            (rc + 1, next_rev, article_id),
        )
        return {"ok": True, "step_completed": lang, "next_step": "scheduled", "next_review": next_rev}


def skip_article(article_id: int) -> dict:
    ensure_catalog_seeded()
    with store._LOCK, store._connect() as con:
        art = con.execute("SELECT id FROM polyglot_articles WHERE id = ?", (article_id,)).fetchone()
        if not art:
            raise KeyError(f"Sujet #{article_id} introuvable")
        con.execute(
            "UPDATE polyglot_articles SET status = 'NEW', current_step = 'fr', chosen_lang = NULL WHERE id = ?",
            (article_id,),
        )
    return {"ok": True}


def enqueue_article(article_id: int) -> dict:
    ensure_catalog_seeded()
    with store._LOCK, store._connect() as con:
        art = con.execute("SELECT id FROM polyglot_articles WHERE id = ?", (article_id,)).fetchone()
        if not art:
            raise KeyError(f"Sujet #{article_id} introuvable")
        con.execute(
            "UPDATE polyglot_articles SET status = 'QUEUED', current_step = 'fr', chosen_lang = NULL WHERE id = ?",
            (article_id,),
        )
    return {"ok": True}


def add_custom_topic(
    title: str,
    domain: str = "Général",
    why_to_read: str = "",
    url_fr: str = "",
    url_en: str = "",
    url_es: str = "",
    queue_now: bool = True,
) -> dict:
    ensure_catalog_seeded()
    clean_title = str(title or "").strip()[:140]
    if not clean_title:
        raise ValueError("Titre requis")
    clean_dom = str(domain or "Général").strip()[:60] or "Général"
    clean_why = str(why_to_read or "").strip()[:300]
    u_fr = str(url_fr or "").strip() or _wiki_url("fr", clean_title)
    u_en = str(url_en or "").strip()
    u_es = str(url_es or "").strip()
    p_en, p_es = build_prompts(clean_title, clean_why)
    now = store.now_utc()
    status = "QUEUED" if queue_now else "NEW"

    with store._LOCK, store._connect() as con:
        cur = con.execute(
            """
            INSERT INTO polyglot_articles (
                title, domain, importance, why_to_read,
                url_fr, url_en, url_es, prompt_en, prompt_es,
                current_step, status, review_count, source, created_at
            ) VALUES (?, ?, 'Perso', ?, ?, ?, ?, ?, ?, 'fr', ?, 0, 'custom', ?)
            ON CONFLICT(title) DO UPDATE SET
                domain = excluded.domain,
                why_to_read = CASE WHEN excluded.why_to_read != '' THEN excluded.why_to_read ELSE polyglot_articles.why_to_read END,
                status = CASE WHEN ? THEN 'QUEUED' ELSE polyglot_articles.status END
            RETURNING *
            """,
            (clean_title, clean_dom, clean_why, u_fr, u_en, u_es, p_en, p_es, status, now, 1 if queue_now else 0),
        )
        row = cur.fetchone()
    return {"ok": True, "article": _row_to_article(row)}


def _wiki_langlinks(client: httpx.Client, titles: list[str]) -> list[dict]:
    if not titles:
        return []
    r = client.get(
        "https://fr.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "format": "json",
            "titles": "|".join(titles[:15]),
            "prop": "langlinks|extracts|pageprops",
            "exintro": 1,
            "explaintext": 1,
            "exsentences": 2,
            "lllimit": 200,
            "llprop": "url",
            "redirects": 1,
        },
    )
    r.raise_for_status()
    pages = ((r.json() or {}).get("query") or {}).get("pages") or {}
    out = []
    for p in pages.values():
        if p.get("missing") is not None:
            continue
        if "disambiguation" in (p.get("pageprops") or {}):
            continue
        title = str(p.get("title") or "").strip()
        if not title or ":" in title or title.lower().startswith("liste d"):
            continue
        links = {ll.get("lang"): ll.get("url") for ll in (p.get("langlinks") or []) if ll.get("lang") in ("en", "es")}
        if not links.get("en"):
            continue
        extract = str(p.get("extract") or "").strip().split("\n")[0][:240]
        out.append({
            "title": title,
            "why_to_read": extract,
            "url_fr": _wiki_url("fr", title),
            "url_en": links.get("en", ""),
            "url_es": links.get("es", ""),
        })
    return out


def discover_wikipedia_topics(theme: str = "all", count: int = 3) -> dict:
    """Découvre et ajoute `count` nouveaux sujets réels depuis Wikipédia FR/EN/ES."""
    ensure_catalog_seeded()
    count = max(1, min(6, int(count)))
    tkey = theme if theme in _DISCOVERY_SEEDS else random.choice(list(_DISCOVERY_SEEDS.keys()))
    domain_label, keywords = _DISCOVERY_SEEDS[tkey]

    with store._LOCK, store._connect() as con:
        existing = {r[0].lower() for r in con.execute("SELECT title FROM polyglot_articles").fetchall()}

    candidates: list[dict] = []
    try:
        with httpx.Client(timeout=10.0, headers={"User-Agent": WIKI_UA}, follow_redirects=True) as client:
            if theme == "random":
                r = client.get(
                    "https://fr.wikipedia.org/w/api.php",
                    params={"action": "query", "format": "json", "list": "random", "rnnamespace": 0, "rnlimit": 12},
                )
                r.raise_for_status()
                titles = [x["title"] for x in ((r.json() or {}).get("query") or {}).get("random", []) if x.get("title")]
                candidates = _wiki_langlinks(client, titles)
                domain_label = "Découverte"
            else:
                q_terms = random.sample(keywords, min(2, len(keywords)))
                titles: list[str] = []
                for q in q_terms:
                    sr = client.get(
                        "https://fr.wikipedia.org/w/api.php",
                        params={"action": "query", "format": "json", "list": "search", "srsearch": q, "srnamespace": 0, "srlimit": 8},
                    )
                    sr.raise_for_status()
                    titles.extend(x["title"] for x in ((sr.json() or {}).get("query") or {}).get("search", []) if x.get("title"))
                random.shuffle(titles)
                candidates = _wiki_langlinks(client, titles[:15])
    except httpx.HTTPError as e:
        return {"ok": False, "error": f"Wikipédia injoignable : {e}"}

    fresh = [c for c in candidates if c["title"].lower() not in existing]
    random.shuffle(fresh)
    chosen = fresh[:count]
    if not chosen:
        return {"ok": False, "error": "Aucun nouveau sujet trouvé sur ce tirage, réessaie."}

    now = store.now_utc()
    added: list[dict] = []
    with store._LOCK, store._connect() as con:
        # Libère les slots QUEUED encore à l'étape 'fr' pour afficher tout de suite les nouveaux sujets
        con.execute("UPDATE polyglot_articles SET status = 'NEW' WHERE status = 'QUEUED' AND current_step = 'fr'")
        for c in chosen:
            p_en, p_es = build_prompts(c["title"], c["why_to_read"])
            cur = con.execute(
                """
                INSERT INTO polyglot_articles (
                    title, domain, importance, why_to_read,
                    url_fr, url_en, url_es, prompt_en, prompt_es,
                    current_step, status, review_count, source, created_at
                ) VALUES (?, ?, 'Nouveau', ?, ?, ?, ?, ?, ?, 'fr', 'QUEUED', 0, 'wikipedia', ?)
                RETURNING *
                """,
                (c["title"], domain_label, c["why_to_read"], c["url_fr"], c["url_en"], c["url_es"], p_en, p_es, now),
            )
            added.append(_row_to_article(cur.fetchone()))
    return {"ok": True, "added": added, "theme": tkey, "domain": domain_label}


def fetch_preview(url_str: str) -> dict:
    """Récupère le résumé d'un article Wikipédia FR/EN/ES via l'API REST officielle."""
    parsed = urlparse(str(url_str or "").strip())
    m = _ALLOWED_WIKI_HOST_RE.match(parsed.netloc or "")
    if parsed.scheme not in ("http", "https") or not m or "/wiki/" not in parsed.path:
        raise ValueError("Seules les URLs fr/en/es.wikipedia.org/wiki/... sont autorisées")
    lang = m.group(1).lower()
    raw_title = unquote(parsed.path.split("/wiki/", 1)[1]).strip()
    if not raw_title:
        raise ValueError("Titre Wikipédia introuvable dans l'URL")
    api_url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(raw_title, safe='')}"
    with httpx.Client(timeout=8.0, headers={"User-Agent": WIKI_UA}, follow_redirects=True) as client:
        r = client.get(api_url)
        r.raise_for_status()
        d = r.json() or {}
    thumb = (d.get("thumbnail") or {}).get("source") or ""
    page_url = ((d.get("content_urls") or {}).get("desktop") or {}).get("page") or url_str
    return {
        "ok": True,
        "lang": lang,
        "title": d.get("title") or raw_title.replace("_", " "),
        "extract": d.get("extract") or "",
        "description": d.get("description") or "",
        "thumbnail_url": thumb,
        "page_url": page_url,
    }


def add_vocab(word: str, translation: str, lang: str = "en", article_id: int | None = None, note: str = "") -> dict:
    ensure_catalog_seeded()
    w = str(word or "").strip()[:120]
    tr = str(translation or "").strip()[:200]
    if not w or not tr:
        raise ValueError("Mot et traduction requis")
    lg = "es" if str(lang).lower().startswith("es") else "en"
    now = store.now_utc()
    with store._LOCK, store._connect() as con:
        cur = con.execute(
            "INSERT INTO polyglot_vocab (word, translation, lang, article_id, note, created_at) VALUES (?, ?, ?, ?, ?, ?) RETURNING *",
            (w, tr, lg, article_id, str(note or "")[:240], now),
        )
        row = cur.fetchone()
    return {"ok": True, "vocab": dict(row)}


def delete_vocab(vocab_id: int) -> dict:
    ensure_catalog_seeded()
    with store._LOCK, store._connect() as con:
        con.execute("DELETE FROM polyglot_vocab WHERE id = ?", (int(vocab_id),))
    return {"ok": True}
