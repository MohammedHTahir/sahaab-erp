#!/usr/bin/env bash
# Deploy Sahaab (sahaab.app + *.sahaab.app) onto an existing Frappe v16 / ERPNext v16 Hetzner bench
# (e.g. /home/frappe/medflow-bench on ubuntu-8gb-hel1-1) with complete site & database isolation.
set -euo pipefail

BENCH_DIR="${BENCH_DIR:-/home/frappe/medflow-bench}"
FRAPPE_USER="${FRAPPE_USER:-frappe}"
REPO_URL="${REPO_URL:-https://github.com/MohammedHTahir/sahaab-erp.git}"
SITE_NAME="${SITE_NAME:-sahaab.app}"
CADDYFILE="${CADDYFILE:-/etc/caddy/Caddyfile}"

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run as root."
  exit 1
fi

echo "==> 1/6 Installing sahaab app into ${BENCH_DIR} (does not touch sehaflow.app)..."
su - "${FRAPPE_USER}" -c "
  set -euo pipefail
  cd '${BENCH_DIR}'
  if [ ! -d apps/sahaab ]; then
    git clone --branch main '${REPO_URL}' apps/sahaab
  else
    git -C apps/sahaab pull --ff-only origin main || true
  fi
  if [ -x ~/.local/bin/uv ]; then
    ~/.local/bin/uv pip install -e apps/sahaab --python env/bin/python
  else
    env/bin/pip install -e apps/sahaab
  fi
  grep -qx sahaab sites/apps.txt || printf '\nsahaab\n' >> sites/apps.txt
  sed -i '/^[[:space:]]*$/d' sites/apps.txt
  cd apps/sahaab && yarn install --frozen-lockfile || yarn install
"

echo "==> 2/6 Creating isolated site '${SITE_NAME}' with erpnext + sahaab..."
if [ ! -d "${BENCH_DIR}/sites/${SITE_NAME}" ]; then
  if [ -z "${DB_ROOT_PASS:-}" ]; then
    read -rsp "Enter MariaDB root password: " DB_ROOT_PASS
    echo
  fi
  if [ -z "${ADMIN_PASS:-}" ]; then
    read -rsp "Choose Administrator password for ${SITE_NAME}: " ADMIN_PASS
    echo
  fi
  su - "${FRAPPE_USER}" -c "
    set -euo pipefail
    cd '${BENCH_DIR}'
    ~/.local/bin/bench new-site '${SITE_NAME}' \
      --db-root-password '${DB_ROOT_PASS}' \
      --admin-password '${ADMIN_PASS}' \
      --install-app erpnext \
      --install-app sahaab
  "
else
  echo "Site ${SITE_NAME} already exists; running migrate..."
fi

echo "==> 3/6 Migrating ${SITE_NAME}, compiling 40 locales, and building Three.js CAD bundle..."
su - "${FRAPPE_USER}" -c "
  set -euo pipefail
  cd '${BENCH_DIR}'
  ~/.local/bin/bench --site '${SITE_NAME}' migrate
  ~/.local/bin/bench compile-po-to-mo --app sahaab
  ~/.local/bin/bench build --app sahaab
  ~/.local/bin/bench --site '${SITE_NAME}' clear-cache
"

echo "==> 4/6 Setting up Sahaab Control Plane (port 8090)..."
su - "${FRAPPE_USER}" -c "
  set -euo pipefail
  cd '${BENCH_DIR}/apps/sahaab/platform'
  if command -v uv >/dev/null 2>&1 || [ -x ~/.local/bin/uv ]; then
    UV_BIN=\$(command -v uv || echo ~/.local/bin/uv)
    \${UV_BIN} venv .venv
    \${UV_BIN} pip install --python .venv/bin/python -e .
  else
    python3 -m venv .venv
    .venv/bin/pip install -e .
  fi
"

cp "${BENCH_DIR}/apps/sahaab/deploy/systemd/sahaab-control-plane.service" /etc/systemd/system/sahaab-control-plane.service
systemctl daemon-reload
systemctl enable --now sahaab-control-plane.service

echo "==> 5/6 Updating Caddyfile for ${SITE_NAME}, www.${SITE_NAME}, and *.${SITE_NAME}..."
if ! grep -q "sahaab.app" "${CADDYFILE}"; then
  cp "${CADDYFILE}" "${CADDYFILE}.bak.$(date +%Y%m%d%H%M%S)"
  cat >> "${CADDYFILE}" <<'EOF'

# Sahaab Root Marketing + Self-Service Signup (sahaab.app)
sahaab.app {
	tls {
		dns cloudflare {env.CLOUDFLARE_API_TOKEN}
	}
	import medflow_security_headers
	handle /api/v1/* {
		reverse_proxy 127.0.0.1:8090
	}
	import frappe_upstream
}

www.sahaab.app {
	tls {
		dns cloudflare {env.CLOUDFLARE_API_TOKEN}
	}
	redir https://sahaab.app{uri} permanent
}

# Sahaab Wildcard Tenant Studios (*.sahaab.app)
*.sahaab.app {
	tls {
		dns cloudflare {env.CLOUDFLARE_API_TOKEN}
	}
	import medflow_security_headers
	handle /api/v1/* {
		reverse_proxy 127.0.0.1:8090
	}
	import frappe_upstream
}
EOF
fi

caddy validate --config "${CADDYFILE}"
systemctl reload caddy

echo "==> 6/6 Restarting bench web workers..."
supervisorctl restart medflow-bench-web:

echo ""
echo "SAHAAB DEPLOYED CLEANLY!"
echo "  Marketing & 3D CAD Preview: https://sahaab.app"
echo "  Control Plane Health:       curl http://127.0.0.1:8090/health"
echo "  First-Run Studio Setup:     https://sahaab.app/setup"
