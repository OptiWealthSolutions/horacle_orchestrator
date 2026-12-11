"""Réglages : variables de l'orchestrateur modifiables depuis l'UI (Réglages › Variables).

Les valeurs par défaut restent celles de `services.toml` ([orchestrator]) et des constantes des modules ; une valeur
modifiée est écrite dans `data/settings.json` et appliquée tout de suite, sans redémarrage (les boucles relisent la
valeur à chaque tour). Liste fermée : aucune commande, aucun chemin, aucun seuil de doctrine (solde, contradicteur).
Supprimer une valeur la ramène à son défaut.
"""

from __future__ import annotations

import importlib
import json
import threading
from datetime import UTC, datetime

from .registry import DATA_DIR

PATH = DATA_DIR / "settings.json"
_LOCK = threading.Lock()

# clé → (groupe, libellé, cible, type, min, max, unité, aide)
# cible : ("reg", attribut du registre) ou ("mod", module, constante)
SPEC: dict[str, tuple] = {
    "refresh_hours": ("Actualisation et données", "Créneaux d'actualisation commune", ("reg", "refresh_hours"), "hours", 0, 23, "h",
                      "Heures où tous les projets sont actualisés (services tombés relancés, données du Hub, digest). L'agent io.horacle.refresh passe toutes les 15 min et lance le créneau échu."),
    "freshness_every_s": ("Actualisation et données", "Contrôle de fraîcheur", ("mod", "freshness", "EVERY_S"), "int", 60, 3600, "s",
                          "Intervalle de la garde de fraîcheur (Hub et Research) : bannière, notification, blocage du desk."),
    "backup_hour": ("Actualisation et données", "Heure de la sauvegarde des bases", ("reg", "backup_hour"), "int", 0, 23, "h",
                    "Sauvegarde quotidienne en lecture seule des bases déclarées, à partir de cette heure (ou au réveil du Mac)."),
    "backup_days": ("Actualisation et données", "Jours de sauvegardes conservés", ("reg", "backup_days"), "int", 1, 60, "j", ""),
    "backup_stale_hours": ("Actualisation et données", "Sauvegarde jugée trop vieille après", ("mod", "backups", "STALE_HOURS"), "int", 12, 240, "h", ""),
    "sample_seconds": ("Surveillance", "Échantillonnage de la santé", ("reg", "sample_seconds"), "int", 15, 600, "s",
                       "Sonde de chaque service (TCP, HTTP, launchd) pour l'historique et la bande 24 h."),
    "retention_days": ("Surveillance", "Historique de santé conservé", ("reg", "retention_days"), "int", 1, 60, "j", ""),
    "vps_positions_every_s": ("Surveillance", "Relevé des positions MT5 du VPS", ("mod", "vps_positions", "EVERY_S"), "int", 10, 3600, "s",
                              "Intervalle du relevé des positions ouvertes (bandeau des positions)."),
    "position_days": ("Macro et thèses", "Position du jour : fenêtre", ("mod", "analyses", "POSITION_DAYS"), "int", 3, 60, "j",
                      "Dernière analyse de chaque instrument retenue dans la position du jour du daily et du weekly."),
    "board_days": ("Macro et thèses", "Thèses par ticker : fenêtre", ("mod", "analyses", "BOARD_DAYS"), "int", 7, 120, "j",
                   "Dernière analyse par ticker retenue dans la vue Thèses."),
    "scorecard_horizon_days": ("Macro et thèses", "Bilan : terme par défaut d'une analyse", ("mod", "scorecard", "HORIZON_DAYS"), "int", 1, 90, "j",
                               "Une thèse sans date d'horizon est jugée à ce nombre de jours après son enregistrement (Macro › Bilan)."),
    "digest_bias": ("Macro et thèses", "Macro Digest : zones et paires citées", ("mod", "digest", "N_BIAS"), "int", 1, 10, "",
                    "Nombre de zones et de paires au biais le plus fort dans le Macro Digest quotidien."),
    "cot_flip_pct": ("Alertes", "COT : seuil de bascule", ("mod", "alerts", "COT_FLIP_PCT"), "int", 1, 50, "%",
                     ("Alerte quand la position nette des non-commerciaux, (long − short) / (long + short), passe de net "
                      "vendeur à net acheteur (ou l'inverse) au-delà de ce pourcentage, de part et d'autre de zéro.")),
    "idle_limit_s": ("Productivité", "Inactivité après", ("mod", "activity", "IDLE_LIMIT_S"), "int", 60, 1800, "s",
                     "Sans entrée clavier ou souris pendant ce délai, le temps n'est plus compté."),
    "gap_notify_s": ("Productivité", "Absence à qualifier après", ("mod", "activity", "GAP_NOTIFY_S"), "int", 300, 7200, "s",
                     "Notification discrète pour requalifier une absence."),
    "deep_work_min_s": ("Productivité", "Deep Work à partir de", ("mod", "activity", "DEEP_WORK_MIN_S"), "int", 600, 7200, "s",
                        "Durée continue sur un projet à valeur pour compter un bloc de Deep Work."),
}

_DEFAULTS: dict[str, object] = {}
_REG = None


class Invalid(ValueError):
    pass


def _module(name: str):
    return importlib.import_module(f"orchestrator.{name}")


def _get_live(key: str):
    tgt = SPEC[key][2]
    if tgt[0] == "reg":
        v = getattr(_REG, tgt[1])
        return list(v) if isinstance(v, tuple) else v
    return getattr(_module(tgt[1]), tgt[2])


def _set_live(key: str, value) -> None:
    tgt = SPEC[key][2]
    if tgt[0] == "reg":
        setattr(_REG, tgt[1], tuple(value) if SPEC[key][3] == "hours" else value)
    else:
        setattr(_module(tgt[1]), tgt[2], value)


def validate(key: str, value):
    if key not in SPEC:
        raise Invalid(f"réglage inconnu : {key}")
    kind, lo, hi = SPEC[key][3], SPEC[key][4], SPEC[key][5]
    if kind == "hours":
        if isinstance(value, str):
            value = [x for x in value.replace(";", ",").split(",") if x.strip()]
        if not isinstance(value, list) or not value:
            raise Invalid(f"{key} : liste d'heures attendue")
        try:
            hours = sorted({int(x) for x in value})
        except (TypeError, ValueError):
            raise Invalid(f"{key} : heures entières attendues") from None
        if any(h < lo or h > hi for h in hours) or len(hours) > 8:
            raise Invalid(f"{key} : 1 à 8 heures entre {lo} et {hi}")
        return hours
    try:
        v = int(value)
    except (TypeError, ValueError):
        raise Invalid(f"{key} : nombre entier attendu") from None
    if not lo <= v <= hi:
        raise Invalid(f"{key} : entre {lo} et {hi}")
    return v


def _read() -> dict:
    try:
        d = json.loads(PATH.read_text(encoding="utf-8"))
        return d.get("values", {}) if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def init(reg) -> list[str]:
    """À l'import de main : retient les défauts, puis applique les valeurs enregistrées. Renvoie les erreurs."""
    global _REG
    _REG = reg
    for k in SPEC:
        _DEFAULTS.setdefault(k, _get_live(k))
    errors = []
    for k, v in _read().items():
        try:
            _set_live(k, validate(k, v))
        except Invalid as e:
            errors.append(str(e))
    return errors


def overview() -> dict:
    saved = _read()
    items = []
    for k, (group, label, _tgt, kind, lo, hi, unit, help_) in SPEC.items():
        items.append({"key": k, "group": group, "label": label, "kind": kind, "min": lo, "max": hi, "unit": unit, "help": help_,
                      "value": _get_live(k), "default": _DEFAULTS.get(k), "overridden": k in saved})
    return {"ok": True, "items": items, "path": str(PATH)}


def save(changes: dict) -> dict:
    """`{clé: valeur}` ; une valeur nulle ramène le réglage à son défaut. Tout ou rien."""
    if not isinstance(changes, dict) or not changes:
        raise Invalid("objet {clé: valeur} attendu")
    clean = {k: (None if v is None else validate(k, v)) for k, v in changes.items()}
    with _LOCK:
        saved = _read()
        for k, v in clean.items():
            if v is None or v == _DEFAULTS.get(k):
                saved.pop(k, None)
                _set_live(k, _DEFAULTS[k])
            else:
                saved[k] = v
                _set_live(k, v)
        PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = PATH.with_suffix(".json.part")
        tmp.write_text(json.dumps({"values": saved, "updated_at": datetime.now(UTC).isoformat(timespec="seconds")},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(PATH)
    return overview()
