# Rechnung2X: one image, two entry points
#   APP_MODE=api   -> FastAPI REST service on port 8000 (docs at /docs)
#   APP_MODE=demo  -> Gradio demo on port 7860 (default; what the Hugging Face Space runs)
# Both start the official KoSIT validator as a local daemon first.
FROM python:3.13-slim

# Java runs the KoSIT validator; curl/unzip fetch it and power the health checks
RUN apt-get update \
 && apt-get install -y --no-install-recommends default-jre-headless curl unzip \
 && rm -rf /var/lib/apt/lists/*

# Hugging Face runs the container as user 1000; never run as root
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_MODE=demo \
    KOSIT_URL=http://localhost:8081 \
    GRADIO_SERVER_NAME=0.0.0.0 \
    GRADIO_SERVER_PORT=7860
WORKDIR $HOME/app

# Dependencies first, so code changes don't reinstall them
COPY --chown=user requirements-space.txt .
RUN pip install --no-cache-dir -r requirements-space.txt

# Official KoSIT validator + XRechnung rules, checksum-verified
COPY --chown=user scripts/fetch_validator.sh scripts/
RUN bash scripts/fetch_validator.sh validator

COPY --chown=user . .
RUN sed -i 's/\r$//' start.sh        # Windows line endings would break bash

EXPOSE 7860 8000

# Healthy = the app answers AND the validator daemon is up
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD if [ "$APP_MODE" = "api" ]; then \
        curl -fs http://localhost:8000/health | grep -q '"validator":true'; \
      else \
        curl -fs http://localhost:7860/ > /dev/null; \
      fi

CMD ["bash", "start.sh"]
