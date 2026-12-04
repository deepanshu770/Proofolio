#!/usr/bin/env bash
set -euo pipefail

# Pulls runtime configuration & secrets from AWS SSM Parameter Store (Standard tier = $0)
# using the EC2 IAM Instance Profile and writes a locked-down .env.prod file.

SSM_PATH="${SSM_PATH:-/prooffolio/prod}"
AWS_REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-ap-south-1}}"
OUT_FILE="${OUT_FILE:-/opt/prooffolio/.env.prod}"

mkdir -p "$(dirname "${OUT_FILE}")"
TMP_FILE="$(mktemp "${OUT_FILE}.XXXXXX")"
trap 'rm -f "${TMP_FILE}"' EXIT

aws ssm get-parameters-by-path \
  --region "${AWS_REGION}" \
  --path "${SSM_PATH}" \
  --recursive \
  --with-decryption \
  --output json | python3 -c '
import json, sys

data = json.load(sys.stdin)
params = data.get("Parameters", [])
if not params:
    print("ERROR: No parameters found under SSM path.", file=sys.stderr)
    sys.exit(1)

lines = []
for p in sorted(params, key=lambda item: item["Name"]):
    key = p["Name"].rstrip("/").rsplit("/", 1)[-1]
    val = str(p["Value"]).replace("\r", "").replace("\n", "\\n")
    lines.append(f"{key}={val}")

sys.stdout.write("\n".join(lines) + "\n")
' > "${TMP_FILE}"

chmod 600 "${TMP_FILE}"
mv "${TMP_FILE}" "${OUT_FILE}"
echo "Wrote $(wc -l < "${OUT_FILE}") parameters from ${SSM_PATH} (${AWS_REGION}) to ${OUT_FILE}."
