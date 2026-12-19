"""Stage 9: IPL cricket analytics dashboard.
Every number and chart comes from a HiveQL query sent to HiveServer2 (Hadoop)."""
import getpass
import threading

import pandas as pd
import plotly.express as px
import streamlit as st
from pyhive import hive

st.set_page_config(page_title="IPL Cricket Analytics", page_icon="🏏", layout="wide")

ALL = "All"
PAGES = ["Overview", "Batting", "Bowling", "Teams", "Matches"]
QUERY_LOG = []  # the HiveQL behind each page, shown in an expander


# ---------- Hive connection ----------
@st.cache_resource
def get_lock():
    return threading.Lock()


@st.cache_resource
def get_connection():
    return hive.connect(host="localhost", port=10000, username=getpass.getuser(),
                        database="cricket_analysis", auth="NONE")


@st.cache_data(ttl=3600, show_spinner="Running HiveQL query on Hadoop ...")
def hive_query(sql):
    for attempt in (1, 2):
        try:
            with get_lock():
                cursor = get_connection().cursor()
                cursor.execute(sql)
                names = [c[0].split(".")[-1] for c in cursor.description]
                rows = cursor.fetchall()
                cursor.close()
            return pd.DataFrame(rows, columns=names)
        except Exception:
            if attempt == 2:
                raise
            get_connection.clear()  # reconnect once, then try again


def run(label, sql):
    QUERY_LOG.append((label, sql))
    return hive_query(sql).copy()


# ---------- SQL building helpers ----------
def lit(value):
    """Safely write a text value into HiveQL."""
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


def match_where(f):
    """WHERE conditions on the matches table (alias m)."""
    c = [f"m.season BETWEEN {f['lo']} AND {f['hi']}"]
    if f["team"] != ALL:
        c.append(f"(m.team1 = {lit(f['team'])} OR m.team2 = {lit(f['team'])})")
    if f["venue"] != ALL:
        c.append(f"m.venue = {lit(f['venue'])}")
    return " AND ".join(c)


def ball_sql(f, select, team_col=None, extra=None, group=None, having=None, order=None, limit=None):
    """Query on deliveries (alias d); super overs excluded; joins matches only if a venue is chosen."""
    src = "deliveries d"
    conds = ["d.is_super_over = 0", f"d.season BETWEEN {f['lo']} AND {f['hi']}"]
    if f["venue"] != ALL:
        src += " JOIN matches m ON d.match_id = m.match_id"
        conds.append(f"m.venue = {lit(f['venue'])}")
    if f["team"] != ALL and team_col:
        conds.append(f"d.{team_col} = {lit(f['team'])}")
    conds += extra or []
    sql = f"SELECT {select} FROM {src} WHERE {' AND '.join(conds)}"
    for word, part in (("GROUP BY", group), ("HAVING", having), ("ORDER BY", order)):
        if part:
            sql += f" {word} {part}"
    return sql + (f" LIMIT {int(limit)}" if limit else "")


# ---------- Small display helpers ----------
def kpi(column, label, value):
    with column:
        with st.container(border=True):
            st.metric(label, value)


def whole(x):
    return "-" if pd.isna(x) else f"{int(x):,}"


def decimal(x):
    return "-" if pd.isna(x) else f"{float(x):,.2f}"


def chart(fig):
    fig.update_layout(margin=dict(l=10, r=10, t=50, b=10))
    st.plotly_chart(fig, use_container_width=True)


def empty(df):
    if df.empty:
        st.info("No data for the selected filters. Try widening the season range or clearing a filter.")
    return df.empty


def show_sql():
    with st.expander("HiveQL queries behind this page"):
        for label, sql in QUERY_LOG:
            st.markdown(f"**{label}**")
            st.code(sql, language="sql")


# ---------- Sidebar ----------
def sidebar():
    st.sidebar.title("🏏 IPL Analytics")
    page = st.sidebar.radio("Page", PAGES)
    st.sidebar.markdown("### Filters")
    seasons = run("Seasons", "SELECT DISTINCT season FROM matches ORDER BY season")["season"].tolist()
    teams = run("Teams", "SELECT team1 AS team FROM matches UNION SELECT team2 FROM matches")["team"].tolist()
    venues = run("Venues", "SELECT DISTINCT venue FROM matches")["venue"].tolist()
    players = run("Players", "SELECT batter AS player FROM deliveries UNION "
                             "SELECT bowler FROM deliveries")["player"].tolist()
    lo, hi = st.sidebar.select_slider("Season range", options=seasons, value=(seasons[0], seasons[-1]))
    f = {
        "lo": int(lo), "hi": int(hi),
        "team": st.sidebar.selectbox("Team", [ALL] + sorted(teams)),
        "venue": st.sidebar.selectbox("Venue", [ALL] + sorted(venues)),
        "player": st.sidebar.selectbox("Player (Batting and Bowling pages)", [ALL] + sorted(players)),
    }
    st.sidebar.caption("Super-over deliveries are excluded from batting, bowling and team statistics.")
    return page, f


# ---------- Page 1: Overview ----------
def page_overview(f):
    st.title("Overview")
    mw = match_where(f)
    joined = ("deliveries d JOIN matches m ON d.match_id = m.match_id "
              f"WHERE {mw} AND d.season BETWEEN {f['lo']} AND {f['hi']}")
    m = run("Match totals", f"SELECT COUNT(*) AS matches FROM matches m WHERE {mw}").iloc[0]
    teams = run("Teams", f"SELECT COUNT(*) AS n FROM (SELECT m.team1 AS t FROM matches m WHERE {mw} "
                         f"UNION SELECT m.team2 FROM matches m WHERE {mw}) x").iloc[0, 0]
    d = run("Delivery totals", f"SELECT COUNT(*) AS deliveries, SUM(d.total_runs) AS runs, "
                               f"SUM(d.is_four) AS fours, SUM(d.is_six) AS sixes FROM {joined}").iloc[0]
    players = run("Players", "SELECT COUNT(*) AS n FROM (SELECT d.batter AS p FROM " + joined +
                  " UNION SELECT d.bowler FROM " + joined + " UNION SELECT d.non_striker FROM " + joined + ") x").iloc[0, 0]
    cols = st.columns(5)
    kpi(cols[0], "Total matches", whole(m["matches"]))
    kpi(cols[1], "Total deliveries", whole(d["deliveries"]))
    kpi(cols[2], "Teams", whole(teams))
    kpi(cols[3], "Players", whole(players))
    kpi(cols[4], "Runs scored", whole(d["runs"]))
    st.caption("Totals include super-over deliveries; the charts below exclude them.")

    by_season = run("Matches per season", f"SELECT m.season, COUNT(*) AS matches FROM matches m "
                                          f"WHERE {mw} GROUP BY m.season ORDER BY m.season")
    runs = run("Runs per season", f"SELECT d.season, SUM(d.total_runs) AS runs, "
                                  f"ROUND(6 * SUM(d.total_runs) / SUM(d.is_legal), 2) AS run_rate FROM {joined} "
                                  f"AND d.is_super_over = 0 GROUP BY d.season ORDER BY d.season")
    if empty(by_season):
        return
    left, right = st.columns(2)
    with left:
        chart(px.bar(by_season, x="season", y="matches", title="Matches per season", text="matches"))
    with right:
        chart(px.line(runs, x="season", y="run_rate", markers=True, title="Run rate per over by season"))
    st.dataframe(by_season.merge(runs, on="season"), use_container_width=True, hide_index=True)


# ---------- Page 2: Batting ----------
def page_batting(f):
    st.title("Batting analysis")
    player = None if f["player"] == ALL else f["player"]
    extra = [f"d.batter = {lit(player)}"] if player else None
    top_n = st.slider("Number of batters in the leaderboard", 5, 20, 10)

    agg = run("Batting totals", ball_sql(
        f, "SUM(d.batter_runs) AS runs, SUM(d.ball_faced) AS balls, SUM(d.is_four) AS fours, "
           "SUM(d.is_six) AS sixes", team_col="batting_team", extra=extra)).iloc[0]
    cols = st.columns(4)
    kpi(cols[0], "Runs" + (f" - {player}" if player else ""), whole(agg["runs"]))
    kpi(cols[1], "Strike rate", decimal(100 * agg["runs"] / agg["balls"]) if agg["balls"] else "-")
    kpi(cols[2], "Fours", whole(agg["fours"]))
    kpi(cols[3], "Sixes", whole(agg["sixes"]))

    top = run("Top batters", ball_sql(
        f, "d.batter, COUNT(DISTINCT d.match_id) AS matches, SUM(d.batter_runs) AS runs, "
           "SUM(d.ball_faced) AS balls_faced, ROUND(100 * SUM(d.batter_runs) / SUM(d.ball_faced), 2) AS strike_rate, "
           "SUM(d.is_four) AS fours, SUM(d.is_six) AS sixes", team_col="batting_team",
        group="d.batter", order="runs DESC", limit=top_n))
    if empty(top):
        return
    st.subheader("Top run-scorers")
    chart(px.bar(top.sort_values("runs"), x="runs", y="batter", orientation="h", text="runs",
                 hover_data=["matches", "strike_rate", "fours", "sixes"]))
    st.dataframe(top, use_container_width=True, hide_index=True)

    st.subheader("Highest individual scores" + (f" - {player}" if player else ""))
    high = run("Highest scores", ball_sql(
        f, "d.batter, SUM(d.batter_runs) AS runs, SUM(d.ball_faced) AS balls, SUM(d.is_four) AS fours, "
           "SUM(d.is_six) AS sixes, d.batting_team AS team, d.bowling_team AS opposition, d.season",
        team_col="batting_team", extra=extra,
        group="d.match_id, d.innings, d.batter, d.batting_team, d.bowling_team, d.season",
        order="runs DESC, balls ASC", limit=10))
    st.dataframe(high, use_container_width=True, hide_index=True)

    st.subheader("Season-wise batting" + (f" - {player}" if player else " (all batters)"))
    sw = run("Runs by season", ball_sql(
        f, "d.season, SUM(d.batter_runs) AS runs, SUM(d.ball_faced) AS balls, "
           "ROUND(100 * SUM(d.batter_runs) / SUM(d.ball_faced), 2) AS strike_rate",
        team_col="batting_team", extra=extra, group="d.season", order="d.season"))
    if not empty(sw):
        left, right = st.columns(2)
        with left:
            chart(px.bar(sw, x="season", y="runs", title="Runs per season"))
        with right:
            chart(px.line(sw, x="season", y="strike_rate", markers=True, title="Strike rate per season"))


# ---------- Page 3: Bowling ----------
def page_bowling(f):
    st.title("Bowling analysis")
    player = None if f["player"] == ALL else f["player"]
    top_n = st.slider("Number of bowlers in the leaderboard", 5, 20, 10)
    bowler_select = ("d.bowler, COUNT(DISTINCT d.match_id) AS matches, SUM(d.bowler_wicket) AS wickets, "
                     "SUM(d.is_legal) AS balls, SUM(d.bowler_runs) AS runs_conceded, "
                     "ROUND(6 * SUM(d.bowler_runs) / SUM(d.is_legal), 2) AS economy")

    top = run("Top wicket-takers", ball_sql(
        f, bowler_select, team_col="bowling_team", group="d.bowler",
        having="SUM(d.is_legal) > 0", order="wickets DESC, economy ASC", limit=top_n))
    if empty(top):
        return
    cols = st.columns(3)
    kpi(cols[0], "Most wickets", f"{top.iloc[0]['bowler']} ({whole(top.iloc[0]['wickets'])})")
    best = top.sort_values("economy").iloc[0]
    kpi(cols[1], "Best economy in the top list", f"{best['bowler']} ({decimal(best['economy'])})")
    kpi(cols[2], "Wickets in the top list", whole(top["wickets"].sum()))

    st.subheader("Top wicket-takers")
    chart(px.bar(top.sort_values("wickets"), x="wickets", y="bowler", orientation="h", text="wickets",
                 hover_data=["matches", "economy"]))
    st.dataframe(top, use_container_width=True, hide_index=True)

    st.subheader("Wickets versus economy")
    min_balls = st.slider("Minimum legal balls bowled", 60, 1500, 300, step=60)
    scatter = run("Wickets and economy", ball_sql(
        f, bowler_select, team_col="bowling_team", group="d.bowler",
        having=f"SUM(d.is_legal) >= {int(min_balls)}", order="wickets DESC", limit=80))
    if not empty(scatter):
        chart(px.scatter(scatter, x="economy", y="wickets", size="balls", hover_name="bowler",
                         title="Each dot is a bowler: lower economy and more wickets is better"))

    st.subheader("Wickets by type of dismissal (credited to bowlers)")
    kinds = run("Dismissal types", ball_sql(
        f, "d.dismissal_type, COUNT(*) AS wickets", team_col="bowling_team",
        extra=["d.bowler_wicket = 1"] + ([f"d.bowler = {lit(player)}"] if player else []),
        group="d.dismissal_type", order="wickets DESC"))
    if not empty(kinds):
        chart(px.pie(kinds, names="dismissal_type", values="wickets", hole=0.4))

    st.subheader("Compare bowlers season by season")
    default = [player] if player else top["bowler"].head(3).tolist()
    chosen = st.multiselect("Bowlers to compare", sorted(set(top["bowler"]) | set(default)), default=default)
    if chosen:
        names = ", ".join(lit(b) for b in chosen)
        comp = run("Bowler comparison", ball_sql(
            f, "d.bowler, d.season, SUM(d.bowler_wicket) AS wickets, "
               "ROUND(6 * SUM(d.bowler_runs) / SUM(d.is_legal), 2) AS economy",
            team_col="bowling_team", extra=[f"d.bowler IN ({names})"],
            group="d.bowler, d.season", order="d.season"))
        left, right = st.columns(2)
        with left:
            chart(px.line(comp, x="season", y="wickets", color="bowler", markers=True, title="Wickets per season"))
        with right:
            chart(px.line(comp, x="season", y="economy", color="bowler", markers=True, title="Economy per season"))


# ---------- Page 4: Teams ----------
TEAM_RESULTS = ("WITH tm AS (SELECT m.team1 AS team, m.winner AS winner, m.season AS season FROM matches m WHERE {w} "
                "UNION ALL SELECT m.team2, m.winner, m.season FROM matches m WHERE {w}) ")


def page_teams(f):
    st.title("Team analysis")
    all_teams = dict(f, team=ALL)  # compare every team; the Team filter highlights one below
    w = match_where(all_teams)
    wins = run("Team results", TEAM_RESULTS.format(w=w) + (
        "SELECT team, COUNT(*) AS matches, SUM(CASE WHEN winner = team THEN 1 ELSE 0 END) AS wins, "
        "SUM(CASE WHEN winner IS NOT NULL AND winner <> team THEN 1 ELSE 0 END) AS losses, "
        "ROUND(100 * SUM(CASE WHEN winner = team THEN 1 ELSE 0 END) / "
        "SUM(CASE WHEN winner IS NOT NULL THEN 1 ELSE 0 END), 1) AS win_pct FROM tm GROUP BY team ORDER BY wins DESC"))
    if empty(wins):
        return
    runs = run("Team runs", ball_sql(
        all_teams, "d.batting_team AS team, SUM(d.total_runs) AS runs, "
                   "COUNT(DISTINCT CONCAT(d.match_id, '-', d.innings)) AS innings, "
                   "ROUND(6 * SUM(d.total_runs) / SUM(d.is_legal), 2) AS run_rate",
        group="d.batting_team", order="runs DESC"))
    runs["avg_per_innings"] = (runs["runs"] / runs["innings"]).round(1)

    left, right = st.columns(2)
    with left:
        chart(px.bar(wins, x="team", y="wins", color="win_pct", title="Match wins (colour = win %)",
                     color_continuous_scale="Blues", hover_data=["matches", "losses"]))
    with right:
        chart(px.bar(runs, x="team", y="runs", color="run_rate", title="Total runs (colour = run rate)",
                     color_continuous_scale="Oranges", hover_data=["avg_per_innings"]))
    st.dataframe(wins.merge(runs, on="team", how="left"), use_container_width=True, hide_index=True)

    st.subheader("Team performance by season")
    by_season = run("Wins by season", TEAM_RESULTS.format(w=w) + (
        "SELECT team, season, COUNT(*) AS matches, SUM(CASE WHEN winner = team THEN 1 ELSE 0 END) AS wins "
        "FROM tm GROUP BY team, season ORDER BY season"))
    if f["team"] == ALL:
        pivot = by_season.pivot(index="team", columns="season", values="wins").fillna(0)
        chart(px.imshow(pivot, text_auto=True, aspect="auto", color_continuous_scale="Blues",
                        title="Wins per team per season"))
    else:
        one = by_season[by_season["team"] == f["team"]].copy()
        one["losses_and_no_results"] = one["matches"] - one["wins"]
        chart(px.bar(one, x="season", y=["wins", "losses_and_no_results"], barmode="stack",
                     title=f"{f['team']}: results by season"))


# ---------- Page 5: Matches ----------
def page_matches(f):
    st.title("Match analysis")
    st.caption("Filters apply to matches involving the selected team, season range and venue.")
    mw = match_where(f)

    st.subheader("Toss impact")
    toss = run("Toss versus result", (
        "SELECT m.toss_decision AS decision, COUNT(*) AS matches, "
        "SUM(CASE WHEN m.toss_winner = m.winner THEN 1 ELSE 0 END) AS toss_winner_won "
        f"FROM matches m WHERE {mw} AND m.winner IS NOT NULL GROUP BY m.toss_decision"))
    if empty(toss):
        return
    toss["toss_winner_win_pct"] = (100 * toss["toss_winner_won"] / toss["matches"]).round(1)
    left, right = st.columns(2)
    with left:
        chart(px.bar(toss, x="decision", y="toss_winner_win_pct", text="toss_winner_win_pct",
                     title="How often the toss winner won (by toss decision)", hover_data=["matches"]))
    by_season = run("Toss impact by season", (
        "SELECT m.season, COUNT(*) AS matches, SUM(CASE WHEN m.toss_winner = m.winner THEN 1 ELSE 0 END) AS won "
        f"FROM matches m WHERE {mw} AND m.winner IS NOT NULL GROUP BY m.season ORDER BY m.season"))
    by_season["toss_winner_win_pct"] = (100 * by_season["won"] / by_season["matches"]).round(1)
    with right:
        chart(px.line(by_season, x="season", y="toss_winner_win_pct", markers=True,
                      title="Toss winner's win % by season"))

    completed = ("innings_totals t JOIN matches m ON t.match_id = m.match_id AND t.season = m.season "
                 f"WHERE m.result <> 'no result' AND m.method IS NULL AND {mw}")
    st.subheader("First innings versus second innings")
    innings = run("Average score by innings", "SELECT t.season, t.innings, ROUND(AVG(t.runs), 1) AS avg_score "
                                              f"FROM {completed} GROUP BY t.season, t.innings ORDER BY t.season")
    if not empty(innings):
        innings["innings"] = innings["innings"].map({1: "First innings", 2: "Second innings"})
        chart(px.line(innings, x="season", y="avg_score", color="innings", markers=True,
                      title="Average score (completed matches without rain rules)"))

    st.subheader("Venue-wise average scores")
    min_matches = st.slider("Minimum matches at the venue", 1, 30, 5)
    venues = run("Venue averages", (
        "SELECT m.venue, COUNT(DISTINCT m.match_id) AS matches, ROUND(AVG(t.runs), 1) AS avg_score, "
        "ROUND(AVG(CASE WHEN t.innings = 1 THEN t.runs END), 1) AS avg_first_innings, "
        "ROUND(AVG(CASE WHEN t.innings = 2 THEN t.runs END), 1) AS avg_second_innings "
        f"FROM {completed} GROUP BY m.venue HAVING COUNT(DISTINCT m.match_id) >= {int(min_matches)} "
        "ORDER BY avg_score DESC"))
    if not empty(venues):
        chart(px.bar(venues.sort_values("avg_score"), x="avg_score", y="venue", orientation="h",
                     hover_data=["matches", "avg_first_innings", "avg_second_innings"]))

    st.subheader("Powerplay (overs 1-6) and death overs (16-20)")
    phases = run("Powerplay and death overs", ball_sql(
        dict(f, team=ALL), "d.batting_team AS team, d.phase, SUM(d.total_runs) AS runs, SUM(d.is_legal) AS balls, "
                           "SUM(d.team_wicket) AS wickets_lost, ROUND(6 * SUM(d.total_runs) / SUM(d.is_legal), 2) AS run_rate",
        extra=["d.phase IN ('powerplay', 'death')"], group="d.batting_team, d.phase", order="run_rate DESC"))
    if not empty(phases):
        chart(px.bar(phases, x="team", y="run_rate", color="phase", barmode="group",
                     title="Run rate by team and phase", hover_data=["runs", "wickets_lost"]))


# ---------- Main ----------
try:
    page, filters = sidebar()
except Exception as error:
    st.error("Could not reach Hive. Check that HiveServer2 is running on port 10000 "
             "(run: ss -ltn | grep 10000).")
    st.exception(error)
    st.stop()

QUERY_LOG.clear()
{"Overview": page_overview, "Batting": page_batting, "Bowling": page_bowling,
 "Teams": page_teams, "Matches": page_matches}[page](filters)
show_sql()
