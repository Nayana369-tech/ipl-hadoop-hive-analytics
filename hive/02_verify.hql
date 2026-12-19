USE cricket_analysis;
SHOW TABLES;
SELECT 'stg_matches' AS tbl, COUNT(*) AS rows_found FROM stg_matches
UNION ALL SELECT 'stg_deliveries', COUNT(*) FROM stg_deliveries
UNION ALL SELECT 'matches', COUNT(*) FROM matches
UNION ALL SELECT 'deliveries', COUNT(*) FROM deliveries;
SELECT COUNT(*) AS partitions_found FROM (SHOW PARTITIONS deliveries) p;
SELECT SUM(total_runs) AS total_runs, SUM(team_wicket) AS team_wickets,
       SUM(bowler_wicket) AS bowler_wickets FROM deliveries;
SELECT * FROM matches WHERE season = 2017 LIMIT 2;
