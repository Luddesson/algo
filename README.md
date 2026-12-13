# Algo-bot

Tar emot larm från TradingView och lägger order hos IG, med riskregler som inte går att kringgå från en signal. Programmet räknar aldrig ut en signal själv. All handelslogik ligger i Pine-skriptet.

```
TradingView-larm  ->  webhook (det här programmet)  ->  riskregler  ->  IG:s API
```

**Status:** riskreglerna, webhooken och IG-kopplingen är testade mot en låtsas-IG (36 tester). Inget är ännu kört mot IG:s riktiga demokonto. Det är nästa steg och kräver ett IG-konto.

## Kom igång

1. Installera Python 3.9 eller senare (finns redan på en Mac).
2. I den här mappen:
   ```
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   cp .env.example .env
   ```
3. Fyll i `.env` med API-nyckel, användarnamn och lösenord för **demokontot**, och ett långt slumpat `WEBHOOK_SECRET`. Filen `.env` ska aldrig delas eller checkas in.
4. Kontrollera kopplingen utan att lägga någon order: `.venv/bin/python -m bot.check`. Utskriften visar kontot, vilka koder marknaden har och minsta storlek. Den innehåller inga nycklar.
5. Starta: `.venv/bin/python -m bot.app`
6. Kör testerna när du vill: `.venv/bin/python -m pytest -q`

Boten lyssnar på `127.0.0.1:8787`. För att TradingView ska nå den behövs en tunnel, till exempel Cloudflare Tunnel, som pekar en publik adress mot den porten.

## Kontrollera på demokontot innan första order

Bekräftat mot IG demo 2026-12-13: `IG_EPIC=IX.D.NASDAQ.IEE.IP` (US Tech 100 Cash, 1 dollar per punkt), minsta storlek 0,2 och minsta stoppavstånd 4 punkter. Kvar att bekräfta:

- `SIZE_STEP`: satt till 0,2 (samma som minsta storlek) tills en demoorder visar vilket steg IG godtar.
- `SEK_PER_POINT`: en punkt är 1 dollar, så värdet följer dollarkursen.

Stängning av positioner skickas som `POST` med rubriken `_method: DELETE`. Det ska också bekräftas med en riktig demoorder.

## Larmets innehåll

Lägg detta i larmets meddelande i TradingView och ange botens adress med `/webhook` som webhook-URL:

```json
{"secret": "DITT_HEMLIGA_ORD", "action": "buy", "stop_points": 40, "target_points": 80}
```

`action` är `buy`, `sell` eller `close`. Stopp och mål anges som avstånd i punkter från ingången. En order utan stopp eller mål avvisas.

## Riskregler

| Regel | Förval | Vad som händer |
| --- | --- | --- |
| Risk per affär | 500 kr | Storleken räknas ut från stoppavståndet. Går det inte med minsta storlek avvisas affären. |
| Affärer per dag | 2 | Fler avvisas. |
| Botens dagsgräns | 1 500 kr | Inga nya affärer den dagen. |
| Dagstak | 3 000 kr | Allt stängs och boten låses. |
| Total nedgång, paus | 5 000 kr från toppen | Allt stängs och boten låses tills du låser upp. |
| Total nedgång, stopp | 10 000 kr från toppen | Allt stängs och boten låses. Strategin ska läggas ner. |
| Handelstid | 09:30 till 15:45 New York-tid | Inga ingångar utanför. Öppna positioner stängs 15:45 (21:45 svensk tid). |
| En position i taget | | En ny signal avvisas om en position redan är öppen. |

Stopp och mål ligger hos IG på själva ordern, så de gäller även om datorn slocknar. Dagstak, nedgångsgränser och stängningstid sköts av boten och kräver att den är igång. En vakthund kontrollerar kontot var 30:e sekund.

## Nödstopp och upplåsning

```
curl -X POST http://127.0.0.1:8787/stop   -H 'Content-Type: application/json' -d '{"secret":"DITT_HEMLIGA_ORD"}'
curl -X POST http://127.0.0.1:8787/status -H 'Content-Type: application/json' -d '{"secret":"DITT_HEMLIGA_ORD"}'
curl -X POST http://127.0.0.1:8787/unlock -H 'Content-Type: application/json' -d '{"secret":"DITT_HEMLIGA_ORD"}'
```

`/stop` stänger allt och låser boten. `/unlock` låser upp efter att du har granskat läget. Har stoppgränsen på 10 000 kr löst ut låser boten sig igen tills `state.json` tas bort, vilket är avsiktligt.

## Schema på Mac

`bash scripts/install_schedule.sh` lägger in ett schema som startar boten vardagar 14:15 och stoppar den 22:05 svensk tid. Macen hålls vaken medan boten kör, men bara om locket är öppet och du är inloggad. Sover Macen 14:15 startar boten när den vaknar. Ta bort schemat med `bash scripts/uninstall_schedule.sh`. Logg: `~/Library/Logs/algo-bot-schema.log`.

## Riktigt konto

Boten kör mot demo om inget annat sägs. `IG_ENVIRONMENT=live` kräver dessutom `ALLOW_LIVE=ja-riktiga-pengar`, annars startar den inte. Byt inte förrän fas 4 i planen är godkänd.

## Filer

- `bot/risk.py`: riskreglerna, ren logik utan nätverk.
- `bot/ig.py`: kopplingen mot IG.
- `bot/app.py`: webhook, nödstopp och vakthund.
- `bot/config.py`: läser `.env`.
- `strategies/`: Pine-skripten som har testats. Alla tre har hittills fallit i backtest.
- `bot.log`: en rad per händelse. Lösenord och hemligt ord loggas aldrig.
