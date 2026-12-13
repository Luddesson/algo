"""De sju testerna som gjordes i TradingView innan Python-backtestern fanns.

De läggs i loggboken som historik, så att sidan visar alla försök och inte
bara de som körts här. Siffrorna är slutsiffrorna ur projektets resultatlogg.
Perioden (juni 2025 till juni 2026) går in i den data som nu är låst; talen
var redan kända när spärren sattes och visas därför som de är. Okända tal är None.

Kör:  python -m backtest.lab.historik
"""
from pathlib import Path

from . import LAB_DIR, ledger

PERIOD = {"from": "2025-06-02", "to": "2026-06-30"}
SETUP = "NQ-terminen i TradingView, 15-minutersstaplar, New York-sessionen, kostnad 3 punkter per affär."


def _row(n, ide, namn, test, lardom=None, trades=None, pf=None, net_r=None, max_dd=None, win_rate=None):
    row = dict(id=f"tv-{n}-{ide}", tid="2026-12-13T00:00:00Z", typ="historik", kalla="tradingview",
               ide=ide, version=0, omdome="underkänd",
               nyckeltal=dict(trades=trades, pf=pf, net_r=net_r, max_dd=max_dd, win_rate=win_rate),
               namn=namn, test=test, period=PERIOD, lardom=lardom)
    row["not"] = SETUP
    return row


ENTRIES = [
    _row(1, "orb", "ORB med EMA 200", "Grundregeln", trades=182, pf=1.11, net_r=5.5, max_dd=13.1,
         lardom="Stoppen blev 150 till 250 punkter, för stor för taket på 500 kr per affär. "
                "Målet på 2R nåddes sällan och de flesta affärer stängdes på tid."),
    _row(2, "orb", "ORB med EMA 200", "Öppningsintervall 15 minuter", pf=1.19),
    _row(3, "orb", "ORB med EMA 200", "Stopp i mitten av intervallet", pf=1.12),
    _row(4, "rekyl", "Rekyl i trend", "Grundregeln", trades=157, pf=0.94, net_r=-4.5, max_dd=14.3, win_rate=45,
         lardom="Köpen gav −8,5R och säljen +4,0R. Kurvan såg bra ut vid en första blick, "
                "men PF och nettoresultatet sa nej."),
    _row(5, "gardagsbrott", "Brott av gårdagens högsta och lägsta", "Grundregeln",
         trades=191, pf=1.05, net_r=4.0, max_dd=14.3,
         lardom="191 affärer gav bara 4R. Ingen fördel utöver kostnaden."),
    _row(6, "trenddiagnos", "Trenddiagnos", "Riktning efter EMA 200", trades=270, pf=0.97, net_r=-1.9,
         lardom="Att följa trenden inom dagen gav ingen fördel på NQ, varken efter EMA 200 eller efter "
                "dagens riktning. In 10:00, ut 15:45, stopp 1 procent."),
    _row(7, "trenddiagnos", "Trenddiagnos", "Riktning efter dagens rörelse", pf=0.92, net_r=-5.7),
]


def seed(ledger_dir) -> int:
    """Skriver de historikrader som saknas. Ger antalet som skrevs."""
    ledger_dir = Path(ledger_dir)
    written = 0
    for row in ENTRIES:
        if not (ledger_dir / f"{row['id']}.json").exists():
            ledger.write_entry(ledger_dir, row)
            written += 1
    return written


def main() -> None:
    n = seed(LAB_DIR / "loggbok")
    print(f"{n} historikrader lades till i {LAB_DIR / 'loggbok'} ({len(ENTRIES) - n} fanns redan).")


if __name__ == "__main__":
    main()
