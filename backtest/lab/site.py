"""Bygger Testlabbets sida ur loggboken och resultatfilerna.

Sidan är en enda index.html (utseende, kod och översikten inbäddade) plus en
datafil per körning i data/, som sidan hämtar först när körningen öppnas.
Ingen server och inget ramverk: mappen publiceras som den är.

Kör:  python -m backtest.lab.site
      python -m backtest.lab.site --publicerad https://claude.ai/...   (efter publicering)
"""
import argparse
import datetime as dt
import json
import shutil
from pathlib import Path

from . import LAB_DIR, devdata, ledger

WEB = Path(__file__).resolve().parent / "web"
STAGE = "Utveckling"  # steg 2 till 4 (karta, walk-forward, slutprov) är inte byggda än


def _stamp(now: dt.datetime | None) -> str:
    now = now or dt.datetime.now(dt.timezone.utc)
    return now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _key(entry: dict, name: str):
    return (entry.get("nyckeltal") or {}).get(name)


def overview(entries: list, data_meta: dict | None = None, now: dt.datetime | None = None) -> dict:
    """Det översikten visar: idéerna som körs här med sina körningar (nyast
    först) och de gamla TradingView-testerna samlade per idé."""
    entries = sorted(entries, key=lambda e: (e["tid"], e["id"]))
    ideas, failed = {}, {}
    for e in entries:
        if e["kalla"] == "python" and e["typ"] == "korning":
            ideas.setdefault(e["ide"], []).append(e)
        elif e["typ"] == "historik":
            failed.setdefault(e["ide"], []).append(e)
    idea_rows = []
    for ide, runs in ideas.items():
        newest = runs[-1]
        idea_rows.append({
            "ide": ide, "namn": newest.get("namn", ide), "stegtext": STAGE,
            "versioner": len({r["version"] for r in runs}),
            "installningar": len({json.dumps(r.get("installningar"), sort_keys=True) for r in runs}),
            "senaste": newest["omdome"],
            "korningar": [{"id": r["id"], "tid": r["tid"], "period": r.get("period"), "trades": _key(r, "trades"),
                           "pf": _key(r, "pf"), "net_r": _key(r, "net_r"), "omdome": r["omdome"],
                           "not": r.get("not", "")} for r in reversed(runs)],
        })
    failed_rows = []
    for ide, tests in failed.items():
        first = tests[0]
        failed_rows.append({
            "ide": ide, "namn": first.get("namn", ide), "kalla": first["kalla"], "period": first.get("period"),
            "lardom": next((t["lardom"] for t in tests if t.get("lardom")), None), "not": first.get("not", ""),
            "tester": [{"test": t.get("test", ""), "trades": _key(t, "trades"), "pf": _key(t, "pf"),
                        "net_r": _key(t, "net_r"), "max_dd": _key(t, "max_dd"), "win_rate": _key(t, "win_rate")}
                       for t in tests],
        })
    return {
        "byggd": _stamp(now),
        "last": {"fran": (devdata.CUTOFF + dt.timedelta(days=1)).isoformat(),
                 "slutprov": sum(e["typ"] == "slutprov" for e in entries)},
        "data": data_meta, "ideer": idea_rows, "underkanda": failed_rows, "antal": len(entries),
    }


def _published(lab_dir: Path) -> dict:
    f = lab_dir / "publicerat.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"antal": 0}


def build(lab_dir=LAB_DIR, out_dir=None) -> dict:
    """Skriver sidan till out_dir (lab_dir/sida om inget anges). Stoppar om
    loggboken har färre rader än när sidan senast publicerades."""
    lab_dir = Path(lab_dir)
    out_dir = Path(out_dir) if out_dir else lab_dir / "sida"
    pub = _published(lab_dir)
    ledger.check_not_shrunk(lab_dir / "loggbok", pub["antal"], pub.get("rader"))
    entries = ledger.read_entries(lab_dir / "loggbok")
    meta_file = lab_dir / "utvecklingsdata.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else None

    copies = []  # (källa, namn i data/)
    for e in entries:
        if e["kalla"] != "python":
            continue
        src = lab_dir / "resultat" / e["id"]
        if not (src / "run.json").exists():
            raise FileNotFoundError(f"Körningen {e['id']} står i loggboken men resultatet saknas i {src}.")
        copies.append((src / "run.json", f"{e['id']}.json"))
        copies += [(f, f"{e['id']}-{f.name}") for f in sorted(src.glob("dagar-*.json"))]

    # "<" skrivs som <, så att text ur loggboken aldrig kan avsluta script-blocket.
    data = ledger.dumps(overview(entries, meta), indent=None).strip().replace("<", "\\u003c")
    page = (WEB / "index.html").read_text(encoding="utf-8")
    for mark, text in (("/*CSS*/", (WEB / "lab.css").read_text(encoding="utf-8")),
                       ("/*JS*/", (WEB / "lab.js").read_text(encoding="utf-8")), ("{{DATA}}", data)):
        if page.count(mark) != 1:
            raise ValueError(f"Mallen ska innehålla {mark} exakt en gång.")
        page = page.replace(mark, text)

    shutil.rmtree(out_dir, ignore_errors=True)  # inga filer från ett äldre bygge blir kvar
    (out_dir / "data").mkdir(parents=True)
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    for src, name in copies:
        shutil.copyfile(src, out_dir / "data" / name)
    return {"antal": len(entries), "filer": 1 + len(copies)}


def mark_published(lab_dir, url: str) -> None:
    """Antecknar vilka rader loggboken hade när sidan publicerades, med kontrollsumma per rad."""
    lab_dir = Path(lab_dir)
    rows = ledger.fingerprints(lab_dir / "loggbok")
    (lab_dir / "publicerat.json").write_text(
        ledger.dumps({"antal": len(rows), "url": url, "tid": _stamp(None), "rader": rows}), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--publicerad", metavar="URL", help="anteckna att sidan nu är publicerad på den här adressen")
    a = p.parse_args()
    if a.publicerad:
        mark_published(LAB_DIR, a.publicerad)
        print(f"Antecknat i {LAB_DIR / 'publicerat.json'}.")
        return
    done = build()
    print(f"Sidan ligger i {LAB_DIR / 'sida'}: {done['antal']} rader i loggboken, {done['filer']} filer.")


if __name__ == "__main__":
    main()
