#!/bin/bash
# R-2026-12-17a — when does HKO's 10-minute open-data file appear? Polls every 30 s for N minutes
# and logs the UTC time each new data timestamp (HKT) is first seen. Usage: 51_hko_poll.sh OUT.csv MINUTES
out=$1; n=$2; last=""
end=$(( $(date +%s) + 60 * n ))
while [ $(date +%s) -lt $end ]; do
  ts=$(curl -s --max-time 20 "https://data.weather.gov.hk/weatherAPI/hko_data/regional-weather/latest_since_midnight_maxmin.csv" | awk -F, '/HK Observatory/{print $1","$3}')
  if [ -n "$ts" ] && [ "$ts" != "$last" ]; then echo "$(date -u +%s),$(date -u +%H:%M:%S),$ts" >> $out; last=$ts; fi
  sleep 30
done
