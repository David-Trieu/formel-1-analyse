"""Transform + Load: baut aus den Rohdaten ein Sternschema in DuckDB (data/f1.duckdb)."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "f1.duckdb"

# Regel-Epochen, wie im Qlik-Original als Filter nutzbar
AERA_SQL = """CASE
    WHEN jahr < 2010 THEN 'Historisch (bis 2009)'
    WHEN jahr < 2014 THEN 'Neues Punktesystem (2010–2013)'
    WHEN jahr < 2022 THEN 'Turbo-Hybrid V6 (2014–2021)'
    WHEN jahr < 2026 THEN 'Ground Effect und Budgetgrenze (2022–2025)'
    ELSE 'Reglement 2026' END"""


def main() -> None:
    DB.unlink(missing_ok=True)
    con = duckdb.connect(str(DB))
    for f in RAW.glob("*.csv"):
        con.execute(f"CREATE TEMP VIEW raw_{f.stem.replace('-', '_')} AS "
                    f"SELECT * FROM read_csv_auto('{f.as_posix()}', header=true)")

    con.execute(f"""
    -- Dimensionen
    CREATE TABLE dim_saison AS
        SELECT DISTINCT year AS jahr, {AERA_SQL.replace('jahr', 'year')} AS aera FROM raw_races;
    CREATE TABLE dim_fahrer AS
        SELECT d.id AS fahrer_id, d.name, d.abbreviation AS kuerzel, c.name AS nation,
               d.dateOfBirth AS geburtsdatum
        FROM raw_drivers d LEFT JOIN raw_countries c ON c.id = d.nationalityCountryId;
    CREATE TABLE dim_team AS
        SELECT t.id AS team_id, t.name, c.name AS land
        FROM raw_constructors t LEFT JOIN raw_countries c ON c.id = t.countryId;
    CREATE TABLE dim_strecke AS
        SELECT s.id AS strecke_id, s.name, s.placeName AS ort, c.name AS land, s.type AS typ,
               s.length AS laenge_km, s.turns AS kurven, s.latitude AS lat, s.longitude AS lon
        FROM raw_circuits s LEFT JOIN raw_countries c ON c.id = s.countryId;
    CREATE TABLE dim_rennen AS
        SELECT r.id AS rennen_id, r.year AS jahr, r.round AS runde, r.date AS datum,
               g.name AS grand_prix, r.circuitId AS strecke_id, r.laps AS runden,
               r.distance AS distanz_km, r.circuitLayoutId AS layout
        FROM raw_races r JOIN raw_grands_prix g ON g.id = r.grandPrixId;

    -- Fakten
    CREATE TABLE fact_ergebnis AS
        SELECT raceId AS rennen_id, driverId AS fahrer_id, constructorId AS team_id,
               gridPositionNumber AS startplatz, positionNumber AS platz,
               positionText AS platz_text, coalesce(points, 0) AS punkte, laps AS runden,
               reasonRetired AS ausfallgrund, coalesce(polePosition, false) AS pole,
               coalesce(fastestLap, false) AS schnellste_runde,
               positionsGained AS plaetze_gewonnen
        FROM raw_races_race_results;
    CREATE TABLE fact_qualifying AS
        SELECT raceId AS rennen_id, driverId AS fahrer_id, constructorId AS team_id,
               positionNumber AS platz, timeMillis AS zeit_ms,
               least(q1Millis, q2Millis, q3Millis) AS beste_q_ms
        FROM raw_races_qualifying_results;
    CREATE TABLE fact_schnellste_runde AS
        SELECT raceId AS rennen_id, driverId AS fahrer_id, timeMillis AS zeit_ms
        FROM raw_races_fastest_laps WHERE positionNumber = 1;
    CREATE TABLE fact_boxenstopp AS
        SELECT raceId AS rennen_id, driverId AS fahrer_id, constructorId AS team_id,
               stop AS stopp, lap AS runde, timeMillis AS dauer_ms
        FROM raw_races_pit_stops;
    CREATE TABLE fact_wm_verlauf_fahrer AS
        SELECT raceId AS rennen_id, driverId AS fahrer_id, positionNumber AS platz, points AS punkte
        FROM raw_races_driver_standings;
    CREATE TABLE fact_wm_verlauf_team AS
        SELECT raceId AS rennen_id, constructorId AS team_id, positionNumber AS platz, points AS punkte
        FROM raw_races_constructor_standings;
    CREATE TABLE fact_wm_fahrer AS
        SELECT year AS jahr, driverId AS fahrer_id, positionNumber AS platz, points AS punkte,
               championshipWon AS weltmeister
        FROM raw_seasons_driver_standings;
    CREATE TABLE fact_wm_team AS
        SELECT year AS jahr, constructorId AS team_id, positionNumber AS platz, points AS punkte,
               championshipWon AS weltmeister
        FROM raw_seasons_constructor_standings;
    """)
    for (t,) in con.execute("SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema='main' AND table_type='BASE TABLE' ORDER BY 1").fetchall():
        print(f"  {t:24} {con.execute(f'SELECT count(*) FROM {t}').fetchone()[0]:>7} Zeilen")
    con.close()


if __name__ == "__main__":
    main()
