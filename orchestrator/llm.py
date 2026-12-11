"""Appel d'un LLM par sa CLI locale (Claude, Gemini en relais), comme le brief du Hub (src/intel/brief_llm.py).

Aucune clé d'API ici : la CLI `claude -p` utilise le compte de Léo. Ne lève jamais : renvoie {"ok": False, "error"}.
Le texte envoyé ne contient que des données de l'écosystème (Hub, Research Platform) et le texte public d'un
communiqué ; la réponse attendue est un objet JSON, extrait du texte rendu.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

from .registry import ROOT

TIMEOUT = 420
MODEL = os.environ.get("HO_LLM_MODEL", "sonnet")
_sem = threading.Semaphore(2)  # deux rédactions à la fois au plus


def _cmd(engine: str) -> list[str] | None:
    if engine == "claude":
        exe = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
        return [exe, "-p", "--model", MODEL, "--output-format", "text"] if Path(exe).exists() else None
    if engine == "gemini":
        exe = shutil.which("gemini") or "/opt/homebrew/bin/gemini"
        return [exe, "-p", ""] if Path(exe).exists() else None
    return None


def run(prompt: str, timeout: int = TIMEOUT) -> dict:
    """Texte brut de la réponse : {ok, text, engine} ou {ok: False, error}."""
    errors = []
    with _sem:
        for eng in ("claude", "gemini"):
            cmd = _cmd(eng)
            if not cmd:
                errors.append(f"{eng} : CLI introuvable")
                continue
            try:
                r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, cwd=str(ROOT))
            except (OSError, subprocess.TimeoutExpired) as e:
                errors.append(f"{eng} : {type(e).__name__}")
                continue
            if r.returncode != 0 or not r.stdout.strip():
                errors.append(f"{eng} : {(r.stderr or r.stdout or '').strip()[:200] or r.returncode}")
                continue
            return {"ok": True, "text": r.stdout, "engine": eng, "model": MODEL if eng == "claude" else "gemini"}
    return {"ok": False, "error": " ; ".join(errors)}


def parse_json(text: str):
    """Premier objet ou tableau JSON du texte."""
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise ValueError("réponse sans JSON")
    a = min(starts)
    b = text.rfind("}" if text[a] == "{" else "]")
    if b <= a:
        raise ValueError("JSON incomplet")
    return json.loads(text[a:b + 1])


def ask_json(prompt: str, timeout: int = TIMEOUT) -> dict:
    r = run(prompt, timeout)
    if not r["ok"]:
        return r
    try:
        return {"ok": True, "data": parse_json(r["text"]), "engine": r["engine"], "model": r["model"]}
    except (ValueError, json.JSONDecodeError) as e:
        return {"ok": False, "error": f"réponse illisible : {e}", "raw": r["text"][:500]}
