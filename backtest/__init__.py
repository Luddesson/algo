"""Enkel backtester för Nasdaq (USA 100) på 15-minutersstaplar.

Flöde: hämta 1-minutsdata från Dukascopy (download.py), bygg 15-minutersstaplar
för New York-sessionen (data.py), kör en strategi (strategies/), räkna resultat
i R och jämför mot grinden (report.py). Allt startas via run.py.
"""
