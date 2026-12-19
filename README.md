# IPL Cricket Analytics with Hadoop, Hive, Python and Streamlit

Big Data project analysing the complete Cricsheet IPL ball-by-ball dataset
(1,243 matches, 295,732 deliveries, 19 seasons).

## Pipeline
1. `scripts/preprocess.py` - converts Cricsheet JSON files into `matches.csv` and `deliveries.csv`
2. HDFS - files stored under `/cricket/raw`, `/cricket/processed` and `/cricket/results`
3. `hive/01_create_tables.hql` - creates the `cricket_analysis` database and tables
4. `hive/05_queries.hql` - the 15 HiveQL analysis queries
5. `scripts/run_queries.py` - runs the queries through PyHive and exports `results/*.csv`
6. `dashboard/app.py` - Streamlit dashboard querying Hive

## Environment
Ubuntu 24.04 (WSL2), Hadoop 3.3.6, Hive 4.0.1, Tez 0.10.4, Java 8, Python 3.12.
