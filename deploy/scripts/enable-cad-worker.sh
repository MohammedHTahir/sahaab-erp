#!/usr/bin/env bash
set -euo pipefail

# Build and start Sahaab Precision CAD Worker (CadQuery/OpenCascade + ezdxf) with 8GB VPS memory cap
# and wire cad_engine_url=http://127.0.0.1:8100 into active Sahaab Frappe sites.

BENCH_DIR="${SAHAAB_BENCH_DIR:-/home/frappe/medflow-bench}"
APP_DIR="${BENCH_DIR}/apps/sahaab"
COMPOSE_FILE="${APP_DIR}/deploy/docker-compose.cad.yml"

if ! command -v docker >/dev/null 2>&1; then
  echo "==> Installing Docker Engine & Compose plugin..."
  curl -fsSL https://get.docker.com | sh
  systemctl enable --now docker
fi

echo "==> Building & starting memory-capped CadQuery/OpenCascade CAD Worker (127.0.0.1:8100)..."
docker compose -f "${COMPOSE_FILE}" up -d --build

echo "==> Waiting for CAD worker health endpoint..."
HEALTHY=0
for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8100/health >/dev/null 2>&1; then
    echo "CadQuery API healthy: $(curl -fsS http://127.0.0.1:8100/health)"
    HEALTHY=1
    break
  fi
  sleep 2
done
if [ "${HEALTHY}" -ne 1 ]; then
  echo "ERROR: sahaab-cadquery-api did not become healthy on http://127.0.0.1:8100/health"
  docker logs --tail 40 sahaab-cadquery-api || true
  exit 1
fi

echo "==> Configuring Sahaab Settings.cad_engine_url on active Sahaab sites & future tenants..."
ENV_FILE="/home/frappe/sahaab-control-plane.env"
if [ -f "${ENV_FILE}" ]; then
  sed -i '/^SAHAAB_CAD_ENGINE_URL=/d' "${ENV_FILE}"
  echo "SAHAAB_CAD_ENGINE_URL=http://127.0.0.1:8100" >> "${ENV_FILE}"
  chown frappe:frappe "${ENV_FILE}"
  chmod 600 "${ENV_FILE}"
  systemctl restart sahaab-control-plane || true
fi
for site_dir in "${BENCH_DIR}"/sites/*sahaab.app; do
  [ -d "${site_dir}" ] || continue
  site="$(basename "${site_dir}")"
  su - frappe -c "cd ${BENCH_DIR} && ~/.local/bin/bench --site ${site} execute frappe.db.set_single_value --args '[\"Sahaab Settings\", \"cad_engine_url\", \"http://127.0.0.1:8100\"]'" || true
done

echo "==> Precision CAD Worker setup complete!"
docker ps --filter "name=sahaab-" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
