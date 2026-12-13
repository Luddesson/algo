# Backtester (Python)

Testar strategier på 10+ år Nasdaq-data istället för TradingViews 18 månader.
Data: Dukascopy, USA 100-CFD (USATECHIDXUSD), 1-minutsstaplar, gratis.

## Kom igång

```
pip install -r backtest/requirements.txt
python -m backtest.download --fran 2013-01-01        # en gång, sparas i data/
python -m backtest.run orb --period kontroll --kostnad 3   # jämför med TradingView (fasta 3 punkter)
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

Minst 100 affärer, PF minst 1,3 och nedgång högst 15R med normal kostnad.
Dessutom PF minst 1,1 med dubbel kostnad och minst 70 % plusår. Ett kalenderår
räknas om datan täcker minst tio av dess månader, och ett sådant år utan
affärer är inte ett plusår.

Kostnaden är 0,012 % av ingångspriset per affär tur och retur, alltså 3 punkter
när index står i 25 000. Dubbel kostnad är 0,024 %. Den räknas i procent för att
index stod i ungefär en åttondel 2013, och fasta 3 punkter hade varit åtta
gånger för dyrt då. `--kostnad 3` ger fasta punkter i stället och används bara
för kontrollen mot TradingView.

## Antaganden

- New York-sessionen 09:30–16:00, 15-minutersstaplar, tider i New York-tid.
- In på signalstapelns stängning. Stopp och mål från nästa stapel.
- Träffar en stapel både stopp och mål räknas stopp. Gap förbi stoppet fylls på öppningen.
- Allt stängs 15:45, eller på sista stapeln en halvdag. Aldrig över natten.
- Kostnaden dras från varje affär, se Grind.

## Ny strategi

Lägg en fil i `backtest/strategies/` med `PARAMS` och `signals(bars, **params)`
som sätter `long_sig`, `short_sig`, `long_stop`, `short_stop`, och registrera
den i `strategies/__init__.py`. Se `orb.py`. Vill strategin ha ett fast mål
(t.ex. gårdagens stängning) sätter den också `long_target`/`short_target`, se `gap.py`.
