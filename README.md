# Formel 1 von 1950 bis heute

**Wer war der beste Fahrer, welches Team das dominanteste, und wie viel ist eine Pole-Position wirklich wert?**

Eine Python-Datenpipeline lädt die offene Formel-1-Datenbank F1DB mit allen Grands Prix seit 1950, baut daraus ein Sternschema in DuckDB und wertet es aus. Das Ergebnis ist ein interaktives Dashboard zu Fahrern, Konstrukteuren, Strecken und Weltmeisterschaften, das sich nach jedem Rennwochenende selbst aktualisiert.

**[Zum Live-Dashboard](https://david-trieu.github.io/formel-1-analyse/)**

![Dashboard](assets/dashboard.png)

## Hintergrund

Das Projekt ist im Wintersemester 2024/25 im Fach Business Intelligence an der OTH Regensburg entstanden, gemeinsam mit Fu-Khai Trieu, inklusive schriftlicher Ausarbeitung (Note 1,0). Damals mit Qlik Sense und sechs Arbeitsblättern: Fahrer, Konstrukteure, Strecken, Fahrer- und Konstrukteurs-Weltmeisterschaft sowie Fahrervergleich. Diese Version baut die Idee offen nach und geht weiter:

| | Studienprojekt | Diese Version |
|---|---|---|
| Werkzeug | Qlik Sense | Python, DuckDB, SQL, Chart.js |
| Daten | Kaggle-Datensatz (14 CSV-Dateien, bis 2024) | F1DB, automatisches Update über GitHub Actions, inkl. Saison 2026 |
| Modell | Stern-/Schneeflockenschema im Qlik-Ladeskript | Sternschema in DuckDB, Auswertung per SQL |
| Filter | Jahr und Regel-Epoche | Regel-Epoche und frei wählbarer Zeitraum für alle Ansichten |
| Fahrervergleich | Kennzahlen nebeneinander | zusätzlich Teamduelle in Qualifying und Rennen |
| Analyse | deskriptiv | zusätzlich Siegchance je Startplatz, Einfluss des Startplatzes je Strecke, Dominanz des besten Teams |
| Zugang | lokale Qlik-App | öffentliches Dashboard im Browser |

## Architektur

```mermaid
flowchart LR
    A[F1DB<br>GitHub Release, CSV] --> E[fetch.py<br>Extract]
    E --> T[build.py<br>Transform + Load]
    T --> D[(DuckDB<br>Sternschema)]
    D --> N[analyze.py<br>SQL-Auswertung]
    N --> J[data.json<br>+ WM-Verlauf je Saison]
    J --> W[Dashboard<br>GitHub Pages]
```

**Sternschema** (`data/f1.duckdb`)

- Faktentabellen: `fact_ergebnis` (ein Rennergebnis je Fahrer), `fact_qualifying`, `fact_schnellste_runde`, `fact_boxenstopp`, `fact_wm_verlauf_fahrer` und `fact_wm_verlauf_team` (Stand nach jedem Rennen), `fact_wm_fahrer` und `fact_wm_team` (Endstand)
- Dimensionen: `dim_fahrer`, `dim_team`, `dim_strecke`, `dim_rennen`, `dim_saison` (mit Regel-Epoche)

`analyze.py` verdichtet das Schema per SQL auf Fahrer-Saison-Team-Ebene. Das Dashboard summiert daraus im Browser jede Kombination aus Fahrer, Team und Zeitraum, ohne Server.

## Ergebnisse (Stand Dezember 2026)

- **Startplatz:** In der Ground-Effect-Ära 2022 bis 2025 wurden 55 % der Rennen von der Pole gewonnen, von Platz 2 nur noch 21 %. Ab Platz 5 liegt die Siegchance bei rund 1 %.
- **Strecken:** Am stärksten bestimmt die Startaufstellung das Ergebnis in Monaco, Suzuka und Jeddah. Am schwächsten ist der Zusammenhang dort, wo Safety-Cars und Wetter häufig das Feld durchmischen.
- **Dominanz:** Der Anteil der Saisonsiege des besten Teams schwankt stark. 2023 gewann Red Bull 21 von 22 Rennen (95 %), auch 1988 und 2016 lag das beste Team über 90 %. In offenen Jahren wie 1982 kam kein Team auf mehr als ein Viertel der Siege.

![Analysen](assets/analysen.png)

## Lokal ausführen

```bash
pip install -r requirements.txt
python pipeline/fetch.py     # lädt die aktuelle F1DB-Veröffentlichung
python pipeline/build.py     # baut data/f1.duckdb
python pipeline/analyze.py   # schreibt docs/data.json und docs/saison/*.json
python -m http.server -d docs
```

Danach läuft das Dashboard unter http://localhost:8000. Die GitHub Action `.github/workflows/update.yml` macht dasselbe zweimal pro Woche und committet neue Daten.

## Daten und Lizenz

Daten: [F1DB](https://github.com/f1db/f1db), lizenziert unter CC BY 4.0. Das Projekt steht in keiner Verbindung zur Formel 1 oder FIA.
