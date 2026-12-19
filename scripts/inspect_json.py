import json
from collections import Counter
from pathlib import Path

folder = Path.home() / "cricket_project/data/raw/json"
files = sorted(folder.glob("*.json"))

# Each Counter records how often a field or value appears
info, outcome, innings_keys, ball_keys = Counter(), Counter(), Counter(), Counter()
extras, wickets, seasons = Counter(), Counter(), Counter()
deliveries = 0

for path in files:
    match = json.loads(path.read_text(encoding="utf-8"))
    info.update(match["info"].keys())                 # match details
    outcome.update(match["info"]["outcome"].keys())   # result details
    seasons[str(match["info"]["season"])] += 1

    # Structure is: match -> innings -> overs -> deliveries
    for inning in match.get("innings", []):
        innings_keys.update(inning.keys())
        for over in inning.get("overs", []):
            for ball in over["deliveries"]:
                deliveries += 1
                ball_keys.update(ball.keys())
                extras.update(ball.get("extras", {}).keys())
                for w in ball.get("wickets", []):
                    wickets[w["kind"]] += 1

print("Match files:", len(files))
print("Deliveries (including any super overs):", deliveries)
for name, data in [("Seasons", seasons), ("Info fields", info),
                   ("Outcome fields", outcome), ("Innings fields", innings_keys),
                   ("Delivery fields", ball_keys), ("Extra types", extras),
                   ("Dismissal types", wickets)]:
    print(f"\n{name}: {dict(sorted(data.items()))}")
