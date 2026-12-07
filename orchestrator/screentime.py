"""Lecteur lecture seule de Temps d'écran macOS + iPhone/iPad (CoreDuet `knowledgeC.db`).

Règles strictes :
- Toujours ouvert en `mode=ro` (`uri=True`), jamais aucune écriture ni contournement TCC.
- Si macOS refuse la lecture (Full Disk Access manquant pour le binaire Python), renvoie
  proprement `permission_required=True` avec le chemin exact du binaire à autoriser dans
  Réglages Système → Confidentialité et sécurité → Accès complet au disque.
"""

from __future__ import annotations

import os
import sqlite3
import struct
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import store

KNOWLEDGE_DB = Path("~/Library/Application Support/Knowledge/knowledgeC.db").expanduser()
BIOME_REMOTE_DIR = Path("~/Library/Biome/streams/restricted/App.InFocus/remote").expanduser()
APPLE_EPOCH_OFFSET = 978307200  # 2001-01-01T00:00:00Z en secondes Unix

NOISE_BUNDLES = frozenset({
    "com.apple.loginwindow",
    "com.apple.ScreenSaver.Engine",
    "com.apple.SecurityAgent",
    "com.apple.SleepLockScreen",
    "com.apple.springboard",
    "com.apple.springboard.home-screen",
    "com.apple.PineBoard",
    "com.apple.Spotlight",
    "com.apple.UserNotificationCenter",
    "com.apple.carousel.clock",
    "com.apple.carousel.home-screen",
    "com.apple.carousel.notifications",
})

# Mapping iOS + macOS courant : bundle_id -> (nom affiché, projet par défaut, kind)
IOS_AND_MAC_BUNDLE_LABELS: dict[str, tuple[str, str, str]] = {
    # Waste / Social / Divertissement
    "com.burbn.instagram": ("Instagram", "waste", "WASTE"),
    "com.zhiliaoapp.musically": ("TikTok", "waste", "WASTE"),
    "com.google.ios.youtube": ("YouTube (iOS)", "waste", "WASTE"),
    "com.atebits.Tweetie2": ("X / Twitter", "waste", "WASTE"),
    "com.reddit.Reddit": ("Reddit", "waste", "WASTE"),
    "com.netflix.Netflix": ("Netflix", "waste", "WASTE"),
    "com.toyopagroup.picaboo": ("Snapchat", "waste", "WASTE"),
    "tv.twitch": ("Twitch", "waste", "WASTE"),
    "com.disney.disneyplus": ("Disney+", "waste", "WASTE"),
    # Neutre / Communication / Musique
    "net.whatsapp.WhatsApp": ("WhatsApp", "neutral", "NEUTRAL"),
    "com.apple.MobileSMS": ("Messages", "neutral", "NEUTRAL"),
    "com.apple.mobilephone": ("Téléphone", "neutral", "NEUTRAL"),
    "com.spotify.client": ("Spotify", "neutral", "NEUTRAL"),
    "com.apple.mobilemail": ("Mail (iOS)", "perso", "VALUE"),
    "com.apple.mail": ("Mail", "perso", "VALUE"),
    "com.apple.mobilecal": ("Calendrier (iOS)", "perso", "VALUE"),
    "com.apple.iCal": ("Calendrier", "perso", "VALUE"),
    "com.apple.Maps": ("Plans", "neutral", "NEUTRAL"),
    "com.apple.camera": ("Appareil photo", "neutral", "NEUTRAL"),
    "com.apple.mobileslideshow": ("Photos", "neutral", "NEUTRAL"),
    # Trading / Études / Dev / Productivité
    "com.tradingview.tradingviewapp": ("TradingView", "trading", "VALUE"),
    "net.metaquotes.MetaTrader5": ("MetaTrader 5", "trading", "VALUE"),
    "com.ankiapp.AnkiApp": ("AnkiApp", "edhec", "VALUE"),
    "net.ankiweb.dtop": ("Anki", "edhec", "VALUE"),
    "com.ichi2.anki": ("AnkiMobile", "edhec", "VALUE"),
    "com.apple.iBooks": ("Livres", "edhec", "VALUE"),
    "com.amazon.Lassen": ("Kindle", "edhec", "VALUE"),
    "com.anthropic.claude": ("Claude (iOS)", "research", "VALUE"),
    "com.anthropic.claudefordesktop": ("Claude", "unclassified", "VALUE"),
    "com.openai.chat": ("ChatGPT", "research", "VALUE"),
    "com.github.stormbreaker.prod": ("GitHub (iOS)", "orchestrator", "VALUE"),
    "com.google.antigravity": ("Antigravity", "unclassified", "VALUE"),
    "app.zen-browser.zen": ("Zen Browser", "unclassified", "VALUE"),
    "com.brave.Browser": ("Brave", "unclassified", "VALUE"),
    "com.apple.Safari": ("Safari", "unclassified", "VALUE"),
    "com.apple.mobilesafari": ("Safari (iOS)", "unclassified", "VALUE"),
    "com.google.Chrome": ("Chrome", "unclassified", "VALUE"),
    "com.microsoft.rdc.macos": ("Windows App (VPS)", "vps", "VALUE"),
    "io.horacle.ecosystem": ("Horacle OS", "os", "VALUE"),
    "com.apple.Notes": ("Notes", "edhec", "VALUE"),
    "com.apple.mobilenotes": ("Notes (iOS)", "edhec", "VALUE"),
    "com.apple.Preview": ("Aperçu", "edhec", "VALUE"),
    "com.apple.Terminal": ("Terminal", "unclassified", "VALUE"),
    "com.microsoft.Word": ("Word", "unclassified", "VALUE"),
    "com.microsoft.Excel": ("Excel", "unclassified", "VALUE"),
    "com.microsoft.Powerpoint": ("PowerPoint", "unclassified", "VALUE"),
    "com.apple.finder": ("Finder", "perso", "NEUTRAL"),
    "company.thebrowser.ArcMobile2": ("Arc Mobile", "unclassified", "VALUE"),
    "com.linkedin.LinkedIn": ("LinkedIn (iOS)", "apply", "VALUE"),
    "com.apple.InCallService": ("Appels", "neutral", "NEUTRAL"),
    "com.apple.SessionTrackerApp": ("Sport (Watch)", "perso", "VALUE"),
    "com.apple.MobileAddressBook": ("Contacts", "neutral", "NEUTRAL"),
    "com.apple.Health": ("Santé", "perso", "NEUTRAL"),
}


def _device_label(device_id: str | None, model: str | None) -> str:
    if not device_id or not str(device_id).strip():
        return "Mac"
    m = (model or "").strip()
    ml = m.lower()
    if ml.startswith("iphone"):
        return "iPhone"
    if ml.startswith("ipad"):
        return "iPad"
    if "mac" in ml:
        return "Autre Mac"
    return "iPhone / iPad"


def _readable_bundle(bundle_id: str) -> str:
    if bundle_id in IOS_AND_MAC_BUNDLE_LABELS:
        return IOS_AND_MAC_BUNDLE_LABELS[bundle_id][0]
    tail = bundle_id.rsplit(".", 1)[-1] if "." in bundle_id else bundle_id
    return tail.replace("-", " ").replace("_", " ").strip() or bundle_id


def _permission_error_payload(db_path: Path, detail: str) -> dict:
    return {
        "ok": False,
        "permission_required": True,
        "db_path": str(db_path),
        "grant_binary": os.path.realpath(sys.executable),
        "settings_url": "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles",
        "error": (
            "Accès complet au disque (Full Disk Access) requis pour lire Temps d'écran Mac + iPhone"
            + (f" ({detail})" if detail else "")
        ),
    }


def _table_cols(con: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
    except sqlite3.Error:
        return set()


def read_knowledge_db(
    db_path: Path = KNOWLEDGE_DB,
    days: int = 30,
    classify_fn: Callable[[str, str, str], tuple[str, str, int | None]] | None = None,
) -> dict:
    """Lit `ZOBJECT` (`/app/usage`) en lecture seule depuis `knowledgeC.db`."""
    if not db_path.exists():
        # Sur certains Macs, même .exists() ou l'ouverture échoue si TCC bloque ~/Library/Application Support/Knowledge
        try:
            os.listdir(db_path.parent)
        except PermissionError as e:
            return _permission_error_payload(db_path, str(e))
        except OSError:
            pass
        return {
            "ok": False,
            "permission_required": False,
            "db_path": str(db_path),
            "error": f"Base Temps d'écran absente : {db_path}",
        }

    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=3)
        con.row_factory = sqlite3.Row
    except PermissionError as e:
        return _permission_error_payload(db_path, str(e))
    except sqlite3.OperationalError as e:
        msg = str(e).lower()
        if "unable to open" in msg or "authorization" in msg or "permitted" in msg or "denied" in msg:
            return _permission_error_payload(db_path, str(e))
        return {"ok": False, "permission_required": False, "db_path": str(db_path), "error": str(e)}

    try:
        zobj_cols = _table_cols(con, "ZOBJECT")
        if not {"ZSTREAMNAME", "ZSTARTDATE", "ZENDDATE", "ZVALUESTRING"} <= zobj_cols:
            return {"ok": False, "permission_required": False, "db_path": str(db_path), "error": "Schéma ZOBJECT inattendu"}

        zsrc_cols = _table_cols(con, "ZSOURCE")
        zpeer_cols = _table_cols(con, "ZSYNCPEER")

        has_source_fk = "ZSOURCE" in zobj_cols and "Z_PK" in zsrc_cols and "ZDEVICEID" in zsrc_cols
        has_peer = has_source_fk and "ZDEVICEID" in zpeer_cols and "ZMODEL" in zpeer_cols

        select_parts = [
            "o.ZVALUESTRING AS bundle_id",
            "o.ZSTARTDATE AS zstart",
            "o.ZENDDATE AS zend",
        ]
        joins = []
        if has_source_fk:
            select_parts.append("s.ZDEVICEID AS device_id")
            joins.append("LEFT JOIN ZSOURCE s ON s.Z_PK = o.ZSOURCE")
        else:
            select_parts.append("NULL AS device_id")

        if has_peer:
            select_parts.append("p.ZMODEL AS device_model")
            joins.append("LEFT JOIN ZSYNCPEER p ON p.ZDEVICEID = s.ZDEVICEID")
        else:
            select_parts.append("NULL AS device_model")

        cutoff_unix = (datetime.now(UTC) - timedelta(days=days)).timestamp()
        cutoff_apple = cutoff_unix - APPLE_EPOCH_OFFSET

        sql = f"""
            SELECT {', '.join(select_parts)}
            FROM ZOBJECT o
            {' '.join(joins)}
            WHERE o.ZSTREAMNAME = '/app/usage'
              AND o.ZVALUESTRING IS NOT NULL
              AND o.ZENDDATE > o.ZSTARTDATE
              AND o.ZSTARTDATE >= ?
            ORDER BY o.ZSTARTDATE ASC
        """
        raw_rows = con.execute(sql, (cutoff_apple,)).fetchall()
    except PermissionError as e:
        return _permission_error_payload(db_path, str(e))
    except sqlite3.OperationalError as e:
        msg = str(e).lower()
        if "unable to open" in msg or "authorization" in msg or "permitted" in msg or "denied" in msg:
            return _permission_error_payload(db_path, str(e))
        return {"ok": False, "permission_required": False, "db_path": str(db_path), "error": str(e)}
    finally:
        con.close()

    rows: list[dict] = []
    devices: set[str] = set()
    for r in raw_rows:
        bundle_id = str(r["bundle_id"] or "").strip()
        if not bundle_id or bundle_id in NOISE_BUNDLES:
            continue
        start_ts = float(r["zstart"]) + APPLE_EPOCH_OFFSET
        end_ts = float(r["zend"]) + APPLE_EPOCH_OFFSET
        dur = round(end_ts - start_ts)
        if dur <= 0 or dur > 16 * 3600:
            continue
        device = _device_label(r["device_id"], r["device_model"])
        devices.add(device)
        app_name = _readable_bundle(bundle_id)

        project, kind = "unclassified", "VALUE"
        if classify_fn is not None:
            p, k, _ = classify_fn(bundle_id, app_name, "")
            project, kind = p, k
        elif bundle_id in IOS_AND_MAC_BUNDLE_LABELS:
            _, project, kind = IOS_AND_MAC_BUNDLE_LABELS[bundle_id]

        day = datetime.fromtimestamp(start_ts).strftime("%Y-%m-%d")
        rows.append(
            {
                "device": device,
                "bundle_id": bundle_id,
                "start_ts": round(start_ts, 3),
                "end_ts": round(end_ts, 3),
                "day": day,
                "duration_s": dur,
                "app_name": app_name,
                "project": project,
                "kind": kind,
            }
        )

    return {
        "ok": True,
        "permission_required": False,
        "db_path": str(db_path),
        "devices": sorted(devices),
        "row_count": len(rows),
        "rows": rows,
        "synced_at": store.now_utc(),
    }


def _parse_pb(buf: bytes) -> dict[int, int | float | bytes]:
    """Décodeur protobuf minimal (wire types 0, 1, 2, 5) sans dépendance externe pour Biome SEGB."""
    i, out = 0, {}
    n = len(buf)
    while i < n:
        tag, shift = 0, 0
        while i < n:
            b = buf[i]
            i += 1
            tag |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
        fnum, wtype = tag >> 3, tag & 7
        if wtype == 0:
            val, shift = 0, 0
            while i < n:
                b = buf[i]
                i += 1
                val |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
            out[fnum] = val
        elif wtype == 1:
            if i + 8 > n:
                break
            out[fnum] = struct.unpack("<d", buf[i : i + 8])[0]
            i += 8
        elif wtype == 2:
            ln, shift = 0, 0
            while i < n:
                b = buf[i]
                i += 1
                ln |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
            if i + ln > n:
                break
            out[fnum] = buf[i : i + ln]
            i += ln
        elif wtype == 5:
            if i + 4 > n:
                break
            out[fnum] = struct.unpack("<f", buf[i : i + 4])[0]
            i += 4
        else:
            break
    return out


def _biome_segment_events(data: bytes, cutoff_unix: float) -> list[tuple[float, str, int]]:
    """Extrait `(unix_ts, bundle_id, starting)` d'un fichier Biome SEGB v2."""
    if len(data) < 48 or data[:4] != b"SEGB":
        return []
    _, n_entries, _ = struct.unpack("<4sId", data[:16])
    n = len(data)
    prev_end = 0
    out: list[tuple[float, str, int]] = []
    for idx in range(n_entries):
        off = n - (idx + 1) * 16
        if off < 32:
            break
        end_off, state, ts_apple = struct.unpack("<IId", data[off : off + 16])
        start = 32 + ((prev_end + 3) & ~3) if idx > 0 else 32
        end = 32 + end_off
        prev_end = end_off
        if state != 1 or end > off or end - start <= 8:
            continue
        pb = _parse_pb(data[start + 8 : end])
        raw_bid = pb.get(6)
        if not isinstance(raw_bid, bytes):
            continue
        bid = raw_bid.decode("utf-8", "ignore").strip()
        if not bid or bid in NOISE_BUNDLES or bid.startswith("com.apple.carousel."):
            continue
        ts_val = pb.get(4)
        t_unix = (float(ts_val) if isinstance(ts_val, (int, float)) else float(ts_apple)) + APPLE_EPOCH_OFFSET
        if t_unix < cutoff_unix:
            continue
        starting = int(pb.get(3, 0)) if isinstance(pb.get(3, 0), int) else 0
        out.append((t_unix, bid, starting))
    return out


def read_biome_remote(
    biome_dir: Path = BIOME_REMOTE_DIR,
    days: int = 30,
    classify_fn: Callable[[str, str, str], tuple[str, str, int | None]] | None = None,
) -> dict:
    """Lit les flux iPhone / Apple Watch synchronisés par iCloud dans Biome (`App.InFocus/remote`)."""
    try:
        if not biome_dir.exists():
            return {"ok": False, "permission_required": False, "rows": [], "devices": [], "error": f"Biome absent : {biome_dir}"}
        peer_dirs = [d for d in sorted(biome_dir.iterdir()) if d.is_dir()]
    except PermissionError as e:
        return _permission_error_payload(biome_dir, str(e))
    except OSError as e:
        return {"ok": False, "permission_required": False, "rows": [], "devices": [], "error": str(e)}

    cutoff_unix = (datetime.now(UTC) - timedelta(days=days)).timestamp()
    mtime_cutoff = time.time() - (days + 2) * 86400
    rows: list[dict] = []
    devices: set[str] = set()

    for pdir in peer_dirs:
        evs: list[tuple[float, str, int]] = []
        try:
            files = sorted(p for p in pdir.iterdir() if p.is_file() and p.name.isdigit())
        except PermissionError as e:
            return _permission_error_payload(biome_dir, str(e))
        except OSError:
            continue

        for f in files:
            try:
                if f.stat().st_mtime < mtime_cutoff:
                    continue
                data = f.read_bytes()
            except PermissionError as e:
                return _permission_error_payload(biome_dir, str(e))
            except OSError:
                continue
            evs.extend(_biome_segment_events(data, cutoff_unix=cutoff_unix))

        if not evs:
            continue
        evs.sort(key=lambda x: x[0])
        active: dict[str, float] = {}
        for ts_ev, bid, starting in evs:
            if starting == 1:
                active[bid] = ts_ev
            elif bid in active:
                t1 = active.pop(bid)
                dur = round(ts_ev - t1)
                if dur <= 0 or dur > 4 * 3600:
                    continue
                dev = "Apple Watch" if bid == "com.apple.SessionTrackerApp" else "iPhone"
                devices.add(dev)
                app_name = _readable_bundle(bid)
                project, kind = "unclassified", "VALUE"
                if classify_fn is not None:
                    p, k, _ = classify_fn(bid, app_name, "")
                    project, kind = p, k
                elif bid in IOS_AND_MAC_BUNDLE_LABELS:
                    _, project, kind = IOS_AND_MAC_BUNDLE_LABELS[bid]
                rows.append(
                    {
                        "device": dev,
                        "bundle_id": bid,
                        "start_ts": round(t1, 3),
                        "end_ts": round(ts_ev, 3),
                        "day": datetime.fromtimestamp(t1).strftime("%Y-%m-%d"),
                        "duration_s": dur,
                        "app_name": app_name,
                        "project": project,
                        "kind": kind,
                    }
                )

    return {
        "ok": True,
        "permission_required": False,
        "biome_dir": str(biome_dir),
        "devices": sorted(devices),
        "row_count": len(rows),
        "rows": rows,
        "synced_at": store.now_utc(),
    }


def sync_to_store(
    days: int = 30,
    classify_fn: Callable[[str, str, str], tuple[str, str, int | None]] | None = None,
    db_path: Path = KNOWLEDGE_DB,
    biome_dir: Path = BIOME_REMOTE_DIR,
) -> dict:
    """Lit `knowledgeC.db` (Mac) et Biome `App.InFocus/remote` (iPhone/Watch) en mode RO."""
    mac_res = read_knowledge_db(db_path=db_path, days=days, classify_fn=classify_fn)
    ios_res = read_biome_remote(biome_dir=biome_dir, days=days, classify_fn=classify_fn)

    all_rows: list[dict] = []
    devices: set[str] = set()
    if mac_res.get("ok"):
        all_rows.extend(mac_res.pop("rows", []))
        devices.update(mac_res.get("devices") or [])
    if ios_res.get("ok"):
        all_rows.extend(ios_res.pop("rows", []))
        devices.update(ios_res.get("devices") or [])

    if not mac_res.get("ok") and not ios_res.get("ok"):
        return mac_res

    inserted = store.upsert_screentime_rows(all_rows)
    return {
        "ok": True,
        "permission_required": bool(mac_res.get("permission_required") and ios_res.get("permission_required")),
        "db_path": str(db_path),
        "biome_dir": str(biome_dir),
        "devices": sorted(devices),
        "mac_rows": mac_res.get("row_count", 0) if mac_res.get("ok") else 0,
        "ios_rows": ios_res.get("row_count", 0) if ios_res.get("ok") else 0,
        "row_count": len(all_rows),
        "upserted": inserted,
        "synced_at": store.now_utc(),
    }
