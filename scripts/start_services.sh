#!/bin/bash
# Start Hadoop, YARN and HiveServer2 for the cricket project
start-dfs.sh
start-yarn.sh
sleep 20
hdfs dfsadmin -safemode wait
if ! ss -ltn | grep -q ':10000 '; then
  nohup hiveserver2 > ~/bigdata/hiveserver2.log 2>&1 &
  echo "Starting HiveServer2 - this takes about 90 seconds ..."
  for i in $(seq 1 60); do
    ss -ltn | grep -q ':10000 ' && break
    sleep 5
  done
fi
jps
ss -ltn | grep ':10000 ' && echo "All services are ready." || echo "HiveServer2 is NOT ready - check ~/bigdata/hiveserver2.log"
