#!/usr/bin/env bash
set -euo pipefail

# Nightly Sahaab & SehaFlow Shared Bench Backup Script
# - Backs up every healthy Frappe site (MariaDB + private/public files)
# - Creates atomic SQLite snapshot of sahaab-control-plane.sqlite3
# - Dumps SehaFlow platform PostgreSQL database (platform-db-1)
# - Keeps 14 days local retention under /var/backups/sahaab
# - Optionally syncs to off-server R2 / S3 / Hetzner Storage Box via rclone if SAHAAB_BACKUP_RCLONE_REMOTE is set

BENCH_DIR="${SAHAAB_BENCH_DIR:-/home/frappe/medflow-bench}"
CP_DB="${SAHAAB_CP_DB:-/home/frappe/sahaab-control-plane.sqlite3}"
MEDFLOW_ENV="${MEDFLOW_PLATFORM_ENV:-${BENCH_DIR}/apps/medflow/platform/.env}"
BACKUP_ROOT="${SAHAAB_BACKUP_DIR:-/var/backups/sahaab}"
RETENTION_DAYS="${SAHAAB_BACKUP_RETENTION_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="${BACKUP_ROOT}/${STAMP}"

mkdir -p "${DEST}/sites" "${DEST}/control-plane"
chgrp frappe "${BACKUP_ROOT}" "${DEST}" || true
chmod 750 "${BACKUP_ROOT}" "${DEST}"
chown frappe:frappe "${DEST}/sites"
chmod 750 "${DEST}/sites"

echo "==> [${STAMP}] Backing up Frappe sites in ${BENCH_DIR}..."
OK_COUNT=0
for site_cfg in "${BENCH_DIR}"/sites/*/site_config.json; do
  [ -f "${site_cfg}" ] || continue
  site="$(basename "$(dirname "${site_cfg}")")"
  site_dest="${DEST}/sites/${site}"
  mkdir -p "${site_dest}"
  chown frappe:frappe "${site_dest}"
  echo "  -> Backing up ${site}..."
  if su - frappe -c "cd ${BENCH_DIR} && ~/.local/bin/bench --site ${site} backup --with-files --backup-path ${site_dest}" >/tmp/backup-${site}.log 2>&1; then
    echo "     [OK] ${site} ($(du -sh "${site_dest}" | awk '{print $1}'))"
    OK_COUNT=$((OK_COUNT + 1))
  else
    echo "     [WARN] Skipping ${site}: $(tail -n 2 /tmp/backup-${site}.log | tr '\n' ' ')"
  fi
  rm -f "/tmp/backup-${site}.log"
done

if [ -f "${CP_DB}" ]; then
  echo "==> Backing up Sahaab Control Plane SQLite database..."
  python3 -c "import sqlite3; src=sqlite3.connect('${CP_DB}'); dst=sqlite3.connect('${DEST}/control-plane/sahaab-control-plane.sqlite3'); src.backup(dst); dst.close(); src.close()"
  echo "     [OK] sahaab-control-plane.sqlite3"
fi

if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -qx 'platform-db-1'; then
  echo "==> Backing up SehaFlow Control Plane PostgreSQL database..."
  PG_USER="$(grep -E '^POSTGRES_USER=' "${MEDFLOW_ENV}" 2>/dev/null | cut -d= -f2- || echo postgres)"
  PG_DB="$(grep -E '^POSTGRES_DB=' "${MEDFLOW_ENV}" 2>/dev/null | cut -d= -f2- || echo platform)"
  if docker exec platform-db-1 pg_dump -U "${PG_USER:-postgres}" "${PG_DB:-platform}" | gzip -c > "${DEST}/control-plane/sehaflow-platform-db.sql.gz"; then
    echo "     [OK] sehaflow-platform-db.sql.gz ($(du -sh "${DEST}/control-plane/sehaflow-platform-db.sql.gz" | awk '{print $1}'))"
  else
    echo "     [WARN] Failed to dump sehaflow platform Postgres DB"
  fi
fi

echo "==> Pruning local backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_ROOT}" -mindepth 1 -maxdepth 1 -type d -mtime "+${RETENTION_DAYS}" -exec rm -rf {} +

if [ -n "${SAHAAB_BACKUP_RCLONE_REMOTE:-}" ] && command -v rclone >/dev/null 2>&1; then
  echo "==> Syncing ${DEST} to remote ${SAHAAB_BACKUP_RCLONE_REMOTE}/${STAMP}..."
  rclone copy "${DEST}" "${SAHAAB_BACKUP_RCLONE_REMOTE}/${STAMP}" --transfers 4
fi

echo "==> Backup completed (${OK_COUNT} sites): ${DEST} ($(du -sh "${DEST}" | awk '{print $1}'))"
