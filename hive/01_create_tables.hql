CREATE DATABASE IF NOT EXISTS cricket_analysis;
USE cricket_analysis;

-- Staging tables: read the CSV files in HDFS exactly as they are
DROP TABLE IF EXISTS stg_matches;
CREATE EXTERNAL TABLE stg_matches (
  match_id STRING, season INT, season_label STRING, match_date DATE,
  venue STRING, city STRING, team1 STRING, team2 STRING,
  toss_winner STRING, toss_decision STRING, winner STRING, result STRING,
  win_by_runs INT, win_by_wickets INT, method STRING, stage STRING,
  player_of_match STRING)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/cricket/processed/matches'
TBLPROPERTIES ('skip.header.line.count'='1', 'serialization.null.format'='');

DROP TABLE IF EXISTS stg_deliveries;
CREATE EXTERNAL TABLE stg_deliveries (
  match_id STRING, season INT, innings INT, is_super_over INT,
  batting_team STRING, bowling_team STRING, over_no INT, ball_no INT,
  actual_delivery STRING, phase STRING, batter STRING, bowler STRING,
  non_striker STRING, batter_runs INT, extra_runs INT, total_runs INT,
  wides INT, noballs INT, byes INT, legbyes INT, penalty INT,
  bowler_runs INT, is_legal INT, ball_faced INT, is_four INT, is_six INT,
  player_dismissed STRING, dismissal_type STRING,
  team_wicket INT, bowler_wicket INT)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/cricket/processed/deliveries'
TBLPROPERTIES ('skip.header.line.count'='1', 'serialization.null.format'='');

-- Analysis tables: ORC format, partitioned by season
DROP TABLE IF EXISTS matches;
CREATE EXTERNAL TABLE matches (
  match_id STRING, season_label STRING, match_date DATE,
  venue STRING, city STRING, team1 STRING, team2 STRING,
  toss_winner STRING, toss_decision STRING, winner STRING, result STRING,
  win_by_runs INT, win_by_wickets INT, method STRING, stage STRING,
  player_of_match STRING)
PARTITIONED BY (season INT)
STORED AS ORC
LOCATION '/cricket/warehouse/matches';

DROP TABLE IF EXISTS deliveries;
CREATE EXTERNAL TABLE deliveries (
  match_id STRING, innings INT, is_super_over INT,
  batting_team STRING, bowling_team STRING, over_no INT, ball_no INT,
  actual_delivery STRING, phase STRING, batter STRING, bowler STRING,
  non_striker STRING, batter_runs INT, extra_runs INT, total_runs INT,
  wides INT, noballs INT, byes INT, legbyes INT, penalty INT,
  bowler_runs INT, is_legal INT, ball_faced INT, is_four INT, is_six INT,
  player_dismissed STRING, dismissal_type STRING,
  team_wicket INT, bowler_wicket INT)
PARTITIONED BY (season INT)
STORED AS ORC
LOCATION '/cricket/warehouse/deliveries';

-- Load the analysis tables (the partition column goes last in each SELECT)
SET hive.exec.dynamic.partition=true;
SET hive.exec.dynamic.partition.mode=nonstrict;

INSERT OVERWRITE TABLE matches PARTITION (season)
SELECT match_id, season_label, match_date, venue, city, team1, team2,
       toss_winner, toss_decision, winner, result, win_by_runs,
       win_by_wickets, method, stage, player_of_match, season
FROM stg_matches;

INSERT OVERWRITE TABLE deliveries PARTITION (season)
SELECT match_id, innings, is_super_over, batting_team, bowling_team,
       over_no, ball_no, actual_delivery, phase, batter, bowler, non_striker,
       batter_runs, extra_runs, total_runs, wides, noballs, byes, legbyes,
       penalty, bowler_runs, is_legal, ball_faced, is_four, is_six,
       player_dismissed, dismissal_type, team_wicket, bowler_wicket, season
FROM stg_deliveries;
