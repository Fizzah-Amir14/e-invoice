#!/usr/bin/env bash
# Download the official KoSIT validator and the XRechnung configuration into validator/.
# Used by the Dockerfile and by CI; checksums make every build reproducible.
#
#   bash scripts/fetch_validator.sh            # into ./validator
#   bash scripts/fetch_validator.sh /some/dir  # somewhere else
set -euo pipefail

DEST="${1:-validator}"

VALIDATOR_VERSION="1.6.3"
VALIDATOR_URL="https://github.com/itplr-kosit/validator/releases/download/v${VALIDATOR_VERSION}/validator-${VALIDATOR_VERSION}-standalone.jar"
VALIDATOR_SHA256="799e64befca97d4080e03608c80b85dd5a5ecc5f4ae4f35d1116ec2855b9a7c9"

CONFIG_TAG="v2026-08-31"
CONFIG_URL="https://github.com/itplr-kosit/validator-configuration-xrechnung/releases/download/${CONFIG_TAG}/xrechnung-3.0.2-validator-configuration-2026-08-31.zip"
CONFIG_SHA256="2530cd107c414511c5d0462ec10f886910395abfca820db82e83d70bf01221a8"

JAR="${DEST}/validator-${VALIDATOR_VERSION}-standalone.jar"

if [[ -f "${JAR}" && -f "${DEST}/config/scenarios.xml" ]]; then
  echo "KoSIT validator already present in ${DEST}/"
  exit 0
fi

mkdir -p "${DEST}/config"
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT

echo "Downloading KoSIT validator ${VALIDATOR_VERSION}..."
curl -fsSL -o "${tmp}/validator.jar" "${VALIDATOR_URL}"
echo "${VALIDATOR_SHA256}  ${tmp}/validator.jar" | sha256sum -c -

echo "Downloading XRechnung configuration ${CONFIG_TAG}..."
curl -fsSL -o "${tmp}/config.zip" "${CONFIG_URL}"
echo "${CONFIG_SHA256}  ${tmp}/config.zip" | sha256sum -c -

mv "${tmp}/validator.jar" "${JAR}"
unzip -q -o "${tmp}/config.zip" -d "${DEST}/config"
echo "KoSIT validator ready in ${DEST}/"
