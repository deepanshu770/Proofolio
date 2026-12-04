#!/usr/bin/env bash
set -euo pipefail

# Dumps ProofFolio PostgreSQL (RDS or local-db container) and uploads gzipped SQL to Amazon S3.
# Example nightly cron (02:30 UTC):
#   30 2 * * * /opt/prooffolio/deploy/aws/scripts/backup-db-to-s3.sh >> /var/log/prooffolio-backup.log 2>&1

ENV_FILE="${ENV_FILE:-/opt/prooffolio/.env.prod}"
COMPOSE_FILE="${COMPOSE_FILE:-/opt/prooffolio/deploy/aws/docker-compose.free-tier.yml}"

if [ ! -f "${ENV_FILE}" ]; then
  echo "ERROR: ${ENV_FILE} not found." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
. "${ENV_FILE}"
set +a

: "${DATABASE_URL:?DATABASE_URL must be set in ${ENV_FILE}}"
: "${S3_BUCKET_NAME:?S3_BUCKET_NAME must be set in ${ENV_FILE}}"
AWS_REGION="${AWS_REGION:-ap-south-1}"

TIMESTAMP="$(date -u +%Y%m%d-%H%M%S)"
BACKUP_KEY="backups/db/prooffolio-${TIMESTAMP}.sql.gz"
TMP_DUMP="$(mktemp "/tmp/prooffolio-${TIMESTAMP}.XXXXXX.sql.gz")"
trap 'rm -f "${TMP_DUMP}"' EXIT

# Convert SQLAlchemy asyncpg URL (postgresql+asyncpg://...?ssl=require) to libpq URL
PG_URI="${DATABASE_URL/postgresql+asyncpg:\/\//postgresql:\/\/}"
PG_URI="${PG_URI/\?ssl=/?sslmode=}"
PG_URI="${PG_URI/&ssl=/&sslmode=}"

if docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" --profile local-db ps --status running --services 2>/dev/null | grep -qx "postgres"; then
  docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" --profile local-db exec -T postgres \
    pg_dump -U "${POSTGRES_USER:-prooffolio}" -d "${POSTGRES_DB:-prooffolio}" --no-owner --no-acl \
    | gzip -9 > "${TMP_DUMP}"
else
  docker run --rm --network host postgres:16-alpine \
    pg_dump "${PG_URI}" --no-owner --no-acl \
    | gzip -9 > "${TMP_DUMP}"
fi

aws s3 cp "${TMP_DUMP}" "s3://${S3_BUCKET_NAME}/${BACKUP_KEY}" --region "${AWS_REGION}"
echo "Uploaded backup to s3://${S3_BUCKET_NAME}/${BACKUP_KEY}"
