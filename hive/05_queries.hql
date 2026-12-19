USE cricket_analysis;

-- @name: q01_top_run_scorers
-- @title: Top 10 run-scoring batters
WITH batting AS (
  SELECT batter, COUNT(DISTINCT match_id) AS matches, SUM(batter_runs) AS runs,
         SUM(ball_faced) AS balls_faced, SUM(is_four) AS fours, SUM(is_six) AS sixes
  FROM deliveries WHERE is_super_over = 0 GROUP BY batter),
outs AS (
  SELECT player_dismissed AS batter, COUNT(*) AS dismissals
  FROM deliveries WHERE is_super_over = 0 AND team_wicket = 1 GROUP BY player_dismissed)
SELECT b.batter, b.matches, b.runs, b.balls_faced,
       ROUND(100 * b.runs / b.balls_faced, 2) AS strike_rate,
       b.fours, b.sixes, COALESCE(o.dismissals, 0) AS dismissals,
       ROUND(b.runs / o.dismissals, 2) AS average
FROM batting b LEFT JOIN outs o ON b.batter = o.batter
ORDER BY b.runs DESC LIMIT 10;

-- @name: q02_top_wicket_takers
-- @title: Top 10 wicket-taking bowlers
SELECT bowler, COUNT(DISTINCT match_id) AS matches, SUM(bowler_wicket) AS wickets,
       SUM(is_legal) AS legal_balls, SUM(bowler_runs) AS runs_conceded,
       ROUND(6 * SUM(bowler_runs) / SUM(is_legal), 2) AS economy,
       ROUND(SUM(is_legal) / SUM(bowler_wicket), 1) AS balls_per_wicket
FROM deliveries WHERE is_super_over = 0
GROUP BY bowler ORDER BY wickets DESC, economy ASC LIMIT 10;

-- @name: q03_highest_individual_scores
-- @title: Top 10 highest individual scores in an innings
SELECT d.batter, SUM(d.batter_runs) AS runs, SUM(d.ball_faced) AS balls,
       SUM(d.is_four) AS fours, SUM(d.is_six) AS sixes,
       d.batting_team, d.bowling_team AS opposition, m.venue, m.match_date, d.match_id
FROM deliveries d JOIN matches m ON d.match_id = m.match_id
WHERE d.is_super_over = 0
GROUP BY d.match_id, d.innings, d.batter, d.batting_team, d.bowling_team, m.venue, m.match_date
ORDER BY runs DESC, balls ASC LIMIT 10;

-- @name: q04_team_total_runs
-- @title: Team-wise total runs (including extras)
SELECT batting_team AS team,
       COUNT(DISTINCT CONCAT(match_id, '-', innings)) AS innings_batted,
       SUM(total_runs) AS total_runs, SUM(is_legal) AS legal_balls,
       ROUND(SUM(total_runs) / COUNT(DISTINCT CONCAT(match_id, '-', innings)), 1) AS avg_per_innings,
       ROUND(6 * SUM(total_runs) / SUM(is_legal), 2) AS run_rate
FROM deliveries WHERE is_super_over = 0
GROUP BY batting_team ORDER BY total_runs DESC;

-- @name: q05_team_wins
-- @title: Team-wise match results
WITH tm AS (
  SELECT team1 AS team, winner, result FROM matches
  UNION ALL
  SELECT team2 AS team, winner, result FROM matches)
SELECT team, COUNT(*) AS matches_played,
       SUM(CASE WHEN winner = team THEN 1 ELSE 0 END) AS wins,
       SUM(CASE WHEN winner IS NOT NULL AND winner <> team THEN 1 ELSE 0 END) AS losses,
       SUM(CASE WHEN winner IS NULL THEN 1 ELSE 0 END) AS no_results,
       SUM(CASE WHEN result = 'tie' AND winner = team THEN 1 ELSE 0 END) AS super_over_wins
FROM tm GROUP BY team ORDER BY wins DESC;

-- @name: q06_season_summary
-- @title: Season-wise match statistics
WITH s AS (
  SELECT season, SUM(total_runs) AS total_runs, SUM(is_legal) AS legal_balls,
         SUM(is_four) AS fours, SUM(is_six) AS sixes, SUM(team_wicket) AS wickets
  FROM deliveries WHERE is_super_over = 0 GROUP BY season),
ms AS (
  SELECT season, COUNT(*) AS matches,
         SUM(CASE WHEN result = 'tie' THEN 1 ELSE 0 END) AS ties,
         SUM(CASE WHEN result = 'no result' THEN 1 ELSE 0 END) AS no_results
  FROM matches GROUP BY season)
SELECT ms.season, ms.matches, ms.ties, ms.no_results, s.total_runs,
       ROUND(s.total_runs / ms.matches, 1) AS runs_per_match,
       ROUND(6 * s.total_runs / s.legal_balls, 2) AS run_rate,
       s.fours, s.sixes, s.wickets
FROM ms JOIN s ON ms.season = s.season ORDER BY ms.season;

-- @name: q07_first_innings_avg
-- @title: Average first-innings score by season (blank season = all seasons)
SELECT t.season, COUNT(*) AS innings_count, ROUND(AVG(t.runs), 1) AS avg_score,
       MAX(t.runs) AS highest, MIN(t.runs) AS lowest
FROM innings_totals t JOIN matches m ON t.match_id = m.match_id
WHERE t.innings = 1 AND m.result <> 'no result' AND m.method IS NULL
GROUP BY t.season WITH ROLLUP ORDER BY t.season;

-- @name: q08_second_innings_avg
-- @title: Average second-innings score and chase success by season
SELECT t.season, COUNT(*) AS innings_count, ROUND(AVG(t.runs), 1) AS avg_score,
       MAX(t.runs) AS highest, MIN(t.runs) AS lowest,
       SUM(CASE WHEN m.result = 'wickets' THEN 1 ELSE 0 END) AS chases_won,
       ROUND(100 * SUM(CASE WHEN m.result = 'wickets' THEN 1 ELSE 0 END) / COUNT(*), 1) AS chase_win_pct
FROM innings_totals t JOIN matches m ON t.match_id = m.match_id
WHERE t.innings = 2 AND m.result <> 'no result' AND m.method IS NULL
GROUP BY t.season WITH ROLLUP ORDER BY t.season;

-- @name: q09_toss_vs_win
-- @title: Does winning the toss help? (decided matches only)
SELECT COALESCE(toss_decision, 'all') AS toss_decision, COUNT(*) AS matches,
       SUM(CASE WHEN toss_winner = winner THEN 1 ELSE 0 END) AS toss_winner_won,
       ROUND(100 * SUM(CASE WHEN toss_winner = winner THEN 1 ELSE 0 END) / COUNT(*), 1) AS toss_winner_win_pct
FROM matches WHERE winner IS NOT NULL
GROUP BY toss_decision WITH ROLLUP ORDER BY toss_decision;

-- @name: q10_venue_scores
-- @title: Venue-wise average scores (venues with 5+ completed matches)
SELECT m.venue, COUNT(DISTINCT m.match_id) AS matches,
       ROUND(AVG(CASE WHEN t.innings = 1 THEN t.runs END), 1) AS avg_first_innings,
       ROUND(AVG(CASE WHEN t.innings = 2 THEN t.runs END), 1) AS avg_second_innings,
       ROUND(AVG(t.runs), 1) AS avg_score, MAX(t.runs) AS highest_total
FROM innings_totals t JOIN matches m ON t.match_id = m.match_id
WHERE m.result <> 'no result' AND m.method IS NULL
GROUP BY m.venue HAVING COUNT(DISTINCT m.match_id) >= 5
ORDER BY avg_score DESC;

-- @name: q11_successful_teams
-- @title: Most successful teams (win % and titles)
WITH tm AS (
  SELECT team1 AS team, winner, stage FROM matches
  UNION ALL
  SELECT team2 AS team, winner, stage FROM matches)
SELECT team, COUNT(*) AS matches_played,
       SUM(CASE WHEN winner = team THEN 1 ELSE 0 END) AS wins,
       ROUND(100 * SUM(CASE WHEN winner = team THEN 1 ELSE 0 END)
             / SUM(CASE WHEN winner IS NOT NULL THEN 1 ELSE 0 END), 1) AS win_pct,
       SUM(CASE WHEN stage = 'Final' THEN 1 ELSE 0 END) AS finals_played,
       SUM(CASE WHEN stage = 'Final' AND winner = team THEN 1 ELSE 0 END) AS titles
FROM tm GROUP BY team ORDER BY titles DESC, win_pct DESC;

-- @name: q12_top3_batters_per_season
-- @title: Top 3 run-scorers in each season
SELECT season, rank_in_season, batter, runs, balls_faced FROM (
  SELECT season, batter, SUM(batter_runs) AS runs, SUM(ball_faced) AS balls_faced,
         ROW_NUMBER() OVER (PARTITION BY season ORDER BY SUM(batter_runs) DESC) AS rank_in_season
  FROM deliveries WHERE is_super_over = 0 GROUP BY season, batter) r
WHERE rank_in_season <= 3 ORDER BY season, rank_in_season;

-- @name: q13_powerplay_by_team
-- @title: Powerplay (overs 1-6) batting by team
SELECT batting_team AS team,
       COUNT(DISTINCT CONCAT(match_id, '-', innings)) AS innings_count,
       SUM(total_runs) AS runs, SUM(is_legal) AS legal_balls, SUM(team_wicket) AS wickets_lost,
       ROUND(6 * SUM(total_runs) / SUM(is_legal), 2) AS run_rate,
       ROUND(SUM(total_runs) / COUNT(DISTINCT CONCAT(match_id, '-', innings)), 1) AS avg_runs_per_innings
FROM deliveries WHERE is_super_over = 0 AND phase = 'powerplay'
GROUP BY batting_team ORDER BY run_rate DESC;

-- @name: q14_death_overs_by_team
-- @title: Death overs (overs 16-20) batting by team
SELECT batting_team AS team,
       COUNT(DISTINCT CONCAT(match_id, '-', innings)) AS innings_count,
       SUM(total_runs) AS runs, SUM(is_legal) AS legal_balls, SUM(team_wicket) AS wickets_lost,
       ROUND(6 * SUM(total_runs) / SUM(is_legal), 2) AS run_rate,
       ROUND(SUM(total_runs) / COUNT(DISTINCT CONCAT(match_id, '-', innings)), 1) AS avg_runs_per_innings
FROM deliveries WHERE is_super_over = 0 AND phase = 'death'
GROUP BY batting_team ORDER BY run_rate DESC;

-- @name: q15_team_batting_vs_bowling
-- @title: Team batting versus bowling comparison
WITH bat AS (
  SELECT batting_team AS team, COUNT(DISTINCT CONCAT(match_id, '-', innings)) AS innings_batted,
         SUM(total_runs) AS runs_scored, SUM(is_legal) AS balls_faced, SUM(team_wicket) AS wickets_lost
  FROM deliveries WHERE is_super_over = 0 GROUP BY batting_team),
bowl AS (
  SELECT bowling_team AS team, COUNT(DISTINCT CONCAT(match_id, '-', innings)) AS innings_bowled,
         SUM(total_runs) AS runs_conceded, SUM(is_legal) AS balls_bowled, SUM(team_wicket) AS wickets_taken
  FROM deliveries WHERE is_super_over = 0 GROUP BY bowling_team)
SELECT bat.team, bat.runs_scored, ROUND(6 * bat.runs_scored / bat.balls_faced, 2) AS batting_run_rate,
       ROUND(bat.runs_scored / bat.innings_batted, 1) AS avg_score,
       bowl.runs_conceded, ROUND(6 * bowl.runs_conceded / bowl.balls_bowled, 2) AS bowling_economy,
       ROUND(bowl.runs_conceded / bowl.innings_bowled, 1) AS avg_conceded,
       bowl.wickets_taken, bat.wickets_lost,
       ROUND(6 * bat.runs_scored / bat.balls_faced - 6 * bowl.runs_conceded / bowl.balls_bowled, 2) AS run_rate_difference
FROM bat JOIN bowl ON bat.team = bowl.team
ORDER BY run_rate_difference DESC;
