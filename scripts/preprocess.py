"""Stage 4: convert Cricsheet IPL JSON files into matches.csv and deliveries.csv."""
import json
import sys
from pathlib import Path

import pandas as pd

BASE = Path.home() / "cricket_project/data"
RAW = BASE / "raw/json"
OUT = BASE / "processed"

# Renamed franchises are merged under one name. Deccan Chargers stays separate
# from Sunrisers Hyderabad because they are different franchises.
TEAM_NAMES = {
    "Delhi Daredevils": "Delhi Capitals",
    "Kings XI Punjab": "Punjab Kings",
    "Royal Challengers Bangalore": "Royal Challengers Bengaluru",
    "Rising Pune Supergiants": "Rising Pune Supergiant",
}

# The same ground can appear under several spellings or older names
VENUE_NAMES = {
    "M.Chinnaswamy Stadium": "M Chinnaswamy Stadium",
    "Feroz Shah Kotla": "Arun Jaitley Stadium",
    "Sardar Patel Stadium": "Narendra Modi Stadium",
    "Punjab Cricket Association Stadium": "Punjab Cricket Association IS Bindra Stadium",
    "Subrata Roy Sahara Stadium": "Maharashtra Cricket Association Stadium",
}

# Dismissals credited to the bowler (run outs and retirements are not)
BOWLER_KINDS = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}


def clean(value):
    """Remove characters that would break a simple comma-separated Hive table."""
    if value is None:
        return ""
    text = str(value).replace(",", " ").replace('"', "").replace("\\", "")
    return " ".join(text.split())


def team(name):
    return clean(TEAM_NAMES.get(name, name))


def venue(name):
    short = name.split(",")[0].strip()  # drop the city written after a comma
    return clean(VENUE_NAMES.get(short, short))


def match_row(match_id, info):
    outcome = info["outcome"]
    by = outcome.get("by", {})
    teams = info["teams"]

    # A tied match decided by a super over stores its winner under "eliminator"
    winner = outcome.get("winner") or outcome.get("eliminator")
    if "runs" in by:
        result = "runs"
    elif "wickets" in by:
        result = "wickets"
    else:
        result = outcome.get("result", "")  # "tie" or "no result"

    date = info["dates"][0]
    event = info.get("event", {})
    return {
        "match_id": match_id,
        "season": int(date[:4]),  # calendar year the IPL was played
        "season_label": clean(info["season"]),  # original label, e.g. 2007/08
        "match_date": date,
        "venue": venue(info["venue"]),
        "city": clean(info.get("city")),
        "team1": team(teams[0]),
        "team2": team(teams[1]),
        "toss_winner": team(info["toss"]["winner"]),
        "toss_decision": info["toss"]["decision"],
        "winner": team(winner) if winner else "",
        "result": result,
        "win_by_runs": by.get("runs", ""),
        "win_by_wickets": by.get("wickets", ""),
        "method": clean(outcome.get("method")),  # e.g. D/L
        "stage": clean(event.get("stage", "League")),
        "player_of_match": ";".join(clean(p) for p in info.get("player_of_match", [])),
    }


def delivery_rows(match_id, season, match):
    teams = [team(t) for t in match["info"]["teams"]]
    for innings_no, inning in enumerate(match.get("innings", []), start=1):
        batting = team(inning["team"])
        bowling = teams[1] if batting == teams[0] else teams[0]
        for over in inning.get("overs", []):
            over_no = over["over"] + 1  # source counts from 0
            phase = "powerplay" if over_no <= 6 else "death" if over_no >= 16 else "middle"
            for ball_no, ball in enumerate(over["deliveries"], start=1):
                runs = ball["runs"]
                extras = ball.get("extras", {})
                wickets = ball.get("wickets", [])
                if len(wickets) > 1:
                    sys.exit(f"Two wickets on one ball in match {match_id}: schema needs changing")
                kind = wickets[0]["kind"] if wickets else ""
                wides, noballs = extras.get("wides", 0), extras.get("noballs", 0)
                boundary = not runs.get("non_boundary", False)
                yield {
                    "match_id": match_id,
                    "season": season,
                    "innings": innings_no,
                    "is_super_over": int(inning.get("super_over", False)),
                    "batting_team": batting,
                    "bowling_team": bowling,
                    "over_no": over_no,
                    "ball_no": ball_no,  # position in the over, incl. wides/no-balls
                    "actual_delivery": ball["actual_delivery"],
                    "phase": phase,
                    "batter": clean(ball["batter"]),
                    "bowler": clean(ball["bowler"]),
                    "non_striker": clean(ball["non_striker"]),
                    "batter_runs": runs["batter"],
                    "extra_runs": runs["extras"],
                    "total_runs": runs["total"],
                    "wides": wides,
                    "noballs": noballs,
                    "byes": extras.get("byes", 0),
                    "legbyes": extras.get("legbyes", 0),
                    "penalty": extras.get("penalty", 0),
                    "bowler_runs": runs["batter"] + wides + noballs,
                    "is_legal": int(not wides and not noballs),
                    "ball_faced": int(not wides),
                    "is_four": int(runs["batter"] == 4 and boundary),
                    "is_six": int(runs["batter"] == 6 and boundary),
                    "player_dismissed": clean(wickets[0]["player_out"]) if wickets else "",
                    "dismissal_type": kind,
                    "team_wicket": int(bool(kind) and kind != "retired hurt"),
                    "bowler_wicket": int(kind in BOWLER_KINDS),
                }


def check(label, passed):
    print(f"[{'PASS' if passed else 'FAIL'}] {label}")
    return passed


def main():
    files = sorted(RAW.glob("*.json"))
    if not files:
        sys.exit(f"No JSON files found in {RAW}")

    matches, deliveries = [], []
    for path in files:
        match = json.loads(path.read_text(encoding="utf-8"))
        row = match_row(path.stem, match["info"])  # file name = match ID
        matches.append(row)
        deliveries.extend(delivery_rows(path.stem, row["season"], match))

    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in [("matches.csv", matches), ("deliveries.csv", deliveries)]:
        frame = pd.DataFrame(rows).astype(str)
        frame.to_csv(OUT / name, index=False, lineterminator="\n")

    # Validation: read the saved files back and test them
    m = pd.read_csv(OUT / "matches.csv", dtype={"match_id": str})
    d = pd.read_csv(OUT / "deliveries.csv", dtype={"match_id": str})
    print("\nValidation")
    results = [
        check("one row per JSON file", len(m) == len(files)),
        check("match IDs are unique", m["match_id"].is_unique),
        check("all delivery rows saved", len(d) == len(deliveries)),
        check("every delivery belongs to a match", d["match_id"].isin(m["match_id"]).all()),
        check("total = batter + extra runs",
              (d["total_runs"] == d["batter_runs"] + d["extra_runs"]).all()),
        check("extras = sum of extra types",
              (d["extra_runs"] == d[["wides", "noballs", "byes", "legbyes", "penalty"]].sum(axis=1)).all()),
    ]

    print("\nDataset statistics")
    print("Matches:", len(m))
    print("Deliveries:", len(d), "| in super overs:", d["is_super_over"].sum())
    print("Matches without ball-by-ball data:", len(set(m["match_id"]) - set(d["match_id"])))
    print("Seasons:", m["season"].nunique())
    print("Teams:", len(set(m["team1"]) | set(m["team2"])))
    print("Players who batted or bowled:",
          len(set(d["batter"]) | set(d["non_striker"]) | set(d["bowler"])))
    print("Total runs:", d["total_runs"].sum())
    print("Team wickets:", d["team_wicket"].sum(), "| bowler wickets:", d["bowler_wicket"].sum())
    print("Results:", m["result"].value_counts().to_dict())
    print("\nMatches per season:", m["season"].value_counts().sort_index().to_dict())
    print("\nTeams:", sorted(set(m["team1"]) | set(m["team2"])))
    print("\nVenues:", sorted(m["venue"].unique()))

    if not all(results):
        sys.exit("\nValidation failed. Do not upload these files.")
    print(f"\nDone. Files saved in {OUT}")


if __name__ == "__main__":
    main()
