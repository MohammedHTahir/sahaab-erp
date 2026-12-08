"""Frappe bench tenant provisioner for *.sahaab.app workspaces."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .config import PLANS, Settings


def provision_bench_site(
    settings: Settings,
    slug: str,
    plan_code: str,
    owner_email: str,
    trial_ends_on: str,
) -> dict:
    site_name = f"{slug}.{settings.base_domain}"
    plan = PLANS[plan_code]
    if settings.dry_run_provisioning:
        return {"site_name": site_name, "mode": "dry_run", "status": "ready"}

    bench_bin = Path(settings.bench_dir).parent / ".local" / "bin" / "bench"
    cmd = [
        str(bench_bin),
        "new-site",
        site_name,
        "--install-app",
        "erpnext",
        "--install-app",
        "sahaab",
    ]
    subprocess.run(cmd, cwd=settings.bench_dir, check=True)

    site_cfg_path = Path(settings.bench_dir) / "sites" / site_name / "site_config.json"
    cfg = json.loads(site_cfg_path.read_text(encoding="utf-8"))
    cfg.update({
        "sahaab_tenant_slug": slug,
        "sahaab_plan_code": plan_code,
        "sahaab_subscription_status": "trialing",
        "sahaab_trial_ends_on": trial_ends_on,
        "sahaab_max_users": plan["max_users"],
        "sahaab_max_projects": plan["max_projects"],
        "sahaab_owner_email": owner_email,
        "sahaab_control_plane_url": f"https://{settings.base_domain}",
    })
    site_cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return {"site_name": site_name, "mode": "live", "status": "ready"}
