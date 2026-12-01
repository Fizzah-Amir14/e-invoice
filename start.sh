#!/bin/bash
set -e

java -jar validator/validator-1.6.3-standalone.jar \
  -s validator/config/scenarios.xml -r validator/config \
  -D -H localhost -P 8081 --disable-gui &

echo "Waiting for the KoSIT validator..."
for i in $(seq 1 90); do
  if curl -sf http://localhost:8081/server/health > /dev/null; then
    echo "Validator ready."
    break
  fi
  sleep 2
done

exec python app.py