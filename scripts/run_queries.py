"""Stage 8: run the HiveQL queries through HiveServer2, export CSVs, cross-check with Pandas."""
import getpass
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd
from pyhive import hive

HOME = Path.home() / "cricket_project"
QUERY_FILE = HOME / "hive/05_queries.hql"
RESULTS = HOME / "results"
PROCESSED = HOME / "data/processed"

# Single-number queries for the overview page (also run in Hive)
KPI_QUERIES = {
    "matches": "SELECT COUNT(*) FROM matches",
    "deliveries": "SELECT COUNT(*) FROM deliveries",
    "seasons": "SELECT COUNT(DISTINCT season) FROM matches",
    "teams": "SELECT COUNT(*) FROM (SELECT team1 AS t FROM matches UNION SELECT team2 FROM matches) x",
    "players": ("SELECT COUNT(*) FROM (SELECT batter AS p FROM deliveries UNION "
                "SELECT non_striker FROM deliveries UNION SELECT bowler FROM deliveries) x"),
    "total_runs": "SELECT SUM(total_runs) FROM deliveries",
    "team_wickets": "SELECT SUM(team_wicket) FROM deliveries",
    "fours": "SELECT SUM(is_four) FROM deliveries",
    "sixes": "SELECT SUM(is_six) FROM deliveries",
    "super_over_deliveries": "SELECT SUM(is_super_over) FROM deliveries",
}


def connect():
    return hive.connect(host="localhost", port=10000, username=getpass.getuser(),
                        database="cricket_analysis", auth="NONE")


def parse_queries(text):
    """Split the .hql file into (name, title, sql) using the '-- @name:' markers."""
    queries = []
    for block in re.split(r"^-- @name:\s*", text, flags=re.M)[1:]:
        lines = block.splitlines()
        name = lines[0].strip()
        title = next((l.split("@title:")[1].strip() for l in lines if "@title:" in l), name)
        sql = "\n".join(l for l in lines[1:] if not l.strip().startswith("--")).strip()
        queries.append((name, title, sql.rstrip(";").strip()))
    return queries


def run(cursor, sql):
    cursor.execute(sql)
    columns = [c[0].split(".")[-1] for c in cursor.description]  # drop 'b.' style prefixes
    return pd.DataFrame(cursor.fetchall(), columns=columns)


def compare(label, hive_df, key, col, expected, tol=0.0):
    """Check every Hive row against an independently calculated Pandas value."""
    bad = []
    for _, row in hive_df.iterrows():
        want = expected.get(row[key], 0)
        if abs(float(row[col]) - float(want)) > tol:
            bad.append((row[key], row[col], want))
    ok = not bad
    print(f"[{'PASS' if ok else 'FAIL'}] {label} ({len(hive_df)} rows compared)")
    for item in bad[:3]:
        print("        mismatch (key, hive, pandas):", item)
    return ok


def cross_checks(res):
    """Recalculate key results from the CSV files with Pandas and compare."""
    d = pd.read_csv(PROCESSED / "deliveries.csv", dtype={"match_id": str})
    m = pd.read_csv(PROCESSED / "matches.csv", dtype={"match_id": str})
    ds = d[d["is_super_over"] == 0]

    innings = ds.groupby(["match_id", "season", "innings"])["total_runs"].sum().reset_index()
    innings = innings.merge(m[["match_id", "result", "method"]], on="match_id")
    complete = innings[(innings["result"] != "no result") & innings["method"].isna()]

    first = complete[complete["innings"] == 1].groupby("season")["total_runs"].mean()
    second = complete[complete["innings"] == 2]
    chases_won = second[second["result"] == "wickets"].groupby("season").size()
    decided = m[m["winner"].notna()]
    finals = m[m["stage"] == "Final"]["winner"].value_counts()

    def by_season(df):
        df = df[df["season"] != "All"].copy()
        df["season"] = df["season"].astype(int)
        return df

    q07, q08 = by_season(res["q07_first_innings_avg"]), by_season(res["q08_second_innings_avg"])
    q09 = res["q09_toss_vs_win"].set_index("toss_decision")

    checks = [
        compare("Q01 top batters' runs", res["q01_top_run_scorers"], "batter", "runs",
                ds.groupby("batter")["batter_runs"].sum()),
        compare("Q02 top bowlers' wickets", res["q02_top_wicket_takers"], "bowler", "wickets",
                ds.groupby("bowler")["bowler_wicket"].sum()),
        compare("Q04 team total runs", res["q04_team_total_runs"], "team", "total_runs",
                ds.groupby("batting_team")["total_runs"].sum()),
        compare("Q05 team wins", res["q05_team_wins"], "team", "wins",
                m["winner"].value_counts()),
        compare("Q06 season runs", res["q06_season_summary"], "season", "total_runs",
                ds.groupby("season")["total_runs"].sum()),
        compare("Q06 season sixes", res["q06_season_summary"], "season", "sixes",
                ds.groupby("season")["is_six"].sum()),
        compare("Q07 first-innings average", q07, "season", "avg_score", first, tol=0.06),
        compare("Q08 chases won", q08, "season", "chases_won", chases_won),
        compare("Q11 titles", res["q11_successful_teams"], "team", "titles", finals),
    ]
    toss_ok = (q09.loc["all", "matches"] == len(decided)
               and q09.loc["all", "toss_winner_won"] == (decided["toss_winner"] == decided["winner"]).sum())
    print(f"[{'PASS' if toss_ok else 'FAIL'}] Q09 toss winner versus match winner")
    return all(checks) and toss_ok


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    cursor = connect().cursor()
    results = {}

    for name, title, sql in parse_queries(QUERY_FILE.read_text(encoding="utf-8")):
        df = run(cursor, sql)
        if name in ("q07_first_innings_avg", "q08_second_innings_avg"):
            df["season"] = df["season"].apply(lambda v: "All" if pd.isna(v) else str(int(v)))
        df.to_csv(RESULTS / f"{name}.csv", index=False)
        results[name] = df
        print(f"{name}: {len(df)} rows - {title}")

    kpis = []
    for label, sql in KPI_QUERIES.items():
        cursor.execute(sql)
        kpis.append({"metric": label, "value": int(cursor.fetchall()[0][0])})
    kpi_df = pd.DataFrame(kpis)
    kpi_df.to_csv(RESULTS / "summary_stats.csv", index=False)
    print("\nSummary statistics (from Hive)")
    print(kpi_df.to_string(index=False))

    print("\nCross-checks against independent Pandas calculations")
    ok = cross_checks(results)

    # Copy the result files into HDFS as well
    subprocess.run(["hdfs", "dfs", "-mkdir", "-p", "/cricket/results"], capture_output=True)
    files = [str(p) for p in sorted(RESULTS.glob("*.csv"))]
    put = subprocess.run(["hdfs", "dfs", "-put", "-f", *files, "/cricket/results/"],
                         capture_output=True, text=True)
    print(f"\n[{'PASS' if put.returncode == 0 else 'FAIL'}] uploaded {len(files)} CSV files to /cricket/results")

    if not ok or put.returncode != 0:
        sys.exit("Some checks failed.")
    print(f"\nDone. CSV files are in {RESULTS}")


if __name__ == "__main__":
    main()
