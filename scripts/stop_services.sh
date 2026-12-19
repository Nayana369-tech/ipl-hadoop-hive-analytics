#!/bin/bash
# Stop everything cleanly (do this before shutting down your laptop)
pkill -f org.apache.hive.service.server.HiveServer2
sleep 5
stop-yarn.sh
stop-dfs.sh
jps
