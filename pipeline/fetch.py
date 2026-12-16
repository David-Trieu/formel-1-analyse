"""Extract: lädt die aktuelle F1DB-Veröffentlichung (CSV) nach data/raw/.

F1DB (github.com/f1db/f1db) ist eine offene Formel-1-Datenbank von 1950 bis heute
und wird nach jedem Rennen neu veröffentlicht (Lizenz CC BY 4.0).
"""
import io
import json
import zipfile
from pathlib import Path

import requests

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
URL = "https://github.com/f1db/f1db/releases/latest/download/f1db-csv.zip"

TABELLEN = [
    "circuits", "constructors", "countries", "drivers", "grands-prix", "races",
    "races-race-results", "races-qualifying-results", "races-fastest-laps",
    "races-pit-stops", "races-driver-standings", "races-constructor-standings",
    "seasons-driver-standings", "seasons-constructor-standings",
]


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    print("Lade F1DB ...")
    r = requests.get(URL, timeout=120)
    r.raise_for_status()
    # erste Weiterleitung zeigt die Versionsnummer, z. B. .../download/v2026.23.0/...
    erste = r.history[0].headers.get("location", "") if r.history else ""
    version = erste.split("/download/")[1].split("/")[0] if "/download/" in erste else "latest"
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        for t in TABELLEN:
            (RAW / f"{t}.csv").write_bytes(z.read(f"f1db-{t}.csv"))
    (RAW / "version.json").write_text(json.dumps({"f1db": version}))
    print(f"  F1DB {version}, {len(TABELLEN)} Tabellen")


if __name__ == "__main__":
    main()
