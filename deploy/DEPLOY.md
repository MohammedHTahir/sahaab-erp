# Deploying Sahaab (`sahaab.app`) to Hetzner Ubuntu 24.04

1. **Create Frappe v16 Bench & Install Sahaab**
   ```bash
   su - frappe
   bench init sahaab-bench --frappe-branch version-16
   cd ~/sahaab-bench
   bench get-app erpnext --branch version-16
   bench get-app <your-sahaab-repo-url>
   bench new-site sahaab.app --install-app erpnext --install-app sahaab
   bench --site sahaab.app migrate
   bench build --app sahaab
   ```

2. **Start Precision CAD Microservices (Optional for .DWG / .STEP / .IGES / .FCStd)**
   ```bash
   cd ~/sahaab-bench/apps/sahaab/deploy
   docker compose -f docker-compose.cad.yml up -d --build
   ```
   Then set `CAD Engine URL = http://127.0.0.1:8100` in **Sahaab Settings** (or leave empty for instant browser-only `.DXF/.OBJ/.STL/.GLB` mode).

3. **Start Control Plane & Caddy Wildcard TLS (`*.sahaab.app`)**
   - Install `apps/sahaab/platform` in a dedicated venv and run `uvicorn app.main:app --host 127.0.0.1 --port 8090` via systemd.
   - Configure `CLOUDFLARE_API_TOKEN` in `/etc/caddy/caddy.env` and copy `deploy/caddy/Caddyfile.template` to `/etc/caddy/Caddyfile`.
