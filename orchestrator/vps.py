"""Pont SSH sécurisé VPS ↔ Mac : configuration, générateur MT5 .ini, exécuteur distant, tunnels et parseurs.

Règles de sécurité :
- Aucune connexion SSH n'est ouverte automatiquement ni tant que `enabled` est faux.
- Aucune commande shell arbitraire n'est acceptée depuis l'API : seules les tâches typées (`TASK_PROFILES`)
  et leurs paramètres validés construisent les commandes `ssh` / `scp` (`shell=False`).
- `data/vps/` est exclu de Git et `config.json` est écrit en mode `0o600`.
"""

from __future__ import annotations

import base64
import csv
import html
import io
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

from . import registry, store

VPS_DIR = registry.DATA_DIR / "vps"
CONFIG_PATH = VPS_DIR / "config.json"
RESULTS_DIR = VPS_DIR / "results"
DOWNLOADS_DIR = VPS_DIR / "downloads"

DEFAULT_CONFIG: dict = {
    "enabled": False,
    "label": "VPS Nord (MT5)",
    "ssh_alias": "",
    "host": "",
    "port": 22,
    "user": "",
    "identity_file": "",
    "os_type": "windows",
    "strict_host_key": "yes",
    "connect_timeout": 10,
    "command_timeout": 900,
    "mt5_terminal_path": r"C:\Program Files\MetaTrader 5\terminal64.exe",
    "mt5_metaeditor_path": r"C:\Program Files\MetaTrader 5\metaeditor64.exe",
    "mt5_data_dir": r"C:\Users\Administrator\AppData\Roaming\MetaQuotes\Terminal\Common\Files",
    "remote_work_dir": r"C:\HoracleVPS",
    "remote_python": "python",
    "local_results_dir": "",
    "notes": "",
}

_SHELL_BAD_RE = re.compile(r"[;|&$`()<>\r\n\x00]")
_HOST_RE = re.compile(r"^[A-Za-z0-9._:-]{1,253}$")
_USER_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_SYMBOL_RE = re.compile(r"^[A-Za-z0-9._-]{2,20}$")
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9._/\\:-]{1,240}$")
_DATE_RE = re.compile(r"^(\d{4})[-.](\d{2})[-.](\d{2})$")
_KEY_INPUT_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "MN1")
_CURRENCIES = ("USD", "EUR", "GBP", "CHF")
_ALLOWED_DOWNLOAD_EXT = {".json", ".csv", ".ini", ".log", ".txt", ".xml", ".html", ".set"}

_RUNNING_PROCS: dict[str, subprocess.Popen] = {}
_TUNNEL_PROCS: dict[int, subprocess.Popen] = {}
_PROC_LOCK = threading.Lock()


class VpsError(ValueError):
    """Erreur de validation ou d'exécution du pont VPS."""


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean_path_str(val: object, label: str, *, allow_empty: bool = False) -> str:
    s = str(val or "").strip()
    if not s:
        if allow_empty:
            return ""
        raise VpsError(f"{label} requis")
    if _SHELL_BAD_RE.search(s) or ".." in s.replace("\\", "/").split("/"):
        raise VpsError(f"{label} contient des caractères ou séquences interdits")
    if len(s) > 300:
        raise VpsError(f"{label} trop long (max 300 caractères)")
    return s


def _validate_host_token(val: object, label: str, *, allow_empty: bool = True) -> str:
    s = str(val or "").strip()
    if not s:
        if allow_empty:
            return ""
        raise VpsError(f"{label} requis")
    if _SHELL_BAD_RE.search(s) or not _HOST_RE.fullmatch(s):
        raise VpsError(f"{label} invalide")
    return s


def _validate_user(val: object) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if _SHELL_BAD_RE.search(s) or not _USER_RE.fullmatch(s):
        raise VpsError("nom d'utilisateur SSH invalide")
    return s


def _int_range(val: object, label: str, lo: int, hi: int, default: int) -> int:
    if val in (None, ""):
        return default
    try:
        n = int(val)
    except (TypeError, ValueError) as exc:
        raise VpsError(f"{label} : entier attendu") from exc
    if not (lo <= n <= hi):
        raise VpsError(f"{label} doit être compris entre {lo} et {hi}")
    return n


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k in DEFAULT_CONFIG:
                    if k in raw and raw[k] is not None:
                        cfg[k] = raw[k]
        except (OSError, ValueError):
            pass
    return cfg


def save_config(patch: dict) -> dict:
    if not isinstance(patch, dict):
        raise VpsError("objet JSON attendu")
    cur = load_config()
    merged = {**cur, **{k: v for k, v in patch.items() if k in DEFAULT_CONFIG}}

    merged["enabled"] = bool(merged.get("enabled"))
    merged["label"] = str(merged.get("label") or DEFAULT_CONFIG["label"]).strip()[:80]
    merged["ssh_alias"] = _validate_host_token(merged.get("ssh_alias"), "alias SSH", allow_empty=True)
    merged["host"] = _validate_host_token(merged.get("host"), "hôte SSH", allow_empty=True)
    merged["port"] = _int_range(merged.get("port"), "port SSH", 1, 65535, 22)
    merged["user"] = _validate_user(merged.get("user"))
    merged["identity_file"] = _clean_path_str(merged.get("identity_file"), "clé SSH", allow_empty=True)

    os_type = str(merged.get("os_type") or "windows").strip().lower()
    if os_type not in {"windows", "linux"}:
        raise VpsError("os_type : windows | linux")
    merged["os_type"] = os_type

    strict = str(merged.get("strict_host_key") or "yes").strip().lower()
    if strict not in {"yes", "accept-new"}:
        raise VpsError("strict_host_key : yes | accept-new")
    merged["strict_host_key"] = strict

    merged["connect_timeout"] = _int_range(merged.get("connect_timeout"), "connect_timeout", 2, 60, 10)
    merged["command_timeout"] = _int_range(merged.get("command_timeout"), "command_timeout", 30, 14400, 900)

    for key, label in (
        ("mt5_terminal_path", "chemin terminal64.exe"),
        ("mt5_metaeditor_path", "chemin metaeditor64.exe"),
        ("mt5_data_dir", "dossier Common\\Files MT5"),
        ("remote_work_dir", "dossier de travail distant"),
        ("remote_python", "exécutable Python distant"),
    ):
        merged[key] = _clean_path_str(merged.get(key), label, allow_empty=False)

    merged["local_results_dir"] = _clean_path_str(merged.get("local_results_dir"), "dossier local résultats", allow_empty=True)
    merged["notes"] = str(merged.get("notes") or "")[:2000]

    VPS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONFIG_PATH)
    os.chmod(CONFIG_PATH, 0o600)
    return merged


def discover_ssh_environment() -> dict:
    """Inspecte uniquement l'environnement SSH local (binaire, alias ~/.ssh/config, noms de clés)."""
    ssh_dir = Path.home() / ".ssh"
    aliases: list[str] = []
    cfg_file = ssh_dir / "config"
    if cfg_file.is_file():
        try:
            for raw in cfg_file.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.lower().startswith("host "):
                    for tok in line.split()[1:]:
                        if "*" not in tok and "?" not in tok and tok not in aliases:
                            aliases.append(tok)
        except OSError:
            pass

    keys: list[dict] = []
    if ssh_dir.is_dir():
        try:
            for p in sorted(ssh_dir.iterdir()):
                if not p.is_file():
                    continue
                if p.name in {"config", "known_hosts", "known_hosts.old", "authorized_keys"} or p.suffix == ".pub":
                    continue
                keys.append({
                    "name": p.name,
                    "path": f"~/.ssh/{p.name}",
                    "has_pub": (ssh_dir / f"{p.name}.pub").is_file(),
                })
        except OSError:
            pass

    return {
        "ssh_bin": shutil.which("ssh") or "",
        "scp_bin": shutil.which("scp") or "",
        "rsync_bin": shutil.which("rsync") or "",
        "ssh_dir_exists": ssh_dir.is_dir(),
        "known_hosts_exists": (ssh_dir / "known_hosts").is_file(),
        "aliases": aliases[:30],
        "keys": keys[:20],
    }


def _target_spec(cfg: dict) -> str:
    alias = str(cfg.get("ssh_alias") or "").strip()
    if alias:
        return alias
    host = str(cfg.get("host") or "").strip()
    user = str(cfg.get("user") or "").strip()
    if not host:
        return ""
    return f"{user}@{host}" if user else host


def config_status(cfg: dict | None = None) -> dict:
    c = cfg or load_config()
    target = _target_spec(c)
    id_path = os.path.expanduser(c.get("identity_file") or "")
    id_exists = bool(id_path and Path(id_path).is_file())
    warnings: list[str] = []

    if not target:
        state = "unconfigured"
        warnings.append("Aucune cible SSH renseignée (alias ~/.ssh/config ou hôte).")
    elif not c.get("enabled"):
        state = "disabled"
        warnings.append("Pont désactivé : aucune connexion SSH ne sera tentée (mode préparation locale / dry-run).")
    else:
        state = "ready"

    if c.get("identity_file") and not id_exists:
        warnings.append(f"Clé privée introuvable : {c['identity_file']}")
    if not shutil.which("ssh"):
        warnings.append("Binaire `ssh` introuvable dans PATH.")

    sample = " ".join(shlex.quote(x) for x in build_ssh_argv(c, "echo HORACLE_VPS_OK", allow_unconfigured=True))
    return {
        "connection_state": state,
        "enabled": bool(c.get("enabled")),
        "target_display": target or "non configuré",
        "os_type": c.get("os_type", "windows"),
        "identity_exists": id_exists,
        "warnings": warnings,
        "ssh_cmd_sample": sample,
        "results_dir": str(RESULTS_DIR),
    }


def _common_ssh_opts(cfg: dict) -> list[str]:
    opts = [
        "-o", "BatchMode=yes",
        "-o", "PasswordAuthentication=no",
        "-o", f"ConnectTimeout={int(cfg.get('connect_timeout') or 10)}",
        "-o", "ServerAliveInterval=30",
        "-o", "ServerAliveCountMax=3",
        "-o", f"StrictHostKeyChecking={cfg.get('strict_host_key') or 'yes'}",
    ]
    id_file = str(cfg.get("identity_file") or "").strip()
    if id_file:
        opts.extend(["-i", os.path.expanduser(id_file), "-o", "IdentitiesOnly=yes"])
    return opts


def build_ssh_argv(
    cfg: dict,
    remote_cmd: str | None = None,
    extra_opts: list[str] | None = None,
    *,
    allow_unconfigured: bool = False,
) -> list[str]:
    target = _target_spec(cfg)
    if not target:
        if not allow_unconfigured:
            raise VpsError("cible SSH non configurée (alias ou hôte requis)")
        target = "<user>@<vps-nord>"
    argv = ["ssh", *_common_ssh_opts(cfg)]
    port = int(cfg.get("port") or 22)
    if port != 22 or not cfg.get("ssh_alias"):
        argv.extend(["-p", str(port)])
    if extra_opts:
        argv.extend(extra_opts)
    argv.append(target)
    if remote_cmd:
        argv.append(remote_cmd)
    return argv


def _scp_remote_path(path: str, is_win: bool) -> str:
    """Convertit un chemin Windows `C:\\dir\\file` en `/C:/dir/file` pour `scp` (protocole SFTP OpenSSH)."""
    if not is_win:
        return path
    p = path.replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", p):
        return "/" + p
    return p


def build_scp_argv(
    cfg: dict,
    src: str,
    dst: str,
    *,
    recursive: bool = False,
    allow_unconfigured: bool = False,
) -> list[str]:
    target = _target_spec(cfg)
    if not target and not allow_unconfigured:
        raise VpsError("cible SSH non configurée")
    argv = ["scp", *_common_ssh_opts(cfg)]
    if recursive:
        argv.append("-r")
    port = int(cfg.get("port") or 22)
    if port != 22 or not cfg.get("ssh_alias"):
        argv.extend(["-P", str(port)])
    argv.extend([src, dst])
    return argv


def _read_text_auto(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def _require_ready(cfg: dict) -> None:
    if not cfg.get("enabled"):
        raise VpsError("pont SSH désactivé : activez « Activer les appels SSH » dans la configuration avant de connecter")
    if not _target_spec(cfg):
        raise VpsError("hôte ou alias SSH non configuré")
    if not shutil.which("ssh"):
        raise VpsError("binaire ssh absent du système")


def _fmt_mt5_date(raw: object, label: str) -> str:
    s = str(raw or "").strip()
    m = _DATE_RE.fullmatch(s)
    if not m:
        raise VpsError(f"{label} : format AAAA-MM-JJ attendu")
    return f"{m.group(1)}.{m.group(2)}.{m.group(3)}"


def _parse_inputs(raw: object) -> dict[str, str]:
    if not raw:
        return {}
    out: dict[str, str] = {}
    if isinstance(raw, dict):
        items = raw.items()
    elif isinstance(raw, str):
        pairs = []
        for ln in raw.splitlines():
            line = ln.strip()
            if not line or line.startswith(("#", ";")):
                continue
            if "=" not in line:
                raise VpsError(f"paramètre MT5 invalide (clé=valeur attendu) : {line}")
            k, v = line.split("=", 1)
            pairs.append((k.strip(), v.strip()))
        items = pairs
    else:
        raise VpsError("inputs doit être un objet ou un texte clé=valeur")
    for k, v in items:
        ks = str(k).strip()
        vs = str(v).strip()
        if not _KEY_INPUT_RE.fullmatch(ks):
            raise VpsError(f"nom de paramètre MT5 invalide : {ks}")
        if _SHELL_BAD_RE.search(vs):
            raise VpsError(f"valeur de paramètre MT5 interdite : {ks}")
        out[ks] = vs
    return out


def build_mt5_ini(params: dict, remote_report: str = "HoracleReport.xml") -> str:
    """Construit un fichier `.ini` complet pour le Strategy Tester MetaTrader 5."""
    expert = _clean_path_str(params.get("expert"), "expert (.ex5)")
    symbol = str(params.get("symbol") or "EURUSD").strip()
    if not _SYMBOL_RE.fullmatch(symbol):
        raise VpsError("symbole MT5 invalide")
    period = str(params.get("timeframe") or "H1").strip().upper()
    if period not in _TIMEFRAMES:
        raise VpsError(f"timeframe invalide ({', '.join(_TIMEFRAMES)})")
    model = _int_range(params.get("model"), "modélisation MT5", 0, 4, 4)
    from_date = _fmt_mt5_date(params.get("from_date") or "2024-01-01", "date de début")
    to_date = _fmt_mt5_date(params.get("to_date") or "2025-12-31", "date de fin")
    if from_date > to_date:
        raise VpsError("la date de début doit précéder la date de fin")

    try:
        deposit = float(params.get("deposit") or 100000)
    except (TypeError, ValueError) as exc:
        raise VpsError("dépôt : nombre attendu") from exc
    if deposit <= 0:
        raise VpsError("dépôt doit être positif")

    currency = str(params.get("currency") or "USD").strip().upper()
    if currency not in _CURRENCIES:
        raise VpsError(f"devise invalide ({', '.join(_CURRENCIES)})")

    leverage = _int_range(params.get("leverage"), "levier", 1, 2000, 100)
    optimization = _int_range(params.get("optimization"), "mode d'optimisation", 0, 3, 0)
    opt_crit = _int_range(params.get("optimization_criterion"), "critère d'optimisation", 0, 7, 6)
    forward_mode = _int_range(params.get("forward_mode"), "mode forward", 0, 4, 0)
    exec_mode = _int_range(params.get("execution_mode"), "latence d'exécution (ms)", 0, 5000, 0)
    report_name = _clean_path_str(remote_report, "nom du rapport")

    lines = [
        "[Tester]",
        f"Expert={expert}",
        f"Symbol={symbol}",
        f"Period={period}",
        f"Model={model}",
        f"ExecutionMode={exec_mode}",
        f"Optimization={optimization}",
        f"OptimizationCriterion={opt_crit}",
        f"FromDate={from_date}",
        f"ToDate={to_date}",
        f"ForwardMode={forward_mode}",
    ]
    if forward_mode == 4 and params.get("forward_date"):
        lines.append(f"ForwardDate={_fmt_mt5_date(params['forward_date'], 'date forward')}")
    lines.extend([
        f"Deposit={int(deposit) if deposit.is_integer() else deposit}",
        f"Currency={currency}",
        f"Leverage=1:{leverage}",
        "UseLocal=1",
        "UseRemote=0",
        "UseCloud=0",
        "Visual=0",
        f"Report={report_name}",
        "ReplaceReport=1",
        "ShutdownTerminal=1",
    ])

    inputs = _parse_inputs(params.get("inputs"))
    if inputs:
        lines.append("")
        lines.append("[TesterInputs]")
        for k, v in inputs.items():
            lines.append(f"{k}={v}")
    return "\n".join(lines) + "\n"


TASK_PROFILES: dict[str, dict] = {
    "mt5_backtest": {
        "id": "mt5_backtest",
        "name": "Backtest MT5 (Strategy Tester)",
        "category": "mt5",
        "summary": "Lance terminal64.exe /config:tester.ini sur le VPS Nord en ticks réels, puis rapatrie rapport XML/HTML et logs.",
        "benefit": "Exécute le vrai moteur MQL5 sur historique ticks réels Windows sans bloquer le Mac.",
        "outputs": ["summary.json", "trades.csv", "tester.ini", "runner.log"],
        "fields": [
            {"key": "expert", "label": "Expert (.ex5)", "type": "text", "default": r"Horacle\ExampleEA.ex5"},
            {"key": "symbol", "label": "Symbole", "type": "text", "default": "EURUSD"},
            {"key": "timeframe", "label": "Timeframe", "type": "select", "options": list(_TIMEFRAMES), "default": "H1"},
            {"key": "from_date", "label": "Du", "type": "date", "default": "2024-01-01"},
            {"key": "to_date", "label": "Au", "type": "date", "default": "2025-12-31"},
            {"key": "model", "label": "Modélisation (4 = ticks réels)", "type": "number", "default": 4},
        ],
    },
    "mt5_optimization": {
        "id": "mt5_optimization",
        "name": "Optimisation génétique / Walk-Forward MT5",
        "category": "mt5",
        "summary": "Exécute une passe d'optimisation génétique ou walk-forward multi-cœurs sur le VPS et exporte toutes les passes.",
        "benefit": "Déporte les heures de calcul génétique multi-threads loin du Mac.",
        "outputs": ["summary.json", "passes.csv", "tester.ini", "runner.log"],
        "fields": [
            {"key": "expert", "label": "Expert (.ex5)", "type": "text", "default": r"Horacle\ExampleEA.ex5"},
            {"key": "symbol", "label": "Symbole", "type": "text", "default": "XAUUSD"},
            {"key": "timeframe", "label": "Timeframe", "type": "select", "options": list(_TIMEFRAMES), "default": "H1"},
            {"key": "from_date", "label": "Du", "type": "date", "default": "2022-01-01"},
            {"key": "to_date", "label": "Au", "type": "date", "default": "2025-12-31"},
            {"key": "optimization", "label": "Mode (2 = génétique)", "type": "number", "default": 2},
            {"key": "forward_mode", "label": "Forward (0..4)", "type": "number", "default": 2},
            {"key": "inputs", "label": "Plages [TesterInputs] (clé=défaut||start||step||stop||Y)", "type": "textarea", "default": ""},
        ],
    },
    "mt5_compile": {
        "id": "mt5_compile",
        "name": "Compilation MQL5 (MetaEditor)",
        "category": "mt5",
        "summary": "Compile un fichier .mq5 sur le VPS via metaeditor64.exe et récupère le journal d'erreurs/avertissements.",
        "benefit": "Valide zéro erreur / zéro warning MQL5 directement dans l'environnement cible.",
        "outputs": ["compile.log", "summary.json"],
        "fields": [
            {"key": "source_mq5", "label": "Source (.mq5 relatif au dossier MQL5)", "type": "text", "default": r"Experts\Horacle\ExampleEA.mq5"},
        ],
    },
    "mt5_tick_export": {
        "id": "mt5_tick_export",
        "name": "Export ticks réels / historique MT5",
        "category": "mt5",
        "summary": "Archive et compresse les ticks ou barres historiques exportés depuis MT5 sur le VPS et les rapatrie sur Mac.",
        "benefit": "Alimente Thanos et PropFirm Research Lab avec les vrais ticks du broker VPS.",
        "outputs": ["export.csv", "summary.json", "runner.log"],
        "fields": [
            {"key": "symbol", "label": "Symbole", "type": "text", "default": "EURUSD"},
            {"key": "from_date", "label": "Du", "type": "date", "default": "2024-01-01"},
            {"key": "to_date", "label": "Au", "type": "date", "default": "2025-12-31"},
            {"key": "remote_glob", "label": "Fichier source (dans Common\\Files)", "type": "text", "default": "ticks_*.csv"},
        ],
    },
    "mt5_live_pull": {
        "id": "mt5_live_pull",
        "name": "Pull relevés live MT5 (Track Record)",
        "category": "sync",
        "summary": "Rapatrie à la demande les JSON/CSV de comptes live depuis Common\\Files du VPS (secours instantané si Syncthing tarde).",
        "benefit": "Garantit un fallback SSH chiffré immédiat pour Horacle Track Record.",
        "outputs": ["summary.json", "runner.log"],
        "fields": [
            {"key": "remote_subdir", "label": "Sous-dossier Common\\Files", "type": "text", "default": "horacle_track"},
        ],
    },
    "mt5_ea_sync": {
        "id": "mt5_ea_sync",
        "name": "Staging bundle EA & presets (.set)",
        "category": "sync",
        "summary": "Envoie un EA (.mq5/.ex5) et ses fichiers .set vers un dossier de staging isolé sur le VPS (jamais d'écrasement live direct).",
        "benefit": "Prépare les déploiements PropFirm proprement avec traçabilité et revue avant mise en production.",
        "outputs": ["summary.json", "runner.log"],
        "fields": [
            {"key": "local_bundle_dir", "label": "Dossier local sur Mac", "type": "text", "default": ""},
            {"key": "bundle_name", "label": "Nom du bundle", "type": "text", "default": "staging_ea"},
        ],
    },
    "python_offload": {
        "id": "python_offload",
        "name": "Calcul Python déporté (Thanos / Monte Carlo)",
        "category": "compute",
        "summary": "Exécute un script Python nommé dans le workspace VPS (Monte Carlo 100k, grille de paramètres) et rapatrie JSON/CSV.",
        "benefit": "Libère le CPU et la batterie du Mac pour les simulations lourdes.",
        "outputs": ["summary.json", "trades.csv", "runner.log"],
        "fields": [
            {"key": "script_rel", "label": "Script relatif à remote_work_dir", "type": "text", "default": "scripts/run_batch.py"},
            {"key": "script_args", "label": "Arguments (JSON dict ou flags simples)", "type": "text", "default": "--trials 50000"},
            {"key": "output_name", "label": "Fichier résultat attendu", "type": "text", "default": "result.json"},
        ],
    },
    "vps_health": {
        "id": "vps_health",
        "name": "Diagnostic système & MT5 du VPS",
        "category": "system",
        "summary": "Relève CPU, RAM libre, espace disque, uptime et instances MetaTrader actives sur le VPS.",
        "benefit": "Vérifie la capacité disponible avant de lancer un gros lot de backtests ou d'optimisations.",
        "outputs": ["summary.json", "runner.log"],
        "fields": [],
    },
}


def list_profiles() -> list[dict]:
    return list(TASK_PROFILES.values())


def _safe_arg_tokens(raw: object) -> list[str]:
    s = str(raw or "").strip()
    if not s:
        return []
    if _SHELL_BAD_RE.search(s):
        raise VpsError("arguments script : caractères shell interdits")
    tokens = shlex.split(s)
    for t in tokens:
        if not re.fullmatch(r"[A-Za-z0-9._:/=+-]{1,120}", t):
            raise VpsError(f"argument non autorisé : {t}")
    return tokens


def _win_join(base: str, *parts: str) -> str:
    clean = [base.rstrip("\\/")] + [p.strip("\\/") for p in parts if p]
    return "\\".join(clean)


def _posix_join(base: str, *parts: str) -> str:
    clean = [base.rstrip("/")] + [p.strip("/") for p in parts if p]
    return "/".join(clean)


def _build_plan(kind: str, params: dict, cfg: dict, job_uid: str) -> dict:
    if kind not in TASK_PROFILES:
        raise VpsError(f"profil de tâche inconnu : {kind}")

    is_win = cfg.get("os_type", "windows") == "windows"
    work_dir = cfg.get("remote_work_dir") or DEFAULT_CONFIG["remote_work_dir"]
    job_remote_dir = _win_join(work_dir, "jobs", job_uid) if is_win else _posix_join(work_dir, "jobs", job_uid)
    ini_content: str | None = None
    steps: list[dict] = []
    symbol = ""
    timeframe = ""
    strategy_id = str(params.get("strategy_id") or "").strip()[:80]

    if kind in {"mt5_backtest", "mt5_optimization"}:
        p = dict(params)
        if kind == "mt5_optimization" and "optimization" not in p:
            p["optimization"] = 2
        symbol = str(p.get("symbol") or "EURUSD").strip().upper()
        timeframe = str(p.get("timeframe") or "H1").strip().upper()
        report_base = f"{job_uid}_rep"
        ini_content = build_mt5_ini(p, remote_report=report_base)

        remote_ini = _win_join(job_remote_dir, "tester.ini") if is_win else _posix_join(job_remote_dir, "tester.ini")
        remote_rep = _win_join(job_remote_dir, "mt5_report.out") if is_win else _posix_join(cfg["mt5_data_dir"], f"{report_base}.htm")
        term = cfg["mt5_terminal_path"]
        target = _target_spec(cfg) or "<user>@<vps>"

        if is_win:
            mt_tester = _win_join(work_dir, "mt5_tester")
            mt_ini = _win_join(mt_tester, f"{job_uid}.ini")
            prep_ps = (
                f"$w={_ps_quote(job_remote_dir)};$mt={_ps_quote(mt_tester)};$term={_ps_quote(term)};"
                "New-Item -ItemType Directory -Force -Path $w,$mt|Out-Null;"
                "$pf=Split-Path $term;"
                "$td=Get-ChildItem (Join-Path $env:APPDATA 'MetaQuotes\\Terminal') -Directory -ErrorAction SilentlyContinue|"
                "Where-Object{$_.Name -notin @('Common','Community','Help') -and (Test-Path (Join-Path $_.FullName 'MQL5\\Experts'))}|"
                "Sort-Object LastWriteTime -Descending|Select-Object -First 1 -ExpandProperty FullName;"
                "if(-not $td){throw 'Dossier Terminal MT5 introuvable'};"
                "foreach($f in @('terminal64.exe','metatester64.exe','MetaEditor64.exe')){"
                "  $src=Join-Path $pf $f;$dst=Join-Path $mt $f;"
                "  if((Test-Path $src) -and -not (Test-Path $dst)){Copy-Item $src $dst -Force}"
                "};"
                "if(-not (Test-Path (Join-Path $mt 'MQL5'))){cmd /c mklink /J \"$mt\\MQL5\" \"$td\\MQL5\"|Out-Null};"
                "if(-not (Test-Path (Join-Path $mt 'config'))){Copy-Item \"$td\\config\" \"$mt\\config\" -Recurse -Force};"
                "if((Test-Path (Join-Path $mt 'bases')) -and ((Get-Item (Join-Path $mt 'bases')).Attributes -band [IO.FileAttributes]::ReparsePoint)){cmd /c rmdir \"$mt\\bases\"|Out-Null};"
                "if(-not (Test-Path (Join-Path $mt 'bases'))){robocopy \"$td\\bases\" \"$mt\\bases\" /E /NFL /NDL /NJH /NJS /NP|Out-Null};"
                "Remove-Item \"$env:APPDATA\\MetaQuotes\\Terminal\\*\\liveupdate\" -Recurse -Force -ErrorAction SilentlyContinue;"
                "Write-Output 'PREP_OK'"
            )
            run_ps = (
                f"$mt={_ps_quote(mt_tester)};$ini={_ps_quote(mt_ini)};$w={_ps_quote(job_remote_dir)};"
                f"$srcIni={_ps_quote(remote_ini)};$repBase={_ps_quote(report_base)};$outFile={_ps_quote(remote_rep)};"
                "Copy-Item $srcIni $ini -Force;"
                "$tname='HoracleMT5_' + [guid]::NewGuid().ToString('N').Substring(0,8);"
                "$act=New-ScheduledTaskAction -Execute (Join-Path $mt 'terminal64.exe') -Argument \"/portable /skipupdate /config:`\"$ini`\"\";"
                "$pr=New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited;"
                "Register-ScheduledTask -TaskName $tname -Action $act -Principal $pr -Force|Out-Null;"
                "Start-ScheduledTask -TaskName $tname;"
                "Start-Sleep -Seconds 3;"
                "for($i=0;$i -lt 360;$i++){"
                "  $tp=@(Get-Process -Name terminal64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -like '*mt5_tester*'});"
                "  if($tp.Count -eq 0 -and $i -ge 2){break};"
                "  Start-Sleep -Seconds 1"
                "};"
                "Unregister-ScheduledTask -TaskName $tname -Confirm:$false -ErrorAction SilentlyContinue;"
                "$rep=Get-ChildItem $mt -Filter \"$repBase*\" -File -ErrorAction SilentlyContinue|"
                "Where-Object{$_.Extension -in '.xml','.htm','.html'}|Sort-Object Length -Descending|Select-Object -First 1;"
                "if(-not $rep){"
                "  $tlog=Get-ChildItem \"$mt\\Tester\\logs\" -File -ErrorAction SilentlyContinue|Sort-Object LastWriteTime -Descending|Select-Object -First 1;"
                "  $mlog=Get-ChildItem \"$mt\\logs\" -File -ErrorAction SilentlyContinue|Sort-Object LastWriteTime -Descending|Select-Object -First 1;"
                "  $hint=if($tlog){(Get-Content $tlog.FullName -Tail 10) -join '; '}elseif($mlog){(Get-Content $mlog.FullName -Tail 10) -join '; '}else{'aucun log'};"
                "  throw \"Rapport MT5 absent ($hint)\""
                "};"
                "Copy-Item $rep.FullName $outFile -Force;"
                "Copy-Item $rep.FullName (Join-Path $w $rep.Name) -Force;"
                "Remove-Item $ini -Force -ErrorAction SilentlyContinue;"
                "Write-Output ('REPORT_OK ' + $rep.Name + ' ' + $rep.Length)"
            )
            mk_cmd = _ps_encoded(prep_ps)
            run_cmd = _ps_encoded(run_ps)
        else:
            mk_cmd = f"mkdir -p {shlex.quote(job_remote_dir)}"
            run_cmd = f"{shlex.quote(term)} /config:{shlex.quote(remote_ini)}"

        steps = [
            {"label": "Préparer dossier job et testeur MT5 isolé", "argv": build_ssh_argv(cfg, mk_cmd, allow_unconfigured=True)},
            {"label": "Envoyer tester.ini", "argv": build_scp_argv(cfg, "tester.ini", f"{target}:{_scp_remote_path(remote_ini, is_win)}", allow_unconfigured=True)},
            {"label": "Exécuter MetaTrader 5 Strategy Tester", "argv": build_ssh_argv(cfg, run_cmd, allow_unconfigured=True)},
            {"label": "Rapatrier rapport MT5", "argv": build_scp_argv(cfg, f"{target}:{_scp_remote_path(remote_rep, is_win)}", "mt5_report.out", allow_unconfigured=True)},
        ]

    elif kind == "mt5_compile":
        src = _clean_path_str(params.get("source_mq5") or r"Experts\Horacle\ExampleEA.mq5", "source .mq5")
        meta = cfg["mt5_metaeditor_path"]
        remote_log = _win_join(job_remote_dir, "compile.log") if is_win else _posix_join(job_remote_dir, "compile.log")
        target = _target_spec(cfg) or "<user>@<vps>"
        if is_win:
            compile_ps = (
                f"$w={_ps_quote(job_remote_dir)};$src={_ps_quote(src)};$meta={_ps_quote(meta)};$rlog={_ps_quote(remote_log)};"
                "New-Item -ItemType Directory -Force -Path $w|Out-Null;"
                "if(-not [IO.Path]::IsPathRooted($src)){"
                "  $td=Get-ChildItem (Join-Path $env:APPDATA 'MetaQuotes\\Terminal') -Directory -ErrorAction SilentlyContinue|"
                "  Where-Object{$_.Name -notin @('Common','Community','Help') -and (Test-Path (Join-Path $_.FullName 'MQL5'))}|"
                "  Sort-Object LastWriteTime -Descending|Select-Object -First 1 -ExpandProperty FullName;"
                "  if($td){$src=Join-Path (Join-Path $td 'MQL5') $src}"
                "};"
                "if(-not (Test-Path -LiteralPath $src)){throw \"Source MQL5 introuvable: $src\"};"
                "Start-Process -FilePath $meta -ArgumentList \"/compile:`\"$src`\" /log:`\"$rlog`\"\" -Wait|Out-Null;"
                "if(-not (Test-Path -LiteralPath $rlog)){throw 'compile.log absent'};"
                "$txt=Get-Content -LiteralPath $rlog -Raw;"
                "Write-Output $txt;"
                "if($txt -notmatch 'Result:\\s*0\\s+errors'){exit 1}"
            )
            cmd = _ps_encoded(compile_ps)
        else:
            cmd = f"mkdir -p {shlex.quote(job_remote_dir)} && {shlex.quote(meta)} /compile:{shlex.quote(src)} /log:{shlex.quote(remote_log)}"
        steps = [
            {"label": "Compiler MQL5 via MetaEditor", "argv": build_ssh_argv(cfg, cmd, allow_unconfigured=True)},
            {"label": "Rapatrier compile.log", "argv": build_scp_argv(cfg, f"{target}:{_scp_remote_path(remote_log, is_win)}", "compile.log", allow_unconfigured=True)},
        ]

    elif kind == "mt5_tick_export":
        symbol = str(params.get("symbol") or "EURUSD").strip().upper()
        if not _SYMBOL_RE.fullmatch(symbol):
            raise VpsError("symbole invalide")
        glob_pat = _clean_path_str(params.get("remote_glob") or "ticks_*.csv", "motif export")
        src_glob = _win_join(cfg["mt5_data_dir"], glob_pat) if is_win else _posix_join(cfg["mt5_data_dir"], glob_pat)
        target = _target_spec(cfg) or "<user>@<vps>"
        steps = [
            {"label": "Rapatrier export ticks / historique", "argv": build_scp_argv(cfg, f"{target}:{_scp_remote_path(src_glob, is_win)}", ".", allow_unconfigured=True)},
        ]

    elif kind == "mt5_live_pull":
        sub = _clean_path_str(params.get("remote_subdir") or "horacle_track", "sous-dossier Common\\Files")
        src_dir = _win_join(cfg["mt5_data_dir"], sub) if is_win else _posix_join(cfg["mt5_data_dir"], sub)
        target = _target_spec(cfg) or "<user>@<vps>"
        steps = [
            {"label": "Rapatrier relevés live MT5", "argv": build_scp_argv(cfg, f"{target}:{_scp_remote_path(src_dir, is_win)}", ".", recursive=True, allow_unconfigured=True)},
        ]

    elif kind == "mt5_ea_sync":
        bundle = _clean_path_str(params.get("bundle_name") or "staging_ea", "nom du bundle")
        local_dir = _clean_path_str(params.get("local_bundle_dir") or "", "dossier local", allow_empty=True)
        dst = _win_join(work_dir, "staging", bundle) if is_win else _posix_join(work_dir, "staging", bundle)
        target = _target_spec(cfg) or "<user>@<vps>"
        mk_cmd = _ps_encoded(f"New-Item -ItemType Directory -Force -Path {_ps_quote(dst)}|Out-Null") if is_win else f"mkdir -p {shlex.quote(dst)}"
        is_dir = bool(local_dir and Path(os.path.expanduser(local_dir)).is_dir())
        steps = [
            {"label": "Créer dossier staging VPS", "argv": build_ssh_argv(cfg, mk_cmd, allow_unconfigured=True)},
            {"label": "Transférer bundle EA + .set", "argv": build_scp_argv(cfg, os.path.expanduser(local_dir) if local_dir else "<dossier_local>", f"{target}:{_scp_remote_path(dst, is_win)}", recursive=is_dir, allow_unconfigured=True)},
        ]

    elif kind == "python_offload":
        script_rel = _clean_path_str(params.get("script_rel") or "scripts/run_batch.py", "script_rel")
        out_name = _clean_path_str(params.get("output_name") or "result.json", "output_name")
        args = _safe_arg_tokens(params.get("script_args"))
        py = cfg.get("remote_python") or "python"
        remote_script = _win_join(work_dir, script_rel) if is_win else _posix_join(work_dir, script_rel)
        remote_out = _win_join(job_remote_dir, out_name) if is_win else _posix_join(job_remote_dir, out_name)
        target = _target_spec(cfg) or "<user>@<vps>"
        if is_win:
            arg_str = " ".join(_ps_quote(a) for a in args)
            py_ps = (
                f"New-Item -ItemType Directory -Force -Path {_ps_quote(job_remote_dir)}|Out-Null;"
                f"& {_ps_quote(py)} {_ps_quote(remote_script)} {arg_str} --output {_ps_quote(remote_out)}"
            )
            cmd = _ps_encoded(py_ps)
        else:
            cmd = " ".join(["mkdir", "-p", shlex.quote(job_remote_dir), "&&", shlex.quote(py), shlex.quote(remote_script), *map(shlex.quote, args), "--output", shlex.quote(remote_out)])
        steps = [
            {"label": "Exécuter batch Python sur VPS", "argv": build_ssh_argv(cfg, cmd, allow_unconfigured=True)},
            {"label": "Rapatrier sortie JSON / CSV", "argv": build_scp_argv(cfg, f"{target}:{_scp_remote_path(remote_out, is_win)}", out_name, allow_unconfigured=True)},
        ]

    elif kind == "vps_health":
        cmd = _health_remote_cmd(cfg)
        steps = [{"label": "Sonde CPU / RAM / Disque / MT5", "argv": build_ssh_argv(cfg, cmd, allow_unconfigured=True)}]

    preview = "\n".join(f"# {s['label']}\n{' '.join(shlex.quote(a) for a in s['argv'])}" for s in steps)
    return {
        "kind": kind,
        "profile": TASK_PROFILES[kind],
        "symbol": symbol,
        "timeframe": timeframe,
        "strategy_id": strategy_id,
        "remote_dir": job_remote_dir,
        "ini_content": ini_content,
        "steps": steps,
        "command_preview": preview,
    }


_LOCAL_HEALTH_PS1 = Path(__file__).resolve().parents[1] / "scripts" / "vps_health.ps1"
_REMOTE_HEALTH_PS1 = r"C:\HoracleVPS\scripts\vps_health.ps1"


def _health_remote_cmd(cfg: dict) -> str:
    if cfg.get("os_type", "windows") == "windows":
        return (
            "powershell -NoProfile -ExecutionPolicy Bypass -Command "
            f"\"if(Test-Path '{_REMOTE_HEALTH_PS1}'){{& '{_REMOTE_HEALTH_PS1}'}}"
            "else{Write-Output 'MISSING_HEALTH_SCRIPT'}\""
        )
    return (
        "python3 -c \"import json,os,shutil;d=shutil.disk_usage('/');"
        "print(json.dumps({'os':os.uname().sysname,'load_1m':round(os.getloadavg()[0],2),"
        "'disk_free_gb':round(d.free/1e9,1)}))\""
    )


def _auto_deploy_health_script(cfg: dict) -> bool:
    if not _LOCAL_HEALTH_PS1.is_file():
        return False
    target = _target_spec(cfg)
    if not target:
        return False
    try:
        mk = build_ssh_argv(cfg, _ps_encoded("New-Item -ItemType Directory -Force -Path 'C:\\HoracleVPS\\scripts' | Out-Null"))
        subprocess.run(mk, capture_output=True, timeout=15, check=False)
        dst = f"{target}:{_scp_remote_path(_REMOTE_HEALTH_PS1, is_win=True)}"
        scp_argv = build_scp_argv(cfg, str(_LOCAL_HEALTH_PS1), dst)
        res = subprocess.run(scp_argv, capture_output=True, timeout=20, check=False)
        return res.returncode == 0
    except OSError:
        return False


def preview_task(kind: str, params: dict | None = None, cfg: dict | None = None) -> dict:
    c = cfg or load_config()
    plan = _build_plan(kind, params or {}, c, "preview-dryrun")
    return {
        "ok": True,
        "kind": kind,
        "command_preview": plan["command_preview"],
        "ini_content": plan["ini_content"],
        "remote_dir": plan["remote_dir"],
        "steps": [{"label": s["label"], "cmd": " ".join(shlex.quote(a) for a in s["argv"])} for s in plan["steps"]],
    }


def _new_job_uid(kind: str) -> str:
    ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return f"{ts}-{kind}-{uuid.uuid4().hex[:6]}"


def _list_artifacts(job_dir: Path) -> list[dict]:
    if not job_dir.is_dir():
        return []
    out = []
    for p in sorted(job_dir.iterdir()):
        if not p.is_file() or p.name.startswith("."):
            continue
        out.append({"name": p.name, "size": p.stat().st_size, "kind": p.suffix.lstrip(".").lower() or "file"})
    return out


def _append_log(job_dir: Path, line: str) -> None:
    with (job_dir / "runner.log").open("a", encoding="utf-8") as f:
        f.write(f"[{_now_iso()}] {line}\n")


def create_job(
    kind: str,
    params: dict | None = None,
    *,
    dry_run: bool = True,
    title: str = "",
    strategy_id: str = "",
) -> dict:
    cfg = load_config()
    p = dict(params or {})
    if strategy_id and not p.get("strategy_id"):
        p["strategy_id"] = strategy_id
    if not dry_run:
        _require_ready(cfg)

    uid = _new_job_uid(kind)
    plan = _build_plan(kind, p, cfg, uid)
    job_dir = RESULTS_DIR / uid
    job_dir.mkdir(parents=True, exist_ok=True)

    job_title = (title or "").strip() or (
        f"{TASK_PROFILES[kind]['name']}"
        + (f" · {plan['symbol']}" if plan["symbol"] else "")
        + (f" {plan['timeframe']}" if plan["timeframe"] else "")
    )
    if plan["ini_content"]:
        (job_dir / "tester.ini").write_text(plan["ini_content"], encoding="utf-8")
    (job_dir / "plan.txt").write_text(plan["command_preview"] + "\n", encoding="utf-8")
    (job_dir / "meta.json").write_text(
        json.dumps({"job_uid": uid, "kind": kind, "title": job_title, "dry_run": dry_run, "params": p}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _append_log(job_dir, f"Job créé ({'dry-run / préparé' if dry_run else 'file d’exécution VPS'}).")

    job = store.add_vps_job({
        "job_uid": uid,
        "kind": kind,
        "title": job_title,
        "strategy_id": plan["strategy_id"],
        "symbol": plan["symbol"],
        "timeframe": plan["timeframe"],
        "status": "prepared" if dry_run else "queued",
        "dry_run": dry_run,
        "params": p,
        "command_preview": plan["command_preview"],
        "ini_content": plan["ini_content"],
        "artifacts": _list_artifacts(job_dir),
        "local_dir": str(job_dir),
        "remote_dir": plan["remote_dir"],
    })
    store.log_event(f"vps:{kind}", "prepare" if dry_run else "queue", True, uid)

    if not dry_run:
        threading.Thread(target=_run_job_bg, args=(uid,), daemon=True).start()
    return job


def run_prepared_job(job_uid: str) -> dict:
    job = store.vps_job(job_uid)
    if not job:
        raise VpsError(f"job introuvable : {job_uid}")
    if job["status"] not in {"prepared", "failed"}:
        raise VpsError(f"le job est déjà au statut {job['status']}")
    cfg = load_config()
    _require_ready(cfg)
    plan = _build_plan(job["kind"], job.get("params") or {}, cfg, job_uid)
    job_dir = Path(job.get("local_dir") or (RESULTS_DIR / job_uid))
    job_dir.mkdir(parents=True, exist_ok=True)
    if plan["ini_content"]:
        (job_dir / "tester.ini").write_text(plan["ini_content"], encoding="utf-8")
    (job_dir / "plan.txt").write_text(plan["command_preview"] + "\n", encoding="utf-8")
    updated = store.update_vps_job(job_uid, {
        "status": "queued",
        "dry_run": False,
        "command_preview": plan["command_preview"],
        "ini_content": plan["ini_content"],
        "remote_dir": plan["remote_dir"],
        "error": None,
    })
    _append_log(job_dir, "Mise en file pour exécution sur le VPS.")
    store.log_event(f"vps:{job['kind']}", "queue", True, job_uid)
    threading.Thread(target=_run_job_bg, args=(job_uid,), daemon=True).start()
    return updated or job


def _run_job_bg(job_uid: str) -> None:
    job = store.vps_job(job_uid)
    if not job:
        return
    cfg = load_config()
    job_dir = Path(job.get("local_dir") or (RESULTS_DIR / job_uid))
    job_dir.mkdir(parents=True, exist_ok=True)
    store.update_vps_job(job_uid, {"status": "running", "started_at": time.time(), "error": None})

    try:
        plan = _build_plan(job["kind"], job.get("params") or {}, cfg, job_uid)
        timeout = int(cfg.get("command_timeout") or 900)
        last_rc = 0
        last_out = ""
        for step in plan["steps"]:
            _append_log(job_dir, f"Étape : {step['label']}")
            proc = subprocess.Popen(
                step["argv"],
                cwd=str(job_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            with _PROC_LOCK:
                _RUNNING_PROCS[job_uid] = proc
            try:
                out, _ = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, _ = proc.communicate()
                raise VpsError(f"timeout ({timeout} s) sur l'étape « {step['label']} »")
            finally:
                with _PROC_LOCK:
                    _RUNNING_PROCS.pop(job_uid, None)
            last_rc = proc.returncode or 0
            last_out = out or ""
            if last_out.strip():
                _append_log(job_dir, last_out.strip()[:4000])
            if last_rc != 0:
                raise VpsError(f"code retour {last_rc} sur « {step['label']} »")

        summary = _finalize_job_outputs(job["kind"], job_dir, last_out)
        done_job = store.update_vps_job(job_uid, {
            "status": "completed",
            "finished_at": time.time(),
            "exit_code": last_rc,
            "summary": summary,
            "artifacts": _list_artifacts(job_dir),
        })
        store.log_event(f"vps:{job['kind']}", "complete", True, job_uid)
        try:
            from . import vps_positions
            vps_positions.notify_job_finished(done_job or {**job, "status": "completed", "summary": summary})
        except Exception as notify_exc:
            _append_log(job_dir, f"Notification fin de job ignorée : {notify_exc}")
    except Exception as exc:
        _append_log(job_dir, f"ERREUR : {exc}")
        cur = store.vps_job(job_uid)
        if cur and cur["status"] != "cancelled":
            failed_job = store.update_vps_job(job_uid, {
                "status": "failed",
                "finished_at": time.time(),
                "error": str(exc)[:1000],
                "artifacts": _list_artifacts(job_dir),
            })
            store.log_event(f"vps:{job['kind']}", "complete", False, f"{job_uid} : {exc}")
            try:
                from . import vps_positions
                vps_positions.notify_job_finished(failed_job or {**job, "status": "failed", "error": str(exc)})
            except Exception as notify_exc:
                _append_log(job_dir, f"Notification échec job ignorée : {notify_exc}")


def _finalize_job_outputs(kind: str, job_dir: Path, stdout_text: str) -> dict | None:
    if kind == "vps_health" and stdout_text.strip():
        try:
            data = json.loads(stdout_text.strip().splitlines()[-1])
            if isinstance(data, dict):
                (job_dir / "summary.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                return data
        except ValueError:
            pass
    if kind == "mt5_compile" and (job_dir / "compile.log").is_file():
        txt = _read_text_auto(job_dir / "compile.log")
        m = re.search(r"Result:\s*(\d+)\s+errors?,\s*(\d+)\s+warnings?,\s*(\d+)\s*ms", txt, re.IGNORECASE)
        summary = {
            "errors": int(m.group(1)) if m else None,
            "warnings": int(m.group(2)) if m else None,
            "elapsed_ms": int(m.group(3)) if m else None,
            "ok": bool(m and int(m.group(1)) == 0),
        }
        (job_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        return summary
    mt5_candidates = [
        p for p in sorted(job_dir.iterdir())
        if p.is_file() and (p.suffix.lower() in {".xml", ".html", ".htm"} or p.name == "mt5_report.out")
    ]
    if mt5_candidates:
        parsed = parse_mt5_report(_read_text_auto(mt5_candidates[0]))
        _write_parsed_outputs(job_dir, parsed)
        return parsed["summary"]
    json_files = [p for p in job_dir.iterdir() if p.is_file() and p.suffix.lower() == ".json" and p.name not in {"meta.json", "summary.json"}]
    if json_files:
        parsed = parse_json_result(_read_text_auto(json_files[0]))
        _write_parsed_outputs(job_dir, parsed)
        return parsed["summary"]
    csv_files = [p for p in job_dir.iterdir() if p.is_file() and p.suffix.lower() == ".csv" and p.name != "trades.csv"]
    if csv_files:
        parsed = parse_csv_result(_read_text_auto(csv_files[0]))
        _write_parsed_outputs(job_dir, parsed)
        return parsed["summary"]
    transferred = [p for p in sorted(job_dir.iterdir()) if p.is_file() and p.name not in {"meta.json", "plan.txt", "runner.log", "tester.ini", "summary.json"}]
    if transferred:
        summary = {"files_count": len(transferred), "total_bytes": sum(p.stat().st_size for p in transferred)}
        (job_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        return summary
    return None


def cancel_job(job_uid: str) -> dict:
    job = store.vps_job(job_uid)
    if not job:
        raise VpsError(f"job introuvable : {job_uid}")
    with _PROC_LOCK:
        proc = _RUNNING_PROCS.get(job_uid)
    if proc and proc.poll() is None:
        proc.terminate()
    updated = store.update_vps_job(job_uid, {"status": "cancelled", "finished_at": time.time()})
    job_dir = Path(job.get("local_dir") or (RESULTS_DIR / job_uid))
    if job_dir.is_dir():
        _append_log(job_dir, "Job annulé par l'utilisateur.")
    store.log_event(f"vps:{job['kind']}", "cancel", True, job_uid)
    return updated or job


# ── Parseurs de résultats (MT5 XML/HTML, JSON, CSV) ─────────────────────────

_METRIC_ALIASES = {
    "net_profit": ("net_profit", "total_net_profit", "totalnetprofit", "profit_net", "total net profit", "netprofit", "profit total net"),
    "gross_profit": ("gross_profit", "gross profit", "grossprofit", "profit brut"),
    "gross_loss": ("gross_loss", "gross loss", "grossloss", "perte brut", "perte brute"),
    "profit_factor": ("profit_factor", "profit factor", "profitfactor", "facteur de profit"),
    "expected_payoff": ("expected_payoff", "expected payoff", "expectedpayoff", "remboursement attendu", "espérance mathématique"),
    "sharpe_ratio": ("sharpe_ratio", "sharpe ratio", "sharperatio", "sharpe", "ratio de sharpe"),
    "recovery_factor": ("recovery_factor", "recovery factor", "recoveryfactor", "facteur de récupération"),
    "max_drawdown_pct": ("max_drawdown_pct", "maxdrawdownpct", "balance drawdown relative", "equity drawdown relative", "max drawdown %", "max_dd_pct", "solde drawdown relatif", "fond drawdown relatif"),
    "max_drawdown_abs": ("max_drawdown_abs", "maxdrawdownabs", "balance drawdown maximal", "equity drawdown maximal", "max drawdown", "solde drawdown maximal", "fond drawdown maximal"),
    "total_trades": ("total_trades", "total trades", "totaltrades", "trades", "total_deals", "totaldeals", "nb trades", "opérations au total"),
    "win_rate_pct": ("win_rate_pct", "winratepct", "profit trades (% of total)", "win_rate", "winrate", "positions gagnantes (% du total)"),
    "long_trades": ("long_trades", "long trades", "longtrades", "positions longues (gagnées %)"),
    "short_trades": ("short_trades", "short trades", "shorttrades", "positions courtes (gagnées %)"),
}


def _to_float(val: object) -> float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    if not isinstance(val, str):
        return None
    cleaned = val.strip().replace("\xa0", "").replace(" ", "").replace(",", ".")
    m = re.search(r"[-+]?\d+(?:\.\d+)?", cleaned)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _to_pct_parens(val: object) -> float | None:
    if isinstance(val, str):
        m = re.search(r"\(\s*([-+]?\d+(?:[.,]\d+)?)\s*%\s*\)", val)
        if m:
            return _to_float(m.group(1))
    return _to_float(val)


def _normalize_metrics(raw: dict) -> dict:
    lowered = {str(k).strip().lower(): v for k, v in raw.items()}
    summary: dict = {}
    for canonical, aliases in _METRIC_ALIASES.items():
        for alias in aliases:
            if alias in lowered:
                val = _to_pct_parens(lowered[alias]) if canonical == "win_rate_pct" else _to_float(lowered[alias])
                if val is not None:
                    summary[canonical] = int(val) if canonical in {"total_trades", "long_trades", "short_trades"} else round(val, 4)
                    break
    for k, v in raw.items():
        if k not in summary and isinstance(v, (str, int, float, bool)) and len(str(k)) <= 64:
            summary.setdefault("extra", {})[k] = v
    return summary


def parse_mt5_report(content: str) -> dict:
    """Extrait métriques et trades éventuels d'un rapport Strategy Tester MT5 (XML ou HTML, FR ou EN)."""
    text = (content or "").lstrip("\ufeff").strip()
    if not text:
        raise VpsError("rapport MT5 vide")
    raw_metrics: dict = {}
    trades: list[dict] = []

    if text.lstrip().startswith("<") and "<html" not in text[:500].lower() and "<!doctype html" not in text[:500].lower():
        try:
            root = ET.fromstring(text)
            for el in root.iter():
                tag = el.tag.split("}")[-1].strip()
                if el.attrib and ("name" in el.attrib or "key" in el.attrib):
                    k = el.attrib.get("name") or el.attrib.get("key")
                    v = el.attrib.get("value") or (el.text or "").strip()
                    if k and v:
                        raw_metrics[k] = v
                elif len(el) == 0 and el.text and el.text.strip():
                    raw_metrics[tag] = el.text.strip()
            for row in root.findall(".//Trade") + root.findall(".//Deal") + root.findall(".//trade") + root.findall(".//deal"):
                rec = {c.tag.split("}")[-1]: (c.text or "").strip() for c in row if (c.text or "").strip()}
                rec.update(row.attrib)
                if rec:
                    trades.append(rec)
        except ET.ParseError:
            pass

    if not raw_metrics:
        # Extraction des métriques et de la table Transactions / Deals des rapports HTML MT5
        all_rows = re.findall(r"<tr[^>]*>(.*?)</tr>", text, flags=re.IGNORECASE | re.DOTALL)
        deal_headers: list[str] | None = None
        for r in all_rows:
            raw_cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, flags=re.IGNORECASE | re.DOTALL)
            clean = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in raw_cells]
            if not any(clean):
                continue
            for i in range(len(clean) - 1):
                k = clean[i].rstrip(":")
                v = clean[i + 1]
                if k and v and any(k.lower() in aliases for aliases in _METRIC_ALIASES.values()):
                    raw_metrics[k] = v
            low = [c.lower() for c in clean]
            if deal_headers is None and len(clean) >= 8 and ("profit" in low) and ("ordre" in low or "order" in low or "deal" in low or "opération" in low):
                deal_headers = clean
                continue
            if deal_headers is not None and len(clean) >= len(deal_headers) - 2 and re.match(r"^\d{4}\.\d{2}\.\d{2}", clean[0]):
                rec = {deal_headers[idx]: (clean[idx] if idx < len(clean) else "") for idx in range(len(deal_headers))}
                trades.append(rec)

    if not raw_metrics:
        raise VpsError("aucune métrique MT5 reconnue dans le rapport")
    return {"summary": _normalize_metrics(raw_metrics), "trades": trades}


def parse_json_result(content: str) -> dict:
    try:
        data = json.loads(content)
    except ValueError as exc:
        raise VpsError(f"JSON invalide : {exc}") from exc
    if isinstance(data, list):
        trades = [r for r in data if isinstance(r, dict)]
        return {"summary": _derive_csv_summary(trades), "trades": trades}
    if not isinstance(data, dict):
        raise VpsError("objet ou tableau JSON attendu")
    metrics_src = data.get("summary") if isinstance(data.get("summary"), dict) else data.get("metrics") if isinstance(data.get("metrics"), dict) else data
    trades = data.get("trades") if isinstance(data.get("trades"), list) else []
    trades = [r for r in trades if isinstance(r, dict)]
    summary = _normalize_metrics(metrics_src)
    if trades and "total_trades" not in summary:
        summary["total_trades"] = len(trades)
    return {"summary": summary, "trades": trades}


def _derive_csv_summary(rows: list[dict]) -> dict:
    summary: dict = {"total_trades": len(rows)}
    if not rows:
        return summary
    cols = list(rows[0].keys())
    summary["columns"] = cols
    profit_col = next((c for c in cols if c.lower() in {"profit", "pnl", "net_profit", "pnl_eur", "pnl_usd"}), None)
    if profit_col:
        profits = [_to_float(r.get(profit_col)) for r in rows]
        nums = [p for p in profits if p is not None]
        if nums:
            wins = [p for p in nums if p > 0]
            losses = [p for p in nums if p < 0]
            summary["net_profit"] = round(sum(nums), 2)
            summary["gross_profit"] = round(sum(wins), 2)
            summary["gross_loss"] = round(sum(losses), 2)
            summary["win_rate_pct"] = round(100.0 * len(wins) / len(nums), 2)
            if losses and abs(sum(losses)) > 0:
                summary["profit_factor"] = round(sum(wins) / abs(sum(losses)), 3)
    return summary


def parse_csv_result(content: str) -> dict:
    text = (content or "").strip()
    if not text:
        raise VpsError("fichier CSV vide")
    sample = text[:2048]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    rows = [dict(r) for r in reader if any((v or "").strip() for v in r.values())]
    if not rows:
        raise VpsError("aucune ligne exploitable dans le CSV")
    return {"summary": _derive_csv_summary(rows), "trades": rows}


def _write_parsed_outputs(job_dir: Path, parsed: dict) -> None:
    (job_dir / "summary.json").write_text(
        json.dumps(parsed["summary"], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    trades = parsed.get("trades") or []
    if trades:
        cols: list[str] = []
        for row in trades:
            for k in row:
                if k not in cols:
                    cols.append(k)
        with (job_dir / "trades.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=cols)
            writer.writeheader()
            for row in trades:
                writer.writerow({k: row.get(k, "") for k in cols})


def import_result(
    filename: str,
    content: str,
    *,
    fmt: str = "auto",
    title: str = "",
    strategy_id: str = "",
    symbol: str = "",
    timeframe: str = "",
) -> dict:
    """Importe un résultat local (JSON, CSV ou rapport XML/HTML MT5) pour inspection dans l'Orchestrator."""
    clean_name = Path((filename or "result.json").strip()).name
    if not clean_name or _SHELL_BAD_RE.search(clean_name):
        raise VpsError("nom de fichier invalide")
    if len(content.encode("utf-8", errors="replace")) > 10 * 1024 * 1024:
        raise VpsError("fichier trop volumineux (max 10 Mo)")

    detected = (fmt or "auto").strip().lower()
    if detected == "auto":
        ext = Path(clean_name).suffix.lower()
        if ext == ".json":
            detected = "json"
        elif ext == ".csv":
            detected = "csv"
        elif ext in {".xml", ".html", ".htm"}:
            detected = "mt5"
        elif content.lstrip().startswith(("{", "[")):
            detected = "json"
        elif content.lstrip().startswith("<"):
            detected = "mt5"
        else:
            detected = "csv"

    if detected == "json":
        parsed = parse_json_result(content)
    elif detected == "csv":
        parsed = parse_csv_result(content)
    elif detected == "mt5":
        parsed = parse_mt5_report(content)
    else:
        raise VpsError("format supporté : auto | json | csv | mt5")

    uid = _new_job_uid("import")
    job_dir = RESULTS_DIR / uid
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / clean_name).write_text(content, encoding="utf-8")
    _write_parsed_outputs(job_dir, parsed)
    _append_log(job_dir, f"Résultat importé depuis {clean_name} (format {detected}).")

    job_title = (title or "").strip() or f"Import · {clean_name}"
    job = store.add_vps_job({
        "job_uid": uid,
        "kind": "mt5_backtest",
        "title": job_title,
        "strategy_id": strategy_id,
        "symbol": symbol.upper() if symbol else "",
        "timeframe": timeframe.upper() if timeframe else "",
        "status": "completed",
        "dry_run": False,
        "params": {"imported_from": clean_name, "format": detected},
        "summary": parsed["summary"],
        "artifacts": _list_artifacts(job_dir),
        "exit_code": 0,
        "local_dir": str(job_dir),
    })
    store.log_event("vps:import", "import", True, f"{uid} ({clean_name})")
    return job


def _read_trades_preview(job_dir: Path, limit: int = 100) -> dict:
    p = job_dir / "trades.csv"
    if not p.is_file():
        return {"headers": [], "rows": [], "total_rows": 0}
    with p.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.reader(f)
        headers = next(reader, [])
        rows = []
        total = 0
        for row in reader:
            total += 1
            if len(rows) < limit:
                rows.append(row)
    return {"headers": headers, "rows": rows, "total_rows": total}


def get_job_detail(job_uid: str) -> dict | None:
    job = store.vps_job(job_uid)
    if not job:
        return None
    job_dir = Path(job.get("local_dir") or (RESULTS_DIR / job_uid))
    log_tail = ""
    if (job_dir / "runner.log").is_file():
        lines = (job_dir / "runner.log").read_text(encoding="utf-8", errors="replace").splitlines()
        log_tail = "\n".join(lines[-200:])
    return {
        **job,
        "artifacts": _list_artifacts(job_dir) or job.get("artifacts") or [],
        "trades_preview": _read_trades_preview(job_dir),
        "log_tail": log_tail,
    }


def artifact_path(job_uid: str, filename: str) -> Path:
    job = store.vps_job(job_uid)
    if not job:
        raise FileNotFoundError("job introuvable")
    if not filename or Path(filename).name != filename or ".." in filename or _SHELL_BAD_RE.search(filename):
        raise VpsError("nom d'artefact invalide")
    if Path(filename).suffix.lower() not in _ALLOWED_DOWNLOAD_EXT:
        raise VpsError("extension d'artefact non autorisée")
    job_dir = Path(job.get("local_dir") or (RESULTS_DIR / job_uid)).resolve()
    target = (job_dir / filename).resolve()
    if not target.is_relative_to(job_dir) or not target.is_file():
        raise FileNotFoundError("artefact introuvable")
    return target


# ── Sonde SSH & Tunnels port-forwarding ─────────────────────────────────────

def test_connection(cfg: dict | None = None) -> dict:
    c = cfg or load_config()
    _require_ready(c)
    argv = build_ssh_argv(c, "echo HORACLE_VPS_OK")
    t0 = time.monotonic()
    try:
        r = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=int(c.get("connect_timeout") or 10) + 5,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "latency_ms": None, "detail": str(exc), "checked_at": _now_iso()}
    latency = round((time.monotonic() - t0) * 1000.0, 1)
    ok = r.returncode == 0 and "HORACLE_VPS_OK" in (r.stdout or "")
    detail = (r.stdout or r.stderr or "").strip()[:400]
    return {"ok": ok, "latency_ms": latency, "detail": detail or f"exit {r.returncode}", "checked_at": _now_iso()}


def probe_health(cfg: dict | None = None) -> dict:
    c = cfg or load_config()
    _require_ready(c)
    argv = build_ssh_argv(c, _health_remote_cmd(c))
    timeout = int(c.get("connect_timeout") or 10) + 10
    try:
        r = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        if r.returncode == 0 and "MISSING_HEALTH_SCRIPT" in (r.stdout or "") and _auto_deploy_health_script(c):
            r = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc), "checked_at": _now_iso()}
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or r.stdout or f"exit {r.returncode}").strip()[:400], "checked_at": _now_iso()}
    try:
        data = json.loads((r.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": "réponse diagnostic non JSON", "raw": (r.stdout or "")[:400], "checked_at": _now_iso()}
    return {"ok": True, "metrics": data, "checked_at": _now_iso()}


def _pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def list_tunnels() -> list[dict]:
    rows = store.vps_tunnels()
    for t in rows:
        if t["status"] == "running" and not _pid_alive(t.get("pid")):
            updated = store.update_vps_tunnel(t["id"], {"status": "stopped", "pid": None})
            if updated:
                t.update(updated)
    return rows


def create_tunnel(name: str, local_port: int, remote_port: int, remote_host: str = "127.0.0.1", note: str = "") -> dict:
    clean_name = str(name or "").strip()[:80]
    if not clean_name:
        raise VpsError("nom du tunnel requis")
    lp = _int_range(local_port, "port local", 1024, 65535, 0)
    rp = _int_range(remote_port, "port distant", 1, 65535, 0)
    rh = _validate_host_token(remote_host or "127.0.0.1", "hôte distant", allow_empty=False)
    try:
        return store.add_vps_tunnel({"name": clean_name, "local_port": lp, "remote_host": rh, "remote_port": rp, "note": note})
    except Exception as exc:
        raise VpsError(f"impossible de créer le tunnel : {exc}") from exc


def start_tunnel(tid: int) -> dict:
    t = store.vps_tunnel(tid)
    if not t:
        raise VpsError(f"tunnel introuvable : {tid}")
    if t["status"] == "running" and _pid_alive(t.get("pid")):
        return t
    cfg = load_config()
    _require_ready(cfg)
    forward = f"127.0.0.1:{t['local_port']}:{t['remote_host']}:{t['remote_port']}"
    argv = build_ssh_argv(cfg, extra_opts=["-N", "-o", "ExitOnForwardFailure=yes", "-L", forward])
    proc = subprocess.Popen(
        argv,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    time.sleep(0.3)
    if proc.poll() is not None:
        err = (proc.stderr.read() if proc.stderr else "").strip()[:400] or f"exit {proc.returncode}"
        store.update_vps_tunnel(tid, {"status": "error", "pid": None, "last_error": err})
        raise VpsError(f"échec ouverture tunnel : {err}")
    with _PROC_LOCK:
        _TUNNEL_PROCS[tid] = proc
    return store.update_vps_tunnel(tid, {"status": "running", "pid": proc.pid, "started_at": time.time(), "last_error": None}) or t


def stop_tunnel(tid: int) -> dict:
    t = store.vps_tunnel(tid)
    if not t:
        raise VpsError(f"tunnel introuvable : {tid}")
    with _PROC_LOCK:
        proc = _TUNNEL_PROCS.pop(tid, None)
    pid = t.get("pid")
    if proc and proc.poll() is None:
        proc.terminate()
    elif pid and _pid_alive(pid):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    return store.update_vps_tunnel(tid, {"status": "stopped", "pid": None}) or t


def delete_tunnel(tid: int) -> bool:
    t = store.vps_tunnel(tid)
    if not t:
        raise VpsError(f"tunnel introuvable : {tid}")
    if t["status"] == "running" and _pid_alive(t.get("pid")):
        raise VpsError("arrêtez le tunnel avant de le supprimer")
    return store.delete_vps_tunnel(tid)


def stop_all_tunnels() -> None:
    with _PROC_LOCK:
        items = list(_TUNNEL_PROCS.items())
        _TUNNEL_PROCS.clear()
    for tid, proc in items:
        if proc.poll() is None:
            proc.terminate()
        store.update_vps_tunnel(tid, {"status": "stopped", "pid": None})


# ── Explorateur de fichiers VPS, transfert SSH/SCP, bootstrap & processus ────

_PROTECTED_REMOTE_PATHS = {
    "/", "/etc", "/bin", "/usr", "/var", "/home",
    "c:", "c:\\", "c:\\windows", "c:\\program files", "c:\\program files (x86)", "c:\\programdata", "c:\\users",
}


def _ps_encoded(script: str) -> str:
    wrapped = (
        "$ProgressPreference='SilentlyContinue';"
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "$OutputEncoding=[System.Text.Encoding]::UTF8;"
        + script
    )
    b64 = base64.b64encode(wrapped.encode("utf-16le")).decode("ascii")
    return f"powershell -NoProfile -EncodedCommand {b64}"


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _run_ssh_json(cfg: dict, remote_cmd: str, timeout: int | None = None) -> dict | list:
    argv = build_ssh_argv(cfg, remote_cmd)
    to = timeout or (int(cfg.get("connect_timeout") or 10) + 20)
    try:
        r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=to)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VpsError(f"appel SSH impossible : {exc}") from exc
    if r.returncode != 0:
        err = (r.stderr or r.stdout or f"exit {r.returncode}").strip()[:400]
        raise VpsError(err)
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
    for ln in reversed(lines):
        if ln.startswith(("{", "[")):
            try:
                return json.loads(ln)
            except ValueError:
                continue
    raise VpsError("réponse SSH non JSON")


def _remote_parent(path: str, is_win: bool) -> str:
    if is_win:
        p = path.rstrip("\\")
        if len(p) <= 2 and p.endswith(":"):
            return p + "\\"
        idx = p.rfind("\\")
        if idx < 0:
            return p
        head = p[:idx]
        return head + "\\" if len(head) == 2 and head.endswith(":") else head
    p = path.rstrip("/") or "/"
    if p == "/":
        return "/"
    return p.rsplit("/", 1)[0] or "/"


def _remote_join(base: str, name: str, is_win: bool) -> str:
    clean = Path(name.strip()).name
    if not clean or clean in {".", ".."} or _SHELL_BAD_RE.search(clean):
        raise VpsError("nom de fichier distant invalide")
    return _win_join(base, clean) if is_win else _posix_join(base, clean)


def browse_remote(path: str = "") -> dict:
    """Liste le contenu d'un dossier sur le VPS via SSH (Windows PowerShell ou Linux Python)."""
    cfg = load_config()
    _require_ready(cfg)
    is_win = cfg.get("os_type", "windows") == "windows"
    target_path = _clean_path_str(path, "chemin distant", allow_empty=True) or cfg["remote_work_dir"]

    if is_win:
        pq = _ps_quote(target_path)
        script = (
            f"$p={pq};"
            "if(-not (Test-Path -LiteralPath $p)){@{ok=$false;error='Dossier introuvable: '+$p}|ConvertTo-Json -Compress;exit 0};"
            "$it=Get-Item -LiteralPath $p;"
            "if(-not $it.PSIsContainer){$p=$it.DirectoryName};"
            "$entries=@(Get-ChildItem -LiteralPath $p -Force -ErrorAction SilentlyContinue | "
            "Sort-Object @{Expression={$_.PSIsContainer};Descending=$true},Name | Select-Object -First 300 | "
            "ForEach-Object{@{name=$_.Name;full_path=$_.FullName;is_dir=[bool]$_.PSIsContainer;"
            "size=if($_.PSIsContainer){$null}else{[int64]$_.Length};"
            "mtime=$_.LastWriteTimeUtc.ToString('yyyy-MM-ddTHH:mm:ssZ')}});"
            "@{ok=$true;path=(Resolve-Path -LiteralPath $p).Path;entries=$entries}|ConvertTo-Json -Compress -Depth 4"
        )
        data = _run_ssh_json(cfg, _ps_encoded(script))
    else:
        py_code = (
            "import json,os,sys;from datetime import datetime,timezone\n"
            "p=os.path.expanduser(sys.argv[1])\n"
            "if not os.path.exists(p): print(json.dumps({'ok':False,'error':'Introuvable'})); sys.exit(0)\n"
            "if not os.path.isdir(p): p=os.path.dirname(p)\n"
            "rows=[]\n"
            "for e in os.scandir(p):\n"
            "  try:\n"
            "    st=e.stat()\n"
            "    rows.append({'name':e.name,'full_path':e.path,'is_dir':e.is_dir(),"
            "'size':None if e.is_dir() else st.st_size,"
            "'mtime':datetime.fromtimestamp(st.st_mtime,tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})\n"
            "  except OSError: pass\n"
            "rows.sort(key=lambda x:(not x['is_dir'],x['name'].lower()))\n"
            "print(json.dumps({'ok':True,'path':os.path.abspath(p),'entries':rows[:300]}))\n"
        )
        cmd = f"python3 -c {shlex.quote(py_code)} {shlex.quote(target_path)}"
        data = _run_ssh_json(cfg, cmd)

    if not isinstance(data, dict) or not data.get("ok"):
        raise VpsError((data or {}).get("error") or "lecture du dossier distant échouée")

    resolved = str(data.get("path") or target_path)
    entries = data.get("entries")
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        entries = []

    shortcuts = [
        {"label": "Workspace VPS", "path": cfg["remote_work_dir"]},
        {"label": "MT5 Common\\Files", "path": cfg["mt5_data_dir"]},
        {"label": "Track Record (HoracleTR)", "path": _win_join(cfg["mt5_data_dir"], "HoracleTR") if is_win else _posix_join(cfg["mt5_data_dir"], "HoracleTR")},
        {"label": "Staging EAs", "path": _win_join(cfg["remote_work_dir"], "staging") if is_win else _posix_join(cfg["remote_work_dir"], "staging")},
        {"label": "Jobs", "path": _win_join(cfg["remote_work_dir"], "jobs") if is_win else _posix_join(cfg["remote_work_dir"], "jobs")},
    ]
    return {
        "ok": True,
        "path": resolved,
        "parent": _remote_parent(resolved, is_win),
        "os_type": cfg.get("os_type", "windows"),
        "shortcuts": shortcuts,
        "entries": entries,
    }


def read_remote_file(remote_path: str, max_bytes: int = 128000) -> dict:
    """Lit un aperçu texte d'un fichier distant (max 128 Ko)."""
    cfg = load_config()
    _require_ready(cfg)
    p = _clean_path_str(remote_path, "chemin fichier distant")
    cap = max(1024, min(int(max_bytes), 512000))
    is_win = cfg.get("os_type", "windows") == "windows"

    if is_win:
        pq = _ps_quote(p)
        script = (
            f"$p={pq};"
            "if(-not (Test-Path -LiteralPath $p -PathType Leaf)){@{ok=$false;error='Fichier introuvable'}|ConvertTo-Json -Compress;exit 0};"
            "$it=Get-Item -LiteralPath $p;"
            "$fs=[IO.File]::OpenRead($p);"
            f"$buf=New-Object byte[] ([Math]::Min($it.Length,{cap}));"
            "$n=$fs.Read($buf,0,$buf.Length);$fs.Close();"
            "$b64=[Convert]::ToBase64String($buf,0,$n);"
            "@{ok=$true;path=$it.FullName;name=$it.Name;size=[int64]$it.Length;truncated=($it.Length -gt $n);b64=$b64}|ConvertTo-Json -Compress"
        )
        data = _run_ssh_json(cfg, _ps_encoded(script))
    else:
        py_code = (
            "import base64,json,os,sys\n"
            "p=os.path.expanduser(sys.argv[1]); cap=int(sys.argv[2])\n"
            "if not os.path.isfile(p): print(json.dumps({'ok':False,'error':'Fichier introuvable'})); sys.exit(0)\n"
            "sz=os.path.getsize(p)\n"
            "with open(p,'rb') as f: raw=f.read(cap)\n"
            "print(json.dumps({'ok':True,'path':os.path.abspath(p),'name':os.path.basename(p),'size':sz,'truncated':sz>len(raw),'b64':base64.b64encode(raw).decode()}))\n"
        )
        data = _run_ssh_json(cfg, f"python3 -c {shlex.quote(py_code)} {shlex.quote(p)} {cap}")

    if not isinstance(data, dict) or not data.get("ok"):
        raise VpsError((data or {}).get("error") or "lecture fichier distant échouée")
    raw_bytes = base64.b64decode(data.get("b64") or "")
    text = raw_bytes.decode("utf-8", errors="replace")
    return {
        "ok": True,
        "path": data.get("path", p),
        "name": data.get("name", Path(p).name),
        "size": data.get("size", len(raw_bytes)),
        "truncated": bool(data.get("truncated")),
        "content": text,
    }


def mkdir_remote(remote_path: str) -> dict:
    cfg = load_config()
    _require_ready(cfg)
    p = _clean_path_str(remote_path, "chemin dossier")
    is_win = cfg.get("os_type", "windows") == "windows"
    if is_win:
        script = f"$d=New-Item -ItemType Directory -Force -Path {_ps_quote(p)};@{{ok=$true;path=$d.FullName}}|ConvertTo-Json -Compress"
        data = _run_ssh_json(cfg, _ps_encoded(script))
    else:
        py_code = "import json,os,sys; p=os.path.expanduser(sys.argv[1]); os.makedirs(p,exist_ok=True); print(json.dumps({'ok':True,'path':os.path.abspath(p)}))"
        data = _run_ssh_json(cfg, f"python3 -c {shlex.quote(py_code)} {shlex.quote(p)}")
    if not isinstance(data, dict) or not data.get("ok"):
        raise VpsError("création du dossier distant échouée")
    store.log_event("vps:fs", "mkdir", True, str(data.get("path") or p))
    return data


def upload_file_to_vps(
    remote_dir: str,
    filename: str = "",
    *,
    content_b64: str = "",
    local_path: str = "",
) -> dict:
    """Envoie un fichier du Mac (contenu navigateur base64 ou chemin local) vers un dossier du VPS via SCP/SSH."""
    cfg = load_config()
    _require_ready(cfg)
    is_win = cfg.get("os_type", "windows") == "windows"
    dst_dir = _clean_path_str(remote_dir or cfg["remote_work_dir"], "dossier cible VPS")
    target = _target_spec(cfg)

    tmp_path: Path | None = None
    try:
        if local_path.strip():
            src_clean = _clean_path_str(local_path, "chemin local Mac")
            src_file = Path(os.path.expanduser(src_clean)).resolve()
            if not src_file.is_file():
                raise VpsError(f"fichier Mac introuvable : {src_file}")
            clean_name = Path(filename.strip()).name if filename.strip() else src_file.name
            size = src_file.stat().st_size
        elif content_b64:
            clean_name = Path((filename or "upload.bin").strip()).name
            if not clean_name or clean_name in {".", ".."} or _SHELL_BAD_RE.search(clean_name):
                raise VpsError("nom de fichier invalide")
            try:
                raw = base64.b64decode(content_b64, validate=True)
            except Exception as exc:
                raise VpsError("contenu base64 invalide") from exc
            if len(raw) > 50 * 1024 * 1024:
                raise VpsError("fichier trop volumineux (max 50 Mo)")
            VPS_DIR.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix="vps_up_", dir=str(VPS_DIR))
            os.close(fd)
            tmp_path = Path(tmp_name)
            tmp_path.write_bytes(raw)
            src_file = tmp_path
            size = len(raw)
        else:
            raise VpsError("fournir un fichier (content_b64) ou un chemin local (local_path)")

        remote_dest = _remote_join(dst_dir, clean_name, is_win)
        # S'assurer que le dossier cible existe sur le VPS
        mkdir_remote(dst_dir)

        t0 = time.monotonic()
        argv = build_scp_argv(cfg, str(src_file), f"{target}:{_scp_remote_path(remote_dest, is_win)}")
        try:
            r = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=int(cfg.get("command_timeout") or 900),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise VpsError(f"échec transfert SCP : {exc}") from exc
        if r.returncode != 0:
            err = (r.stderr or r.stdout or f"exit {r.returncode}").strip()[:400]
            raise VpsError(f"échec SCP : {err}")
        elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
        store.log_event("vps:fs", "upload", True, f"{clean_name} -> {remote_dest} ({size} o)")
        return {
            "ok": True,
            "filename": clean_name,
            "remote_path": remote_dest,
            "size": size,
            "elapsed_ms": elapsed_ms,
        }
    finally:
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def upload_dir_to_vps(local_dir: str, remote_dir: str) -> dict:
    """Envoie un dossier complet du Mac (tous types de fichiers) vers le VPS via SCP récursif."""
    cfg = load_config()
    _require_ready(cfg)
    is_win = cfg.get("os_type", "windows") == "windows"
    src_clean = _clean_path_str(local_dir, "dossier local Mac")
    src_path = Path(os.path.expanduser(src_clean)).resolve()
    if not src_path.is_dir():
        raise VpsError(f"dossier Mac introuvable : {src_path}")
    dst_dir = _clean_path_str(remote_dir or cfg["remote_work_dir"], "dossier cible VPS")
    mkdir_remote(dst_dir)
    target = _target_spec(cfg)
    t0 = time.monotonic()
    argv = build_scp_argv(cfg, str(src_path), f"{target}:{_scp_remote_path(dst_dir, is_win)}", recursive=True)
    try:
        r = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=int(cfg.get("command_timeout") or 900),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VpsError(f"échec transfert dossier SCP : {exc}") from exc
    if r.returncode != 0:
        err = (r.stderr or r.stdout or f"exit {r.returncode}").strip()[:400]
        raise VpsError(f"échec SCP : {err}")
    elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
    files_n = sum(1 for p in src_path.rglob("*") if p.is_file())
    store.log_event("vps:fs", "upload_dir", True, f"{src_path.name} -> {dst_dir} ({files_n} fichiers)")
    return {"ok": True, "folder": src_path.name, "remote_dir": dst_dir, "files_count": files_n, "elapsed_ms": elapsed_ms}


def download_remote_file(remote_path: str) -> Path:
    """Télécharge un fichier du VPS vers `data/vps/downloads/` via SCP et renvoie son Path local."""
    cfg = load_config()
    _require_ready(cfg)
    is_win = cfg.get("os_type", "windows") == "windows"
    p = _clean_path_str(remote_path, "chemin fichier distant")
    name = Path(p.replace("\\", "/")).name
    if not name or name in {".", ".."} or _SHELL_BAD_RE.search(name):
        raise VpsError("nom de fichier distant invalide")
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    local_file = (DOWNLOADS_DIR / f"{uuid.uuid4().hex[:8]}_{name}").resolve()
    if not local_file.is_relative_to(DOWNLOADS_DIR.resolve()):
        raise VpsError("chemin local invalide")

    target = _target_spec(cfg)
    argv = build_scp_argv(cfg, f"{target}:{_scp_remote_path(p, is_win)}", str(local_file))
    try:
        r = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=int(cfg.get("command_timeout") or 900),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VpsError(f"échec rapatriement SCP : {exc}") from exc
    if r.returncode != 0 or not local_file.is_file():
        err = (r.stderr or r.stdout or f"exit {r.returncode}").strip()[:400]
        raise VpsError(f"échec SCP : {err}")
    store.log_event("vps:fs", "download", True, p)
    return local_file


def import_remote_file(
    remote_path: str,
    *,
    title: str = "",
    strategy_id: str = "",
    symbol: str = "",
    timeframe: str = "",
) -> dict:
    """Rapatrie un fichier JSON/CSV/XML/HTML du VPS via SCP et l'importe directement comme job analysable."""
    local_file = download_remote_file(remote_path)
    try:
        orig_name = Path(remote_path.replace("\\", "/")).name
        content = _read_text_auto(local_file)
        return import_result(
            orig_name,
            content,
            fmt="auto",
            title=title or f"VPS · {orig_name}",
            strategy_id=strategy_id,
            symbol=symbol,
            timeframe=timeframe,
        )
    finally:
        local_file.unlink(missing_ok=True)


def delete_remote_file(remote_path: str) -> dict:
    """Supprime un fichier unique sur le VPS (jamais de suppression récursive de dossier)."""
    cfg = load_config()
    _require_ready(cfg)
    p = _clean_path_str(remote_path, "chemin fichier distant")
    if p.lower().rstrip("\\/") in _PROTECTED_REMOTE_PATHS:
        raise VpsError("chemin protégé : suppression refusée")
    is_win = cfg.get("os_type", "windows") == "windows"
    if is_win:
        pq = _ps_quote(p)
        script = (
            f"$p={pq};"
            "if(-not (Test-Path -LiteralPath $p -PathType Leaf)){@{ok=$false;error='Fichier introuvable (ou dossier refusé)'}|ConvertTo-Json -Compress;exit 0};"
            "Remove-Item -LiteralPath $p -Force;"
            "@{ok=$true;deleted=$p}|ConvertTo-Json -Compress"
        )
        data = _run_ssh_json(cfg, _ps_encoded(script))
    else:
        py_code = (
            "import json,os,sys\n"
            "p=os.path.expanduser(sys.argv[1])\n"
            "if not os.path.isfile(p): print(json.dumps({'ok':False,'error':'Fichier introuvable'})); sys.exit(0)\n"
            "os.remove(p)\n"
            "print(json.dumps({'ok':True,'deleted':p}))\n"
        )
        data = _run_ssh_json(cfg, f"python3 -c {shlex.quote(py_code)} {shlex.quote(p)}")
    if not isinstance(data, dict) or not data.get("ok"):
        raise VpsError((data or {}).get("error") or "suppression impossible")
    store.log_event("vps:fs", "delete", True, p)
    return data


def bootstrap_remote() -> dict:
    """Prépare l'arborescence Horacle sur le VPS (jobs, staging, scripts) et détecte les chemins MT5."""
    cfg = load_config()
    _require_ready(cfg)
    is_win = cfg.get("os_type", "windows") == "windows"
    work = cfg["remote_work_dir"]
    if is_win:
        wq = _ps_quote(work)
        script = (
            f"$w={wq};"
            "foreach($sub in @('','jobs','staging','scripts')){New-Item -ItemType Directory -Force -Path (Join-Path $w $sub)|Out-Null};"
            "$term=(Get-Process -Name terminal64 -ErrorAction SilentlyContinue|Select-Object -First 1 -ExpandProperty Path);"
            "if(-not $term -and (Test-Path 'C:\\Program Files\\MetaTrader 5\\terminal64.exe')){$term='C:\\Program Files\\MetaTrader 5\\terminal64.exe'};"
            "$meta=if($term){Join-Path (Split-Path $term) 'metaeditor64.exe'}else{''};"
            "if($meta -and -not (Test-Path $meta)){$meta=''};"
            "$common=Join-Path $env:APPDATA 'MetaQuotes\\Terminal\\Common\\Files';"
            "$experts=@(Get-ChildItem (Join-Path $env:APPDATA 'MetaQuotes\\Terminal') -Directory -ErrorAction SilentlyContinue | "
            "ForEach-Object{Join-Path $_.FullName 'MQL5\\Experts'} | Where-Object{Test-Path $_});"
            "$py=(Get-Command python -ErrorAction SilentlyContinue|Select-Object -First 1 -ExpandProperty Source);"
            "@{ok=$true;work_dir=$w;terminal=$term;metaeditor=$meta;common_files=$common;experts_dirs=$experts;python=$py}|ConvertTo-Json -Compress -Depth 3"
        )
        data = _run_ssh_json(cfg, _ps_encoded(script))
    else:
        py_code = (
            "import json,os,shutil,sys\n"
            "w=os.path.expanduser(sys.argv[1])\n"
            "for s in ('','jobs','staging','scripts'): os.makedirs(os.path.join(w,s),exist_ok=True)\n"
            "print(json.dumps({'ok':True,'work_dir':w,'python':shutil.which('python3') or 'python3'}))\n"
        )
        data = _run_ssh_json(cfg, f"python3 -c {shlex.quote(py_code)} {shlex.quote(work)}")

    if not isinstance(data, dict) or not data.get("ok"):
        raise VpsError("initialisation VPS échouée")

    patch: dict = {}
    if data.get("terminal"):
        patch["mt5_terminal_path"] = data["terminal"]
    if data.get("metaeditor"):
        patch["mt5_metaeditor_path"] = data["metaeditor"]
    if data.get("common_files"):
        patch["mt5_data_dir"] = data["common_files"]
    if patch:
        save_config(patch)
    store.log_event("vps", "bootstrap", True, work)
    return {"ok": True, "detected": data, "updated_fields": sorted(patch.keys())}


def list_remote_processes() -> dict:
    """Liste les processus MT5, MetaEditor, Python et Syncthing en cours sur le VPS."""
    cfg = load_config()
    _require_ready(cfg)
    is_win = cfg.get("os_type", "windows") == "windows"
    if is_win:
        script = (
            "$procs=@(Get-Process -ErrorAction SilentlyContinue | "
            "Where-Object{$_.ProcessName -match 'terminal64|metaeditor64|python|syncthing'} | "
            "Select-Object -First 40 | ForEach-Object{@{pid=$_.Id;name=$_.ProcessName;"
            "mem_mb=[math]::Round($_.WorkingSet64/1MB,1);cpu_s=[math]::Round(($_.CPU -as [double]),1);"
            "title=$_.MainWindowTitle}});"
            "@{ok=$true;processes=$procs}|ConvertTo-Json -Compress -Depth 3"
        )
        data = _run_ssh_json(cfg, _ps_encoded(script))
    else:
        py_code = (
            "import json,subprocess\n"
            "out=subprocess.check_output(['ps','-eo','pid,comm,%mem,%cpu'],text=True)\n"
            "rows=[]\n"
            "for ln in out.splitlines()[1:]:\n"
            "  p=ln.split(None,3)\n"
            "  if len(p)==4 and any(k in p[1].lower() for k in ('python','mt5','terminal','syncthing','wine')):\n"
            "    rows.append({'pid':int(p[0]),'name':p[1],'mem_mb':p[2],'cpu_s':p[3],'title':''})\n"
            "print(json.dumps({'ok':True,'processes':rows[:40]}))\n"
        )
        data = _run_ssh_json(cfg, f"python3 -c {shlex.quote(py_code)}")
    if not isinstance(data, dict) or not data.get("ok"):
        raise VpsError("lecture des processus distants échouée")
    procs = data.get("processes")
    if isinstance(procs, dict):
        procs = [procs]
    return {"ok": True, "processes": procs if isinstance(procs, list) else []}
