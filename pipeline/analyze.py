"""Analyse: wertet das Sternschema per SQL aus und schreibt die Daten fürs Dashboard (docs/)."""
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "f1.duckdb"
DOCS = ROOT / "docs"
SAISON = DOCS / "saison"


def rows(con, sql):
    return [list(r) for r in con.execute(sql).fetchall()]


def main() -> None:
    con = duckdb.connect(str(DB), read_only=True)

    # Basistabelle: ein Ergebnis je Fahrer und Rennen, angereichert um Qualifying und Boxenstopps
    con.execute("""
    CREATE TEMP TABLE erg AS
    SELECT e.*, r.jahr, r.runde, r.strecke_id,
           (e.platz_text = 'DSQ') AS dsq,
           (e.platz IS NULL AND e.platz_text NOT IN ('DSQ','DNQ','DNPQ','EX','DNS','DNP')) AS ausfall,
           q.platz AS q_platz, b.pit_sum, b.pit_n
    FROM fact_ergebnis e
    JOIN dim_rennen r USING (rennen_id)
    LEFT JOIN fact_qualifying q USING (rennen_id, fahrer_id)
    LEFT JOIN (SELECT rennen_id, fahrer_id, sum(dauer_ms) pit_sum, count(*) pit_n
               FROM fact_boxenstopp WHERE dauer_ms < 60000 GROUP BY ALL) b USING (rennen_id, fahrer_id)
    """)

    stand = con.execute("""
        SELECT r.grand_prix, r.jahr, r.datum FROM dim_rennen r
        WHERE r.rennen_id IN (SELECT rennen_id FROM fact_ergebnis)
        ORDER BY r.datum DESC LIMIT 1""").fetchone()

    # Nachschlagelisten (Index-basiert, damit die JSON-Datei klein bleibt)
    fahrer = rows(con, """SELECT fahrer_id, name, nation FROM dim_fahrer
                          WHERE fahrer_id IN (SELECT fahrer_id FROM erg WHERE startplatz IS NOT NULL OR platz IS NOT NULL OR ausfall)
                          ORDER BY name""")
    teams = rows(con, "SELECT team_id, name, land FROM dim_team WHERE team_id IN (SELECT team_id FROM erg) ORDER BY name")
    strecken = rows(con, "SELECT strecke_id, name, ort, land, typ, laenge_km, kurven FROM dim_strecke ORDER BY name")
    fi = {f[0]: i for i, f in enumerate(fahrer)}
    ti = {t[0]: i for i, t in enumerate(teams)}
    si = {s[0]: i for i, s in enumerate(strecken)}

    # Fahrer-Saison-Team: Kennzahlen, aus denen das Dashboard jede Filterkombination summiert
    fs = rows(con, """
    SELECT fahrer_id, jahr, team_id,
           count(*) FILTER (WHERE startplatz IS NOT NULL OR platz IS NOT NULL OR ausfall) AS starts,
           count(*) FILTER (WHERE platz = 1), count(*) FILTER (WHERE platz <= 3),
           count(*) FILTER (WHERE pole), count(*) FILTER (WHERE schnellste_runde),
           round(sum(punkte), 1),
           coalesce(sum(startplatz), 0), count(startplatz),
           coalesce(sum(platz), 0), count(platz),
           coalesce(sum(startplatz - platz) FILTER (WHERE startplatz IS NOT NULL AND platz IS NOT NULL), 0),
           count(*) FILTER (WHERE startplatz IS NOT NULL AND platz IS NOT NULL),
           count(*) FILTER (WHERE ausfall), count(*) FILTER (WHERE dsq),
           coalesce(sum(pit_sum), 0), coalesce(sum(pit_n), 0)
    FROM erg GROUP BY ALL HAVING starts > 0 ORDER BY 2, 1""")
    for r in fs:
        r[0], r[2] = fi[r[0]], ti[r[2]]
        r[5] = float(r[5])

    wm_f = rows(con, "SELECT jahr, fahrer_id, platz, punkte FROM fact_wm_fahrer WHERE platz IS NOT NULL ORDER BY 1, 3")
    wm_t = rows(con, "SELECT jahr, team_id, platz, punkte FROM fact_wm_team WHERE platz IS NOT NULL ORDER BY 1, 3")
    wm_f = [[j, fi[f], p, float(pt)] for j, f, p, pt in wm_f if f in fi]
    wm_t = [[j, ti[t], p, float(pt)] for j, t, p, pt in wm_t if t in ti]

    # Ein Eintrag je Rennen: Sieger, Pole, schnellste Runde, Ø Boxengassenzeit
    rennen = rows(con, """
    SELECT r.strecke_id, r.jahr, r.runde, r.grand_prix, r.layout,
           s.fahrer_id, s.team_id, p.fahrer_id, coalesce(q.zeit_ms, q.beste_q_ms),
           fl.fahrer_id, fl.zeit_ms,
           round((SELECT sum(pit_sum) / nullif(sum(pit_n), 0) FROM erg WHERE erg.rennen_id = r.rennen_id))
    FROM dim_rennen r
    JOIN fact_ergebnis s ON s.rennen_id = r.rennen_id AND s.platz = 1
    LEFT JOIN fact_ergebnis p ON p.rennen_id = r.rennen_id AND p.pole
    LEFT JOIN fact_qualifying q ON q.rennen_id = r.rennen_id AND q.fahrer_id = p.fahrer_id
    LEFT JOIN (SELECT DISTINCT ON (rennen_id) * FROM fact_schnellste_runde) fl ON fl.rennen_id = r.rennen_id
    QUALIFY row_number() OVER (PARTITION BY r.rennen_id ORDER BY s.fahrer_id) = 1
    ORDER BY r.jahr, r.runde""")
    for r in rennen:
        r[0] = si[r[0]]
        r[5], r[6] = fi[r[5]], ti[r[6]]
        r[7] = fi.get(r[7])
        r[9] = fi.get(r[9])

    # Teamkollegen-Duelle: wer war im Qualifying und im Rennen vor dem Teamkollegen?
    duelle = rows(con, """
    SELECT a.jahr, a.team_id, a.fahrer_id, b.fahrer_id,
           count(*) FILTER (WHERE a.q_platz < b.q_platz), count(*) FILTER (WHERE b.q_platz < a.q_platz),
           count(*) FILTER (WHERE coalesce(a.platz, 999) < coalesce(b.platz, 999)),
           count(*) FILTER (WHERE coalesce(b.platz, 999) < coalesce(a.platz, 999))
    FROM erg a JOIN erg b ON a.rennen_id = b.rennen_id AND a.team_id = b.team_id AND a.fahrer_id < b.fahrer_id
    WHERE a.jahr >= 1980 GROUP BY ALL HAVING count(*) >= 3 ORDER BY 1""")
    duelle = [[j, ti[t], fi[a], fi[b], *rest] for j, t, a, b, *rest in duelle if a in fi and b in fi]

    # Analyse 1: Wie stark entscheidet der Startplatz das Rennen? (Spearman-Korrelation je Strecke, ab 2010)
    ueberholen = rows(con, """
    WITH k AS (
        SELECT rennen_id, strecke_id, startplatz, platz,
               rank() OVER (PARTITION BY rennen_id ORDER BY startplatz) AS rs,
               rank() OVER (PARTITION BY rennen_id ORDER BY platz) AS rp
        FROM erg WHERE jahr >= 2010 AND startplatz > 0 AND platz IS NOT NULL),
    je_rennen AS (SELECT rennen_id, strecke_id, corr(rs, rp) AS rho FROM k GROUP BY ALL),
    pole AS (SELECT strecke_id, avg(CASE WHEN platz = 1 THEN 1 ELSE 0 END) AS pole_sieg,
                    avg(abs(startplatz - platz)) AS bewegung
             FROM erg WHERE jahr >= 2010 AND startplatz = 1 GROUP BY ALL)
    SELECT j.strecke_id, count(*) AS n, round(avg(rho), 3), round(p.pole_sieg, 3)
    FROM je_rennen j JOIN pole p USING (strecke_id) GROUP BY ALL HAVING n >= 5 ORDER BY 3 DESC""")
    for r in ueberholen:
        r[0] = si[r[0]]

    # Analyse 2: Siegchance nach Startplatz, getrennt nach Regel-Epoche
    startplatz = rows(con, """
    SELECT s.aera, e.startplatz, round(avg(CASE WHEN e.platz = 1 THEN 1 ELSE 0 END), 4),
           round(avg(CASE WHEN e.platz <= 3 THEN 1 ELSE 0 END), 4)
    FROM erg e JOIN dim_saison s USING (jahr)
    WHERE e.startplatz BETWEEN 1 AND 20 GROUP BY ALL ORDER BY 1, 2""")

    aeren = rows(con, "SELECT aera, min(jahr), max(jahr) FROM dim_saison GROUP BY 1 ORDER BY 2")
    version = json.loads((ROOT / "data" / "raw" / "version.json").read_text())["f1db"]
    data = {
        "stand": {"f1db": version, "rennen": stand[0], "jahr": stand[1], "datum": str(stand[2])},
        "aeren": aeren, "fahrer": fahrer, "teams": teams, "strecken": strecken,
        "fs": fs, "wmF": wm_f, "wmT": wm_t, "rennen": rennen, "duelle": duelle,
        "ueberholen": ueberholen, "startplatz": startplatz,
    }
    (DOCS / "data.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))

    # WM-Verlauf je Saison (wird im Dashboard erst bei Bedarf geladen)
    SAISON.mkdir(exist_ok=True)
    for (jahr,) in con.execute("SELECT DISTINCT jahr FROM dim_rennen WHERE rennen_id IN (SELECT rennen_id FROM fact_wm_verlauf_fahrer) ORDER BY 1").fetchall():
        gp = [r[0] for r in con.execute(f"""SELECT grand_prix FROM dim_rennen WHERE jahr={jahr}
                 AND rennen_id IN (SELECT rennen_id FROM fact_wm_verlauf_fahrer) ORDER BY runde""").fetchall()]
        out = {"rennen": gp}
        for key, tab, col, top in [("fahrer", "fact_wm_verlauf_fahrer", "fahrer_id", "fact_wm_fahrer"),
                                   ("teams", "fact_wm_verlauf_team", "team_id", "fact_wm_team")]:
            ids = [r[0] for r in con.execute(f"SELECT {col} FROM {top} WHERE jahr={jahr} ORDER BY platz NULLS LAST LIMIT 8").fetchall()]
            serien = []
            for i in ids:
                pts = [float(r[0] or 0) for r in con.execute(f"""
                    SELECT v.punkte FROM dim_rennen r LEFT JOIN {tab} v ON v.rennen_id = r.rennen_id AND v.{col} = '{i}'
                    WHERE r.jahr = {jahr} AND r.rennen_id IN (SELECT rennen_id FROM fact_wm_verlauf_fahrer)
                    ORDER BY r.runde""").fetchall()]
                idx = fi.get(i) if key == "fahrer" else ti.get(i)
                if idx is not None:
                    serien.append([idx, pts])
            out[key] = serien
        (SAISON / f"{jahr}.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))

    kb = (DOCS / "data.json").stat().st_size // 1024
    print(f"  data.json {kb} KB, {len(fs)} Fahrer-Saisons, {len(rennen)} Rennen, {len(duelle)} Teamduelle")
    print(f"  Stand: {stand[0]} {stand[1]}")
    print("  Überholen schwer:", [strecken[r[0]][1] for r in ueberholen[:3]],
          "leicht:", [strecken[r[0]][1] for r in ueberholen[-3:]])
    con.close()


if __name__ == "__main__":
    main()
