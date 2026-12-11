#!/bin/bash
# Container entry point: start the KoSIT validator daemon, then the API or the demo.
set -e

java -jar validator/validator-1.6.3-standalone.jar \
  -s validator/config/scenarios.xml -r validator/config \
  -D -H localhost -P 8081 --disable-gui &

echo "Waiting for the KoSIT validator..."
ready=false
for i in $(seq 1 90); do
  if curl -sf http://localhost:8081/server/health > /dev/null; then
    echo "Validator ready."
    ready=true
    break
  fi
  sleep 2
done
if [ "$ready" != true ]; then
  echo "WARNING: KoSIT validator did not start; results will be marked 'xml_built'." >&2
fi

case "${APP_MODE:-demo}" in
  api)
    exec python -m uvicorn src.api:app --host 0.0.0.0 --port "${PORT:-8000}"
    ;;
  demo)
    exec python app.py
    ;;
  *)
    echo "Unknown APP_MODE '${APP_MODE}'; use 'api' or 'demo'." >&2
    exit 1
    ;;
esac
