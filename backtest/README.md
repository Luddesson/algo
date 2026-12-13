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

## Testlabbet

En privat sida där varje körning syns: en översikt över alla försök, och en
rapport per körning med grinden, nyckeltal med troligt spann, kurvan, år för år
och varje affär med dagens prisgraf. Koden ligger i `backtest/lab/`.

```
python -m backtest.lab.devdata --fran 2025-01-01   # bygg utvecklingsfilen av dagsfilerna
python -m backtest.lab.historik                    # en gång: de sju gamla TradingView-testerna
python -m backtest.lab.kor gap --ratt trend_days=0 --not "Röktest utan trendfilter"
python -m backtest.lab.site                        # bygg sidan
```

Mappen `sida/` publiceras sedan som en artefakt, och adressen antecknas med
`python -m backtest.lab.site --publicerad <adress>`. En körning som ska synas i
labbet görs med `backtest.lab.kor`, inte med `backtest.run`.

Filerna ligger i `/mnt/project-files/algo-bot/testlabbet/` (byts med `TESTLABBET_DIR`):

| Fil | Innehåll |
|---|---|
| `utvecklingsdata.csv.gz` och `utvecklingsdata.json` | 15-minutersstaplar till och med 2025-11-30, med kontrollsumma och en lista över vardagar som saknar data |
| `loggbok/<id>.json` | en fil per körning, skrivs en gång och ändras aldrig |
| `resultat/<id>/` | körningens siffror, affärer och staplarna för dagar med affär |
| `sida/` | det som publiceras: `index.html` och `data/` |
| `publicerat.json` | vilka rader loggboken hade vid senaste publiceringen, med en kontrollsumma per rad |

Det här håller koden:

- Utvecklingsfilen slutar 2025-11-30. Dagsfiler efter det öppnas inte, och en
  fil som ändå innehåller senare datum går inte att läsa in.
- Varje körning hamnar i loggboken, också de dåliga. Bygget av sidan stoppar om
  en rad som fanns vid senaste publiceringen är borta eller ändrad.
- Perioden `osedd` stoppas i `run_strategy` utan ett uttryckligt ja, inte bara i kommandot.
- Grinden bedöms på exakta tal och visas avrundad.
- Perioden `kontroll` går bara att köra med `orb`, för jämförelsen mot TradingView.

Det här får den som flyttar data hålla: rådata från 2025-12-01 och framåt
kopieras aldrig till den delade mappen `/mnt/project-files/`.

Sidan provas i telefonbredd av `tests_backtest/lab_smoke.js`, som pytest kör
(kräver node och Playwright, annars hoppas testet över). Skärmbilder att titta på:
`node tests_backtest/lab_smoke.js <mappen sida> <mapp för bilder>`.

## Ny strategi

Lägg en fil i `backtest/strategies/` med `PARAMS` och `signals(bars, **params)`
som sätter `long_sig`, `short_sig`, `long_stop`, `short_stop`, och registrera
den i `strategies/__init__.py`. Se `orb.py`. Vill strategin ha ett fast mål
(t.ex. gårdagens stängning) sätter den också `long_target`/`short_target`, se `gap.py`.
