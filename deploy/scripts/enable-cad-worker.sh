#!/usr/bin/env bash
set -euo pipefail

# Build and start Sahaab Precision CAD Workers (CadQuery + FreeCAD) with 8GB VPS memory caps
# and wire cad_engine_url=http://127.0.0.1:8100 into active Sahaab Frappe sites.

BENCH_DIR="${SAHAAB_BENCH_DIR:-/home/frappe/medflow-bench}"
APP_DIR="${BENCH_DIR}/apps/sahaab"
COMPOSE_FILE="${APP_DIR}/deploy/docker-compose.cad.yml"

if ! command -v docker >/dev/null 2>&1; then
  echo "==> Installing Docker Engine & Compose plugin..."
  curl -fsSL https://get.docker.com | sh
  systemctl enable --now docker
fi

echo "==> Building & starting memory-capped CadQuery (8100) + FreeCAD (8101) workers..."
docker compose -f "${COMPOSE_FILE}" up -d --build

echo "==> Waiting for CAD worker health endpoint..."
for i in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8100/health >/dev/null 2>&1; then
    echo "CadQuery API healthy on http://127.0.0.1:8100"
    break
  fi
  sleep 2
done

echo "==> Configuring Sahaab Settings.cad_engine_url on active Sahaab sites..."
for site_dir in "${BENCH_DIR}"/sites/*sahaab.app; do
  [ -d "${site_dir}" ] || continue
  site="$(basename "${site_dir}")"
  su - frappe -c "cd ${BENCH_DIR} && ~/.local/bin/bench --site ${site} execute frappe.db.set_single_value --args '[\"Sahaab Settings\", \"cad_engine_url\", \"http://127.0.0.1:8100\"]'" || true
done

echo "==> Precision CAD Worker setup complete!"
docker ps --filter "name=sahaab-" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
