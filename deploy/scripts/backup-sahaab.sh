#!/usr/bin/env bash
set -euo pipefail

# Nightly Sahaab & Shared Bench Backup Script
# - Backs up every healthy Frappe site (MariaDB + private/public files)
# - Creates atomic SQLite snapshot of sahaab-control-plane.sqlite3
# - Keeps 14 days local retention under /var/backups/sahaab
# - Optionally syncs to off-server R2 / S3 / Hetzner Storage Box via rclone if SAHAAB_BACKUP_RCLONE_REMOTE is set

BENCH_DIR="${SAHAAB_BENCH_DIR:-/home/frappe/medflow-bench}"
CP_DB="${SAHAAB_CP_DB:-/home/frappe/sahaab-control-plane.sqlite3}"
BACKUP_ROOT="${SAHAAB_BACKUP_DIR:-/var/backups/sahaab}"
RETENTION_DAYS="${SAHAAB_BACKUP_RETENTION_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="${BACKUP_ROOT}/${STAMP}"

mkdir -p "${DEST}/sites" "${DEST}/control-plane"
chmod 700 "${BACKUP_ROOT}" "${DEST}"

echo "==> [${STAMP}] Backing up Frappe sites in ${BENCH_DIR}..."
for site_cfg in "${BENCH_DIR}"/sites/*/site_config.json; do
  [ -f "${site_cfg}" ] || continue
  site="$(basename "$(dirname "${site_cfg}")")"
  echo "  -> Backing up ${site}..."
  if su - frappe -c "cd ${BENCH_DIR} && ~/.local/bin/bench --site ${site} backup --with-files --backup-path ${DEST}/sites/${site}" >/dev/null 2>&1; then
    echo "     [OK] ${site}"
  else
    echo "     [WARN] Skipping ${site} (DB unreachable or stale site folder)"
  fi
done

if [ -f "${CP_DB}" ]; then
  echo "==> Backing up Sahaab Control Plane SQLite database..."
  python3 -c "import sqlite3; src=sqlite3.connect('${CP_DB}'); dst=sqlite3.connect('${DEST}/control-plane/sahaab-control-plane.sqlite3'); src.backup(dst); dst.close(); src.close()"
fi

echo "==> Pruning local backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_ROOT}" -mindepth 1 -maxdepth 1 -type d -mtime "+${RETENTION_DAYS}" -exec rm -rf {} +

if [ -n "${SAHAAB_BACKUP_RCLONE_REMOTE:-}" ] && command -v rclone >/dev/null 2>&1; then
  echo "==> Syncing ${DEST} to remote ${SAHAAB_BACKUP_RCLONE_REMOTE}/${STAMP}..."
  rclone copy "${DEST}" "${SAHAAB_BACKUP_RCLONE_REMOTE}/${STAMP}" --transfers 4
fi

echo "==> Backup completed: ${DEST} ($(du -sh "${DEST}" | awk '{print $1}'))"
