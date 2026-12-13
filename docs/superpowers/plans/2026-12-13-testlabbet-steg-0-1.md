# Testlabbet steg 0 och 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ludde ska kunna öppna en enda privat sida i mobilen och se varje backtest affär för affär, med ett omdöme han kan lita på, utan att osedd data kan påverka något.

**Architecture:** Ett nytt paket `backtest/lab/` läser en färdig utvecklingsfil (15-minutersstaplar till och med 2025-11-30), kör en strategi med den befintliga motorn, skriver en resultatfil och en rad i en loggbok, och bygger sedan en statisk sida (en `index.html` plus JSON-filer) som publiceras som en artefakt. Inget körs i webbläsaren utom ritning.

**Tech Stack:** Python 3.13, pandas, numpy, pytest. Sidan är ren HTML, CSS och JavaScript utan ramverk, ritad med SVG. Playwright (förinstallerat) för en kontroll i telefonbredd.

**Spec:** Claude Doc "Plan: gränssnitt för backtester och optimering", https://claude.ai/artifact/N4GabG4DevnXTcqH9rxAEm (flikarna Plan och Detaljer för bygget). Godkänd av Ludde 2026-12-13 med valet "Ja, bygg steg 0 och 1". Steg 2 till 4 (karta, walk-forward, slutprov) ingår inte här.

## Global Constraints

- Osedd data: allt från 2025-12-01. Utvecklingsdatan slutar 2025-11-30. Ingen kod i labbet får läsa, räkna på eller visa senare datum.
- Rådata från 2025-12-01 kopieras aldrig till `/mnt/project-files/`. Dagsfiler väljs efter filnamn och senare filer öppnas inte.
- Kostnad: 0,012 % av ingångspriset per affär (3 punkter när index står i 25 000). Dubbel kostnad är 0,024 %. Fasta punkter finns kvar bara för kontrollen mot TradingView.
- Grind: minst 100 affärer, PF minst 1,3, nedgång högst 15R, PF minst 1,1 med dubbel kostnad, minst 70 % plusår. Ett år räknas om datan täcker minst tio av dess månader.
- Troligt spann: 2 000 omdragningar av handelsdagarna, 5:e till 95:e percentilen av PF.
- Varning för liten stopp: risken är mindre än tio gånger kostnaden.
- Exempeldagar dras slumpvis med ett fast frö.
- Loggboken är en fil per körning som aldrig ändras. Bygget stoppar om antalet filer är mindre än det som senast publicerades.
- Sidan: svenska, en mening förklaring under varje tal, allt som går att peka på ska gå att trycka på, läsbar vid 390 px bredd utan sidledsrullning, ljust och mörkt tema. En artefakt, en länk, ingen server, inget ramverk.
- JSON som skrivs får aldrig innehålla `NaN` eller `Infinity` (ogiltig JSON i webbläsaren). De skrivs som `null`.
- Befintliga tester (19 st) ska fortsätta gå igenom. Kör dem med `.venv/bin/python -m pytest -q`.

## Review Focus

1. En körning utan affärer (till exempel trendfilter på kort data): sidan ska visa "Inga affärer" och omdömet underkänd, inte gå sönder. Test i uppgift 5 och 6.
2. En körning utan förluster eller med en enda handelsdag: PF är oändlig och spannet går inte att räkna. Det ska bli `null` i filerna och "saknas" på sidan. Test i uppgift 3 och 4.
3. Hål i rådatan (en vardag utan fil): gapregeln ser då ett falskt gap. Bygget av utvecklingsfilen ska lista hålen. Test i uppgift 2.
4. Två körningar samma sekund: loggbokens filnamn krockar. Den andra ska få ett eget namn och den första ska vara orörd. Test i uppgift 3.
5. Text från loggboken som innehåller `</script>` eller `<`: sidan ska visa texten som text. Test i uppgift 6.

## File Structure

| Fil | Ansvar |
| --- | --- |
| `backtest/report.py` (ändras) | Kostnad som `Cost`, årsregeln `full_years`, grinden |
| `backtest/run.py` (ändras) | Vakt för perioden kontroll, kostnadsflaggan |
| `backtest/html_report.py` (ändras) | Bara kostnadstexterna |
| `backtest/lab/__init__.py` | Sökvägar: `LAB_DIR`, `RAW_DIR`, `DEV_FILE` |
| `backtest/lab/devdata.py` | Bygga och läsa utvecklingsfilen, spärren |
| `backtest/lab/ledger.py` | Loggboken, `clean` för giltig JSON |
| `backtest/lab/stats.py` | Spann, kurva, nedgång, uppdelningar, varningar, exempeldagar |
| `backtest/lab/kor.py` | En körning: resultatfiler och loggboksrad |
| `backtest/lab/historik.py` | De sju TradingView-testerna som loggboksrader |
| `backtest/lab/site.py` | Bygger sidan ur loggbok och resultatfiler |
| `backtest/lab/web/index.html`, `lab.css`, `lab.js` | Sidans skal, utseende och ritning |
| `tests_backtest/test_lab.py` | Alla nya tester |
| `tests_backtest/lab_smoke.js` | Kontroll i telefonbredd med Playwright |

---

### Task 1: Kostnad i procent av priset och ny årsregel

**Files:**
- Modify: `backtest/report.py`, `backtest/run.py`, `backtest/html_report.py`, `backtest/README.md`
- Test: `tests_backtest/test_lab.py`

**Interfaces:**
- Produces:
  - `report.Cost(rate: float = 0.00012, points: float | None = None)`, fryst dataklass med `per_trade(trades) -> float | pd.Series` (punkter), `doubled() -> Cost`, `label() -> str`
  - `report.COST = Cost()`
  - `report.as_cost(cost) -> Cost`: en `Cost` ger sig själv, ett tal ger `Cost(points=tal)`
  - `report.r_series(trades, cost=COST) -> pd.Series`
  - `report.full_years(dates, min_months: int = 10) -> list[int]`
  - `report.gate(trades, cost=COST, years=None) -> list[tuple[str, bool, object]]`: `years` är de kalenderår som ska bedömas. `None` betyder alla år som har affärer.
  - `report.text_report(name, period, trades, cost=COST, years=None) -> str`

- [ ] **Step 1: Skriv testerna**

```python
def test_cost_is_a_share_of_the_entry_price():
    t = pd.DataFrame({"entry": [25000.0, 2500.0], "pts": [20.0, 20.0], "risk_pts": [10.0, 10.0]})
    assert list(report.r_series(t).round(4)) == [1.7, 1.97]          # 3 p respektive 0,3 p

def test_a_plain_number_still_means_fixed_points():
    t = pd.DataFrame({"entry": [25000.0], "pts": [20.0], "risk_pts": [10.0]})
    assert list(report.r_series(t, 3.0)) == [1.7]
    assert report.as_cost(3.0) == report.Cost(points=3.0)

def test_double_cost_and_labels():
    assert report.Cost().doubled().rate == 0.00024
    assert report.Cost(points=3.0).doubled().points == 6.0
    assert report.Cost().label() == "0,012 % av priset"
    assert report.Cost().doubled().label() == "0,024 % av priset"
    assert report.Cost(points=3.0).label() == "3 punkter"

def test_full_years_needs_ten_months():
    dates = [dt.date(2024, m, 15) for m in range(1, 13)] + [dt.date(2025, m, 15) for m in range(1, 12)] \
          + [dt.date(2026, m, 15) for m in range(1, 4)]
    assert report.full_years(dates) == [2024, 2025]

def test_gate_judges_the_years_it_is_given():
    t = pd.DataFrame({"date": [dt.date(2024, 3, 1)], "entry": [20000.0], "pts": [50.0], "risk_pts": [25.0]})
    good = dict((label, (ok, val)) for label, ok, val in report.gate(t, years=[2023, 2024]))
    assert good["minst 70% av hela år plus"] == (False, "50%")        # 2023 utan affärer är inte ett plusår
    alone = dict((label, (ok, val)) for label, ok, val in report.gate(t))
    assert alone["minst 70% av hela år plus"] == (True, "100%")
```

- [ ] **Step 2: Kör dem och se dem falla** — `.venv/bin/python -m pytest tests_backtest/test_lab.py -q`, väntat: fel på `Cost`.
- [ ] **Step 3: Skriv om `report.py`** enligt gränssnitten ovan. Grindens rader behåller sina texter, utom kostnadsraden som blir `f"PF minst {g['min_pf']} ({cost.label()})"`. `text_report` skriver `cost.label()` i stället för punkter.
- [ ] **Step 4: Uppdatera anroparna.** `html_report.make_html` tar `report.as_cost(cost)`; mallens texter blir "totalt resultat efter kostnad ({{COST}} per affär)" och "Med dubbel kostnad ({{COST2}}): PF {{PF2}}." `run.py`: `--kostnad` får `default=None` och hjälptexten "fasta punkter per affär; utelämnad = 0,012 % av priset", och `years=report.full_years(...)` räknas på periodens staplar. README: stycket Grind och raden om kostnad.
- [ ] **Step 5: Kör alla tester** — `.venv/bin/python -m pytest -q`, väntat: alla gröna.
- [ ] **Step 6: Commit** — `Kostnad i procent av priset och årsregel efter täckning`

### Task 2: Utvecklingsfilen och spärren mot osedd data

**Files:**
- Create: `backtest/lab/__init__.py`, `backtest/lab/devdata.py`
- Modify: `backtest/run.py`
- Test: `tests_backtest/test_lab.py`

**Interfaces:**
- Consumes: `download.parse_day(raw, day)`, `data.rth_bars(minutes)`, `data.NY`
- Produces:
  - `lab.LAB_DIR`, `lab.RAW_DIR`, `lab.DEV_FILE` (miljövariablerna `TESTLABBET_DIR` och `TESTLABBET_RADATA` går före standardvärdena `/mnt/project-files/algo-bot/testlabbet` och `/mnt/project-files/algo-bot/dukascopy-raw`)
  - `devdata.CUTOFF = dt.date(2025, 11, 30)`, `devdata.LockedDataError`
  - `devdata.day_files(raw_dir, start=None) -> list[tuple[dt.date, Path]]`: bara filer som heter `ÅÅÅÅ-MM-DD.bi5` med datum från `start` till `CUTOFF`, sorterade
  - `devdata.save(bars, path) -> None`, `devdata.load(path) -> pd.DataFrame` (samma form som `rth_bars` ger: index i New York-tid, kolumnerna open, high, low, close, volume, date)
  - `devdata.build(raw_dir, out, start=None) -> dict` med nycklarna `first`, `last`, `days`, `bars`, `holes`, `sha256`; skriver också samma uppgifter till `out` med ändelsen `.json` i stället för `.csv.gz`
  - `devdata.checksum(path) -> str`
  - `run.check_period(strategy, period) -> None`, som stoppar `kontroll` för allt utom `orb`

- [ ] **Step 1: Skriv testerna** (hjälpare `bi5(day, price)` som gör 30 minutstaplar från 09:30 New York-tid med `encode`)

```python
def test_build_never_opens_files_after_the_cutoff(tmp_path):
    (tmp_path / "2025-11-28.bi5").write_bytes(bi5(dt.date(2025, 11, 28), 25000.0))
    (tmp_path / "2025-12-01.bi5").write_bytes(b"inte lzma")           # skulle krascha om den lästes
    meta = devdata.build(tmp_path, tmp_path / "dev.csv.gz")
    assert meta["last"] == "2025-11-28" and meta["days"] == 1

def test_build_stops_if_a_later_date_slips_through(tmp_path, monkeypatch):
    f = tmp_path / "x.bi5"; f.write_bytes(bi5(dt.date(2025, 12, 1), 25000.0))
    monkeypatch.setattr(devdata, "day_files", lambda raw_dir, start=None: [(dt.date(2025, 12, 1), f)])
    with pytest.raises(devdata.LockedDataError):
        devdata.build(tmp_path, tmp_path / "dev.csv.gz")

def test_load_refuses_a_file_with_later_dates(tmp_path):
    bars = make_bars([(100, 101, 99, 100)] * 2, day="2025-12-01", start="09:30")[["open", "high", "low", "close", "date"]]
    bars["volume"] = 1.0
    devdata.save(bars, tmp_path / "dev.csv.gz")
    with pytest.raises(devdata.LockedDataError):
        devdata.load(tmp_path / "dev.csv.gz")

def test_build_and_load_give_the_same_bars_as_rth_bars(tmp_path):
    day = dt.date(2025, 11, 26)
    (tmp_path / "2025-11-26.bi5").write_bytes(bi5(day, 25000.0))
    devdata.build(tmp_path, tmp_path / "dev.csv.gz")
    got = devdata.load(tmp_path / "dev.csv.gz")
    want = rth_bars(parse_day(bi5(day, 25000.0), day))
    assert list(got.index) == list(want.index) and str(got.index.tz) == NY
    assert got[["open", "high", "low", "close"]].values.tolist() == want[["open", "high", "low", "close"]].values.tolist()
    assert list(got["date"]) == [day] * len(got)

def test_build_lists_missing_weekdays_but_not_holidays(tmp_path):
    for d in ("2025-11-24", "2025-11-26", "2025-11-28"):              # 25:e saknas, 27:e är Thanksgiving
        (tmp_path / f"{d}.bi5").write_bytes(bi5(dt.date.fromisoformat(d), 25000.0))
    assert devdata.build(tmp_path, tmp_path / "dev.csv.gz")["holes"] == ["2025-11-25"]

def test_start_date_skips_older_files(tmp_path):
    for d in ("2024-02-05", "2025-11-26"):
        (tmp_path / f"{d}.bi5").write_bytes(bi5(dt.date.fromisoformat(d), 20000.0))
    assert devdata.build(tmp_path, tmp_path / "dev.csv.gz", start=dt.date(2025, 1, 1))["first"] == "2025-11-26"

def test_kontroll_period_is_only_for_orb():
    from backtest import run
    with pytest.raises(SystemExit) as e:
        run.check_period("gap", "kontroll")
    assert "orb" in str(e.value)
    run.check_period("orb", "kontroll")
```

- [ ] **Step 2: Kör dem och se dem falla.**
- [ ] **Step 3: Skriv `backtest/lab/__init__.py` och `devdata.py`.** `build` läser en dag i taget (`parse_day` och sedan `rth_bars`) så att minnet räcker för 13 år. En tom dagsfil på en vardag som inte är helgdag räknas som hål. Filen sparas som gzip-packad CSV med tiden i UTC. `main()` tar `--ra`, `--ut` och `--fran`.
- [ ] **Step 4: Lägg `check_period` i `run.py`** och anropa den först i både `main()` och `run_strategy()`.
- [ ] **Step 5: Kör alla tester.**
- [ ] **Step 6: Commit** — `Utvecklingsfil för labbet och spärr mot osedd data`

### Task 3: Loggboken

**Files:**
- Create: `backtest/lab/ledger.py`
- Test: `tests_backtest/test_lab.py`

**Interfaces:**
- Produces:
  - `ledger.clean(obj)`: kopia där `NaN`, `inf`, numpy-tal, datum och tidsstämplar blivit giltig JSON (`None`, tal, ISO-text)
  - `ledger.new_id(ide: str, now: dt.datetime) -> str`, till exempel `gap-20261213-201530` (bara a–z, siffror och bindestreck)
  - `ledger.write_entry(ledger_dir, entry) -> str`: skriver `<id>.json` med exklusivt skapande och ger tillbaka det id som användes; finns id redan läggs `-2`, `-3` till
  - `ledger.read_entries(ledger_dir) -> list[dict]`, sorterade på `tid` och sedan `id`; en mapp som saknas ger `[]`
  - `ledger.check_not_shrunk(ledger_dir, published: int) -> None`, `ledger.LedgerShrunkError`
  - Obligatoriska fält: `id, tid, typ, kalla, ide, version, omdome, nyckeltal`

- [ ] **Step 1: Skriv testerna**

```python
ENTRY = dict(id="gap-20261213-201530", tid="2026-12-13T20:15:30Z", typ="korning", kalla="python",
             ide="gap", version=0, omdome="underkänd", nyckeltal=dict(trades=13, pf=1.12))

def test_ledger_roundtrip_sorted_by_time(tmp_path):
    ledger.write_entry(tmp_path, dict(ENTRY, id="b", tid="2026-12-13T21:00:00Z"))
    ledger.write_entry(tmp_path, dict(ENTRY, id="a", tid="2026-12-13T20:00:00Z"))
    assert [e["id"] for e in ledger.read_entries(tmp_path)] == ["a", "b"]

def test_same_id_twice_gets_its_own_file_and_the_first_is_untouched(tmp_path):
    first = ledger.write_entry(tmp_path, dict(ENTRY))
    before = (tmp_path / f"{first}.json").read_bytes()
    second = ledger.write_entry(tmp_path, dict(ENTRY, omdome="godkänd"))
    assert second == first + "-2" and (tmp_path / f"{first}.json").read_bytes() == before
    assert len(ledger.read_entries(tmp_path)) == 2

def test_entry_without_a_required_field_is_refused(tmp_path):
    e = dict(ENTRY); del e["omdome"]
    with pytest.raises(ValueError, match="omdome"):
        ledger.write_entry(tmp_path, e)

def test_nan_and_infinity_become_null(tmp_path):
    i = ledger.write_entry(tmp_path, dict(ENTRY, nyckeltal=dict(pf=float("inf"), win=float("nan"), n=np.int64(3))))
    assert json.loads((tmp_path / f"{i}.json").read_text())["nyckeltal"] == {"pf": None, "win": None, "n": 3}

def test_a_ledger_that_shrank_stops_the_build(tmp_path):
    ledger.write_entry(tmp_path, dict(ENTRY))
    ledger.check_not_shrunk(tmp_path, 1)
    with pytest.raises(ledger.LedgerShrunkError):
        ledger.check_not_shrunk(tmp_path, 2)
```

- [ ] **Step 2: Kör dem och se dem falla.**
- [ ] **Step 3: Skriv `ledger.py`.** JSON skrivs med `allow_nan=False` efter `clean`, så att ett missat värde ger fel i stället för en trasig fil.
- [ ] **Step 4: Kör testerna.**
- [ ] **Step 5: Commit** — `Loggbok med en fil per körning`

### Task 4: Mått för rapporten

**Files:**
- Create: `backtest/lab/stats.py`
- Test: `tests_backtest/test_lab.py`

**Interfaces:**
- Consumes: `report.r_series`, `report.stats`, `report.as_cost`
- Produces:
  - `stats.pf_span(trades, cost=report.COST, n=2000, seed=0) -> tuple[float | None, float | None]`: handelsdagar dras om med återläggning; `(None, None)` om det finns färre än två handelsdagar eller om 95:e percentilen är oändlig
  - `stats.equity(trades, cost=report.COST) -> list[dict]`: en rad per affär med `date`, `r`, `sum`
  - `stats.worst_drawdown(trades, cost=report.COST) -> dict | None`: `{"from", "to", "depth"}` där `from` är datumet för affären som satte toppen (`None` om toppen är starten) och `depth` är samma tal som `report.stats(...)["max_dd"]`
  - `stats.split(trades, cost, column) -> list[dict]`: `column` är `"side"` (etiketter "Köp", "Sälj") eller `"reason"`; varje rad har `label, trades, net_r, pf, win_rate`
  - `stats.small_risk(trades, cost=report.COST, factor=10.0) -> list[int]`: radnummer där `risk_pts < factor × kostnaden i punkter`
  - `stats.example_days(trades, n=3, seed=0) -> list[int]`: sorterade radnummer, dragna med `numpy.random.default_rng(seed)`

- [ ] **Step 1: Skriv testerna**

```python
def trades_df(rs, start="2025-01-02", entry=25000.0, risk=100.0):
    """Affärer med givna R före kostnad, en per handelsdag."""
    days = pd.bdate_range(start, periods=len(rs)).date
    return pd.DataFrame({"date": days, "side": [1, -1] * (len(rs) // 2) + [1] * (len(rs) % 2),
                         "entry": entry, "risk_pts": risk, "pts": [r * risk for r in rs],
                         "reason": ["mål" if r > 0 else "stopp" for r in rs]})

FREE = report.Cost(rate=0.0)

def test_equity_and_worst_drawdown():
    t = trades_df([1.0, -1.0, -1.0, 2.0, -0.5])
    assert [p["sum"] for p in stats.equity(t, FREE)] == [1.0, 0.0, -1.0, 1.0, 0.5]
    assert stats.worst_drawdown(t, FREE) == {"from": "2025-01-02", "to": "2025-01-06", "depth": 2.0}
    assert stats.worst_drawdown(trades_df([-1.0, 1.0]), FREE) == {"from": None, "to": "2025-01-02", "depth": 1.0}
    assert stats.worst_drawdown(trades_df([1.0, 1.0]), FREE) is None

def test_pf_span_is_repeatable_and_brackets_the_measured_pf():
    rng = np.random.default_rng(1)
    t = trades_df(list(np.where(rng.random(300) < 0.56, 1.0, -1.0)))
    lo, hi = stats.pf_span(t, FREE)
    assert (lo, hi) == stats.pf_span(t, FREE)
    assert lo < report.stats(report.r_series(t, FREE))["pf"] < hi and 0.9 < lo < hi < 1.9

def test_pf_span_is_missing_when_it_cannot_be_computed():
    assert stats.pf_span(trades_df([1.0]), FREE) == (None, None)            # en handelsdag
    assert stats.pf_span(trades_df([1.0, 2.0, 1.5]), FREE) == (None, None)   # inga förluster
    assert stats.pf_span(trades_df([]), FREE) == (None, None)

def test_split_by_side_and_reason():
    t = trades_df([1.0, -1.0, 2.0, -1.0])
    side = {row["label"]: row for row in stats.split(t, FREE, "side")}
    assert side["Köp"]["net_r"] == 3.0 and side["Sälj"]["net_r"] == -2.0 and side["Köp"]["trades"] == 2
    assert [row["label"] for row in stats.split(t, FREE, "reason")] == ["mål", "stopp"]

def test_small_risk_flags_trades_with_stop_under_ten_costs():
    t = trades_df([1.0, 1.0]); t["risk_pts"] = [20.0, 40.0]                  # kostnad 3 p vid 25 000
    assert stats.small_risk(t) == [0]

def test_example_days_are_seeded_and_sorted():
    t = trades_df([1.0] * 10)
    assert stats.example_days(t) == stats.example_days(t) and len(stats.example_days(t)) == 3
    assert stats.example_days(t) == sorted(stats.example_days(t))
    assert stats.example_days(trades_df([1.0, 1.0])) == [0, 1]
```

- [ ] **Step 2: Kör dem och se dem falla.**
- [ ] **Step 3: Skriv `stats.py`.** `pf_span` summerar vinster och förluster per handelsdag och drar om dagarna i en matris, så att 2 000 omdragningar av 3 000 dagar går på under en sekund.
- [ ] **Step 4: Kör testerna.**
- [ ] **Step 5: Commit** — `Mått för rapporten: spann, kurva, nedgång, uppdelningar`

### Task 5: En körning till labbet, och de gamla testerna som historik

**Files:**
- Create: `backtest/lab/kor.py`, `backtest/lab/historik.py`
- Test: `tests_backtest/test_lab.py`

**Interfaces:**
- Consumes: `devdata.load`, `devdata.checksum`, `run.run_strategy`, `report.*`, `stats.*`, `ledger.*`
- Produces:
  - `kor.NAMES = {"gap": "Gapstängning", "orb": "ORB med EMA 200"}`
  - `kor.run(strategy, dev_file=DEV_FILE, lab_dir=LAB_DIR, params=None, note="", now=None, commit=None) -> dict` (loggboksraden). Skriver `lab_dir/resultat/<id>/run.json` och `lab_dir/resultat/<id>/dagar-<år>.json`, och raden i `lab_dir/loggbok/`.
  - `run.json` har nycklarna `id, ide, namn, tid, period {from, to}, installningar, kostnad {text, dubbel}, omdome, grind [{krav, ok, varde}], nyckeltal {trades, net_r, pf, max_dd, win_rate, pf_span}, dubbel {…}, ar [{ar, trades, net_r, pf, hel}], sida, utgang, nedgang, varningar {liten_risk}, exempel, affarer [{date, side, t_in, t_out, entry, exit, stop, target, risk, r, sum, reason}], data {first, last, sha256}, kod, not`
  - `dagar-<år>.json`: `{"2025-01-03": [["09:30", o, h, l, c], …]}` för varje dag som har en affär
  - Loggboksraden: de obligatoriska fälten plus `namn, installningar, period, kostnad, kod, data_sha, not`; `typ="korning"`, `kalla="python"`, `version=0`
  - `historik.ENTRIES` (sju rader, `typ="historik"`, `kalla="tradingview"`, `period` 2025-06-02 till 2026-06-30, `omdome="underkänd"`, fälten `namn`, `test` och `lardom`) och `historik.seed(ledger_dir) -> int` som skriver de rader som saknas
  - `python -m backtest.lab.kor gap [--not TEXT]` och `python -m backtest.lab.historik`

- [ ] **Step 1: Skriv testerna** (hjälpare `dev_file(tmp_path, bars)` som sparar staplar med `devdata.save`)

```python
def gap_lab(tmp_path, note="", **params):
    rows = [(99.5, 99.6, 99.3, 99.4)] + [(99.4, 99.6, 99.3, 99.5)] * 4 + [(99.5, 100.2, 99.5, 100.1)] * 21
    bars = two_days(rows); bars["volume"] = 1.0
    dev = tmp_path / "dev.csv.gz"; devdata.save(bars, dev)
    now = dt.datetime(2026, 12, 13, 20, 15, 30, tzinfo=dt.timezone.utc)
    return kor.run("gap", dev, tmp_path, params=params, note=note, now=now, commit="abc1234")

def test_a_run_writes_result_files_and_one_ledger_entry(tmp_path):
    entry = gap_lab(tmp_path, trend_days=0)
    assert entry["id"] == "gap-20261213-201530" and entry["omdome"] == "underkänd"
    run = json.loads((tmp_path / "resultat" / entry["id"] / "run.json").read_text())
    assert run["nyckeltal"]["trades"] == 1 and run["affarer"][0]["reason"] == "mål"
    assert run["affarer"][0]["date"] == "2024-02-06" and run["kod"] == "abc1234"
    days = json.loads((tmp_path / "resultat" / entry["id"] / "dagar-2024.json").read_text())
    assert len(days["2024-02-06"]) == 26 and days["2024-02-06"][0][0] == "09:30"
    assert [e["id"] for e in ledger.read_entries(tmp_path / "loggbok")] == [entry["id"]]

def test_a_run_without_trades_is_failed_and_still_valid_json(tmp_path):
    entry = gap_lab(tmp_path, trend_days=3)                                  # för kort historik för filtret
    text = (tmp_path / "resultat" / entry["id"] / "run.json").read_text()
    run = json.loads(text)
    assert run["affarer"] == [] and run["omdome"] == "underkänd" and "NaN" not in text
    assert run["nyckeltal"]["pf"] is None and run["nyckeltal"]["pf_span"] == [None, None]

def test_a_run_refuses_a_dev_file_with_locked_dates(tmp_path):
    bars = make_bars([(100, 101, 99, 100)] * 2, day="2025-12-01", start="09:30")[["open", "high", "low", "close", "date"]]
    bars["volume"] = 1.0
    devdata.save(bars, tmp_path / "dev.csv.gz")
    with pytest.raises(devdata.LockedDataError):
        kor.run("gap", tmp_path / "dev.csv.gz", tmp_path)
    assert not (tmp_path / "loggbok").exists()

def test_two_runs_in_the_same_second_get_their_own_id_and_folder(tmp_path):
    first, second = gap_lab(tmp_path, trend_days=0), gap_lab(tmp_path, trend_days=0)
    assert second["id"] == first["id"] + "-2"
    for e in (first, second):
        assert json.loads((tmp_path / "resultat" / e["id"] / "run.json").read_text())["id"] == e["id"]

def test_history_is_seeded_once(tmp_path):
    assert historik.seed(tmp_path) == 7 and historik.seed(tmp_path) == 0
    rows = ledger.read_entries(tmp_path)
    assert {r["kalla"] for r in rows} == {"tradingview"} and {r["omdome"] for r in rows} == {"underkänd"}
    assert sorted({r["ide"] for r in rows}) == ["gardagsbrott", "orb", "rekyl", "trenddiagnos"]
```

- [ ] **Step 2: Kör dem och se dem falla.**
- [ ] **Step 3: Skriv `kor.py`.** `commit` hämtas med `git rev-parse --short HEAD` när den inte ges. Åren i grinden är `report.full_years(bars["date"])`. Alla filer skrivs genom `ledger.clean` med `allow_nan=False`.
- [ ] **Step 4: Skriv `historik.py`** med siffrorna ur projektets resultatlogg: ORB grund 182 affärer, PF 1,11, +5,5R, nedgång 13,1R; ORB 15-minutersintervall PF 1,19; ORB mittstopp PF 1,12; Rekyl 157 affärer, PF 0,94, −4,5R, nedgång 14,3R, 45 % vinnare; Gårdagsbrott 191 affärer, PF 1,05, +4,0R, nedgång 14,3R; trenddiagnos EMA 200 270 affärer, PF 0,97, −1,9R; trenddiagnos dagens riktning PF 0,92, −5,7R. Okända tal är `None`.
- [ ] **Step 5: Kör alla tester.**
- [ ] **Step 6: Commit** — `Körningar till labbet och de fallna reglerna som historik`

### Task 6: Sidan

**Files:**
- Create: `backtest/lab/site.py`, `backtest/lab/web/index.html`, `backtest/lab/web/lab.css`, `backtest/lab/web/lab.js`, `tests_backtest/lab_smoke.js`
- Test: `tests_backtest/test_lab.py`

**Interfaces:**
- Consumes: `ledger.read_entries`, `ledger.check_not_shrunk`, `ledger.clean`, resultatfilerna från uppgift 5
- Produces:
  - `site.overview(entries, data_meta=None, now=None) -> dict` med nycklarna `byggd`, `last {fran, slutprov}`, `data`, `ideer`, `underkanda`, `antal`
    - `ideer[]`: `ide, namn, stegtext, versioner, installningar, senaste, korningar[{id, tid, period, trades, pf, net_r, omdome, not}]` (nyast först) för idéer som har körningar med `kalla="python"`
    - `underkanda[]`: `ide, namn, kalla, period, lardom, tester[{test, trades, pf, net_r, max_dd}]` för idéer som bara har historikrader
  - `site.build(lab_dir=LAB_DIR, out_dir=None) -> dict` (`out_dir` är som standard `lab_dir/"sida"`): skriver `index.html` med CSS, JavaScript och översikten inbäddade, och kopierar varje körnings filer till `data/<id>.json` och `data/<id>-dagar-<år>.json`. Stoppar med `LedgerShrunkError` om loggboken är mindre än `lab_dir/"publicerat.json"` säger. Ger `{"antal", "filer"}`.
  - `site.mark_published(lab_dir, url) -> None`: skriver `publicerat.json` med `antal`, `url` och `tid`
  - Sidans adresser: ingen hash eller `#oversikt` visar översikten, `#k-<id>` visar en körning
  - `python -m backtest.lab.site`

- [ ] **Step 1: Skriv testerna**

```python
def built(tmp_path, note=""):
    entry = gap_lab(tmp_path, note=note, trend_days=0)
    historik.seed(tmp_path / "loggbok")
    return entry, site.build(tmp_path), tmp_path / "sida"

def inline_data(html):
    return json.loads(re.search(r'<script id="lab-data" type="application/json">(.*?)</script>', html, re.S).group(1)
                      .replace("<\\/", "</"))

def test_site_has_one_page_with_the_overview_inline_and_run_files_beside_it(tmp_path):
    entry, summary, out = built(tmp_path)
    html = (out / "index.html").read_text()
    assert html.startswith("<!DOCTYPE html>") and "<title>Testlabbet</title>" in html and 'name="claude:search"' in html
    data = inline_data(html)
    assert [i["ide"] for i in data["ideer"]] == ["gap"] and data["ideer"][0]["korningar"][0]["id"] == entry["id"]
    assert sorted(u["ide"] for u in data["underkanda"]) == ["gardagsbrott", "orb", "rekyl", "trenddiagnos"]
    assert data["last"] == {"fran": "2025-12-01", "slutprov": 0} and data["antal"] == 8
    assert json.loads((out / "data" / f"{entry['id']}.json").read_text())["id"] == entry["id"]
    assert (out / "data" / f"{entry['id']}-dagar-2024.json").exists()
    assert "{{" not in html and "NaN" not in html

def test_text_from_the_ledger_cannot_break_out_of_the_page(tmp_path):
    entry, summary, out = built(tmp_path, note='</script><script>alert(1)</script>')
    html = (out / "index.html").read_text()
    assert html.count("<script>alert(1)") == 0
    assert inline_data(html)["ideer"][0]["korningar"][0]["not"] == '</script><script>alert(1)</script>'

def test_site_build_stops_when_the_ledger_shrank(tmp_path):
    built(tmp_path)
    (tmp_path / "publicerat.json").write_text(json.dumps({"antal": 9}))
    with pytest.raises(ledger.LedgerShrunkError):
        site.build(tmp_path)

def test_mark_published_records_the_count(tmp_path):
    built(tmp_path)
    site.mark_published(tmp_path, "https://example.invalid/a")
    assert json.loads((tmp_path / "publicerat.json").read_text())["antal"] == 8
```

- [ ] **Step 2: Kör dem och se dem falla.**
- [ ] **Step 3: Skriv `site.py`** och ett första skal i `web/index.html` (platshållarna `/*CSS*/`, `/*JS*/` och `{{DATA}}`). I den inbäddade JSON-texten skrivs `</` som `<\/`.
- [ ] **Step 4: Skriv `lab.css` och `lab.js`.** Sidan ritar allt med `textContent` eller en egen `esc()`. Innehåll per vy:
  - **Översikt:** rubrik, raden "Låst: allt från 2025-12-01. Slutprov gjorda på den datan: 0." och vilken data labbet räknar på. Sedan ett kort per idé med läge, senaste omdöme, antal versioner och antal provade inställningar, och under det idéns körningar (datum, period, affärer, PF, omdöme) som går att trycka på. Sist "Underkända idéer" med en rad lärdom och testernas siffror, märkta "TradingView, juni 2025 till juni 2026".
  - **Rapport:** tillbaka-länk; namn, period och omdöme; grinden som en lista med klarar eller klarar inte; nyckeltalen (resultat i R, affärer, PF med troligt spann, andel vinnare, största nedgång), vart och ett med en mening förklaring som alltid syns; kurvan över tid med den största nedgången skuggad och datum på axeln; staplar år för år; normal mot dubbel kostnad; köp och sälj var för sig och typ av utgång; varning om liten stopp när det finns sådana affärer; tre exempeldagar; alla affärer, där ett tryck på en rad öppnar dagens prisgraf med in, ut, mål och stopp under raden.
  - Inga affärer ger texten "Inga affärer i den här körningen." i stället för kurva och tabeller. Ett tal som saknas skrivs "saknas".
  - Prisgrafens data hämtas med `fetch` från `data/<id>-dagar-<år>.json` första gången ett år behövs. Går det inte står det "Dagens staplar gick inte att hämta." under raden.
- [ ] **Step 5: Kör testerna.**
- [ ] **Step 6: Skriv `tests_backtest/lab_smoke.js`** (Playwright, 390 × 844, mot `python -m http.server` i sidans mapp): öppnar översikten, trycker på första körningen, trycker på första affären, och kontrollerar att inga konsolfel kom, att `document.documentElement.scrollWidth <= innerWidth` i båda vyerna och att prisgrafen har ritats. Sparar en skärmbild per vy.
- [ ] **Step 7: Commit** — `Testlabbets sida: översikt och rapport`

### Task 7: Riktig körning, publicering och dokumentation

**Files:**
- Modify: `backtest/README.md`
- Create: inga kodfiler

- [ ] **Step 1: Bygg utvecklingsfilen** av dagsfilerna som finns: `.venv/bin/python -m backtest.lab.devdata --fran 2025-01-01`. Väntat: första dag 2025-01-02, sista dag 2025-02-14, hålen listade.
- [ ] **Step 2: Lägg in historiken och kör gapstängningen:** `python -m backtest.lab.historik` och `python -m backtest.lab.kor gap --not "Röktest utan trendfilter"` (med `trend_days=0`, eftersom 200-dagarsfiltret behöver mer historik än som finns).
- [ ] **Step 3: Bygg sidan och kör röktestet i telefonbredd.** Titta på de två skärmbilderna en gång och rätta det som syns.
- [ ] **Step 4: Publicera** mappen `sida/` som en ny privat artefakt med titeln "Testlabbet" och kör `site.mark_published`.
- [ ] **Step 5: Skriv avsnittet "Testlabbet" i `backtest/README.md`:** de fyra kommandona, var filerna ligger, och regeln att rådata från 2025-12-01 aldrig kopieras till den delade mappen.
- [ ] **Step 6: Commit, push och utkast-PR** mot `claude/project-thread-l3goua`.
