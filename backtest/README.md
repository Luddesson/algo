# Backtester (Python)

Testar strategier på 10+ år Nasdaq-data istället för TradingViews 18 månader.
Data: Dukascopy, USA 100-CFD (USATECHIDXUSD), 1-minutsstaplar, gratis.

## Kom igång

```
pip install -r backtest/requirements.txt
python -m backtest.download --fran 2013-01-01        # en gång, sparas i data/
python -m backtest.run orb --period kontroll         # jämför med TradingView
python -m backtest.run orb --period utveckling
python -m backtest.run gap --period utveckling     # gapstängning
python -m pytest tests_backtest              # testerna
```

Rapporten skrivs ut och sparas i `reports/` (text + alla affärer som CSV).

## Perioder

| Period | Datum | Används till |
|---|---|---|
| utveckling | start – 2025-11-30 | leta och justera |
| kontroll | 2025-06-02 – 2026-06-30 | samma som TradingView-testerna, kollar att verktyget räknar rätt |
| osedd | 2025-12-01 – | låst, kräver `--oppna-osedd`, en gång per strategi |

## Grind

Minst 100 affärer, PF minst 1,3 och nedgång högst 15R med 3 punkters kostnad.
Dessutom PF minst 1,1 med dubbel kostnad (6 punkter) och minst 70 % av hela
kalenderår plus.

## Antaganden

- New York-sessionen 09:30–16:00, 15-minutersstaplar, tider i New York-tid.
- In på signalstapelns stängning. Stopp och mål från nästa stapel.
- Träffar en stapel både stopp och mål räknas stopp. Gap förbi stoppet fylls på öppningen.
- Allt stängs 15:45, eller på sista stapeln en halvdag. Aldrig över natten.
- Kostnad i punkter per affär tur och retur, dragen från varje affär.

## Ny strategi

Lägg en fil i `backtest/strategies/` med `PARAMS` och `signals(bars, **params)`
som sätter `long_sig`, `short_sig`, `long_stop`, `short_stop`, och registrera
den i `strategies/__init__.py`. Se `orb.py`. Vill strategin ha ett fast mål
(t.ex. gårdagens stängning) sätter den också `long_target`/`short_target`, se `gap.py`.
