USE cricket_analysis;
SHOW PARTITIONS deliveries;
SELECT SUM(total_runs) AS total_runs, SUM(team_wicket) AS team_wickets,
       SUM(bowler_wicket) AS bowler_wickets, COUNT(DISTINCT season) AS seasons
FROM deliveries;
SELECT match_id, match_date, team1, team2, winner, result, season
FROM matches WHERE season = 2017 LIMIT 2;
