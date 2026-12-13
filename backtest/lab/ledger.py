"""Loggboken: en fil per körning, som aldrig ändras.

Varje test som körs får en rad, också de som går dåligt. Det är raderna som
visar hur många försök en idé har fått, och därför får ingen rad försvinna:
en fil skapas bara om den inte redan finns, och sidan byggs inte om loggboken
har färre rader än när den senast publicerades.
"""
import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np

REQUIRED = ("id", "tid", "typ", "kalla", "ide", "version", "omdome", "nyckeltal")
SAFE_ID = re.compile(r"[a-z0-9-]+")


class LedgerShrunkError(Exception):
    """Loggboken har färre rader än den som senast publicerades."""


def clean(obj):
    """Kopia som är giltig JSON: NaN och oändligt blir None, numpy-tal blir
    vanliga tal, datum och tider blir ISO-text."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return float(obj) if math.isfinite(obj) else None
    if isinstance(obj, (dt.date, dt.datetime)):  # även pandas Timestamp
        return None if str(obj) == "NaT" else obj.isoformat()
    return obj


def dumps(obj, indent: int | None = 1) -> str:
    """JSON-text för labbets filer. Ett värde som clean missat ger fel i stället
    för en fil som webbläsaren inte kan läsa. indent=None ger en tät fil."""
    separators = (",", ":") if indent is None else None
    return json.dumps(clean(obj), ensure_ascii=False, indent=indent, separators=separators, allow_nan=False) + "\n"


def new_id(ide: str, now: dt.datetime) -> str:
    """Till exempel gap-20261213-201530 (UTC). Bara a–z, siffror och bindestreck."""
    if now.tzinfo is not None:
        now = now.astimezone(dt.timezone.utc)
    return f"{re.sub(r'[^a-z0-9]+', '-', ide.lower()).strip('-')}-{now:%Y%m%d-%H%M%S}"


def write_entry(ledger_dir, entry: dict) -> str:
    """Skriver raden som en ny fil och ger id:t som användes. Finns id:t redan
    får raden ändelsen -2, -3 och så vidare; en befintlig fil rörs aldrig."""
    missing = [k for k in REQUIRED if k not in entry]
    if missing:
        raise ValueError(f"Loggboksraden saknar fält: {', '.join(missing)}")
    if not SAFE_ID.fullmatch(str(entry["id"])):
        raise ValueError(f"Ogiltigt id för en loggboksrad: {entry['id']!r}")
    ledger_dir = Path(ledger_dir)
    ledger_dir.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        used = entry["id"] if n == 1 else f"{entry['id']}-{n}"
        text = dumps(dict(entry, id=used))
        try:
            with open(ledger_dir / f"{used}.json", "x", encoding="utf-8") as f:
                f.write(text)
            return used
        except FileExistsError:
            n += 1


def read_entries(ledger_dir) -> list:
    """Alla rader, äldst först. En mapp som saknas är en tom loggbok."""
    ledger_dir = Path(ledger_dir)
    if not ledger_dir.is_dir():
        return []
    entries = []
    for f in ledger_dir.glob("*.json"):
        try:
            entries.append(json.loads(f.read_text(encoding="utf-8")))
        except json.JSONDecodeError as err:
            raise ValueError(f"{f.name}: loggboksraden går inte att läsa ({err})") from err
    return sorted(entries, key=lambda e: (e["tid"], e["id"]))


def fingerprints(ledger_dir) -> dict:
    """{id: sha256 av filen} för varje rad i loggboken."""
    ledger_dir = Path(ledger_dir)
    files = sorted(ledger_dir.glob("*.json")) if ledger_dir.is_dir() else []
    return {f.stem: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


def check_not_shrunk(ledger_dir, published: int, rows: dict | None = None) -> None:
    """Stoppar om loggboken har färre rader än vid publiceringen, eller om en rad
    som då fanns (rows: {id: sha256}) är borta eller ändrad."""
    now = fingerprints(ledger_dir)
    gone = sorted(i for i in (rows or {}) if i not in now)
    changed = sorted(i for i, sha in (rows or {}).items() if i in now and now[i] != sha)
    if gone or changed:
        what = "; ".join(filter(None, [gone and "borta: " + ", ".join(gone), changed and "ändrade: " + ", ".join(changed)]))
        raise LedgerShrunkError(f"Rader som var publicerade senast stämmer inte längre ({what}). "
                                "Loggboken ska bara växa; sidan byggs inte förrän det är utrett.")
    n = len(now)
    if n < published:
        raise LedgerShrunkError(f"Loggboken har {n} rader men {published} var publicerade senast. "
                                "En rad har försvunnit; sidan byggs inte förrän det är utrett.")
