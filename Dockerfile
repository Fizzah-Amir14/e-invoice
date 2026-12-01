FROM python:3.12-slim

# Java for the KoSIT validator; curl/unzip to fetch it
RUN apt-get update \
 && apt-get install -y --no-install-recommends default-jre-headless curl unzip \
 && rm -rf /var/lib/apt/lists/*

# Hugging Face runs the container as user 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    KOSIT_URL=http://localhost:8081 \
    GRADIO_SERVER_NAME=0.0.0.0 \
    GRADIO_SERVER_PORT=7860
WORKDIR $HOME/app

COPY --chown=user requirements-space.txt .
RUN pip install --no-cache-dir -r requirements-space.txt

# Official KoSIT validator + XRechnung rules, downloaded at build time
ARG VALIDATOR_URL=PASTE_THE_JAR_LINK_HERE
ARG CONFIG_URL=PASTE_THE_CONFIG_ZIP_LINK_HERE
RUN mkdir -p validator/config \
 && curl -fsSL -o validator/validator-1.6.3-standalone.jar "$VALIDATOR_URL" \
 && curl -fsSL -o /tmp/config.zip "$CONFIG_URL" \
 && unzip -q /tmp/config.zip -d validator/config \
 && rm /tmp/config.zip

COPY --chown=user . .
RUN sed -i 's/\r$//' start.sh        # Windows line endings would break bash

EXPOSE 7860
CMD ["bash", "start.sh"]