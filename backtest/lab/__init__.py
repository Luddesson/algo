"""Testlabbet: sidan där varje backtest går att se, affär för affär.

Flöde:
  devdata.py   bygger utvecklingsfilen (15-minutersstaplar till och med 2025-11-30)
  kor.py       kör en strategi på den och skriver resultatfiler och en rad i loggboken
  site.py      bygger sidan ur loggboken och resultatfilerna

Allt labbet räknar på och sparar ligger i LAB_DIR. Osedd data (från 2025-12-01)
finns aldrig där: dagsfiler efter spärren öppnas inte ens.
"""
import os
from pathlib import Path

LAB_DIR = Path(os.environ.get("TESTLABBET_DIR", "/mnt/project-files/algo-bot/testlabbet"))
RAW_DIR = Path(os.environ.get("TESTLABBET_RADATA", "/mnt/project-files/algo-bot/dukascopy-raw"))
DEV_FILE = LAB_DIR / "utvecklingsdata.csv.gz"
