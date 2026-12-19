USE cricket_analysis;
DROP VIEW IF EXISTS innings_totals;
CREATE VIEW innings_totals AS
SELECT match_id, season, innings, batting_team, bowling_team,
       SUM(total_runs) AS runs, SUM(is_legal) AS legal_balls, SUM(team_wicket) AS wickets
FROM deliveries
WHERE is_super_over = 0
GROUP BY match_id, season, innings, batting_team, bowling_team;
