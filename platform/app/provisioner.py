"""Frappe bench tenant provisioner for *.sahaab.app workspaces (with Resend SMTP + welcome email)."""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
from pathlib import Path

from .config import PLANS, Settings
from .email_service import send_workspace_ready_email
from .models import get_conn


def _bench_bin(settings: Settings) -> str:
    candidate = Path(settings.bench_dir).parent / ".local" / "bin" / "bench"
    return str(candidate) if candidate.exists() else "bench"


def _extract_email_addr(sender: str) -> str:
    m = re.search(r"<([^>]+)>", sender or "")
    return (m.group(1) if m else (sender or "noreply@sahaab.app")).strip()


def _set_status(db_path: str, slug: str, status: str, error: str = "") -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE tenants SET provisioning_status = ?, provisioning_error = ? WHERE slug = ?",
            (status, (error or "")[:800], slug),
        )


def provision_bench_site(
    settings: Settings,
    slug: str,
    plan_code: str,
    owner_name: str,
    owner_email: str,
    owner_password: str,
    language: str,
    trial_ends_on: str,
    studio_name: str = "",
) -> dict:
    site_name = f"{slug}.{settings.base_domain}"
    plan = PLANS[plan_code]
    display_studio = (studio_name or slug).strip()

    if settings.dry_run_provisioning:
        _set_status(settings.db_path, slug, "ready", "")
        send_workspace_ready_email(
            settings,
            owner_name=owner_name,
            owner_email=owner_email,
            studio_name=display_studio,
            slug=slug,
            plan_code=plan_code,
            trial_ends_on=trial_ends_on,
            language=language,
        )
        return {"site_name": site_name, "mode": "dry_run", "status": "ready"}

    if not settings.db_root_password:
        err = "MARIADB_ROOT_PASSWORD is not configured in /home/frappe/sahaab-control-plane.env."
        _set_status(settings.db_path, slug, "failed", err)
        return {"site_name": site_name, "mode": "live", "status": "failed", "error": err}

    bench = _bench_bin(settings)
    env = os.environ.copy()
    env["PATH"] = f"{Path(settings.bench_dir).parent / '.local' / 'bin'}:/usr/local/bin:/usr/bin:/bin:" + env.get("PATH", "")

    admin_pw = secrets.token_urlsafe(18)
    user_pw = (owner_password or "").strip() or secrets.token_urlsafe(14)

    try:
        site_dir = Path(settings.bench_dir) / "sites" / site_name
        if not site_dir.exists():
            cmd = [
                bench,
                "new-site",
                site_name,
                "--db-root-username",
                settings.db_root_username,
                "--db-root-password",
                settings.db_root_password,
                "--admin-password",
                admin_pw,
                "--install-app",
                "erpnext",
                "--install-app",
                "sahaab",
            ]
            res = subprocess.run(cmd, cwd=settings.bench_dir, env=env, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError((res.stderr or res.stdout or "bench new-site failed")[-600:])

        site_cfg_path = site_dir / "site_config.json"
        cfg = json.loads(site_cfg_path.read_text(encoding="utf-8"))
        cfg.update({
            "sahaab_tenant_slug": slug,
            "sahaab_plan_code": plan_code,
            "sahaab_billing_cycle": "month",
            "sahaab_subscription_status": "trialing",
            "sahaab_trial_ends_on": trial_ends_on,
            "sahaab_max_users": plan["max_users"],
            "sahaab_max_projects": plan["max_projects"],
            "sahaab_plan_limits": {
                "enabled_users": plan["max_users"],
                "design_projects": plan["max_projects"],
            },
            "sahaab_has_billing_portal": False,
            "sahaab_owner_email": owner_email,
            "sahaab_control_plane_url": f"https://{settings.base_domain}",
        })
        site_cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

        # Create the studio owner User account, grant workspace roles, and configure Resend SMTP if enabled
        py_bin = str(Path(settings.bench_dir) / "env" / "bin" / "python")
        bootstrap_code = "\n".join([
            "import json, os, sys, frappe",
            "os.chdir(sys.argv[1])",
            "frappe.init(site=sys.argv[2])",
            "frappe.connect()",
            "frappe.set_user('Administrator')",
            "payload = json.loads(sys.argv[3])",
            "email = payload['email']",
            "name = payload['name']",
            "pw = payload['password']",
            "lang = payload['language'] or 'en'",
            "if not frappe.db.exists('User', email):",
            "    u = frappe.get_doc({'doctype': 'User', 'email': email, 'first_name': name, 'enabled': 1, 'user_type': 'System User', 'language': lang, 'send_welcome_email': 0})",
            "    u.insert(ignore_permissions=True)",
            "from frappe.utils.password import update_password",
            "update_password(email, pw)",
            "from sahaab.setup import grant_workspace_owner_roles",
            "grant_workspace_owner_roles(email)",
            "if payload.get('resend_api_key'):",
            "    from sahaab.api.email_setup import configure_resend_smtp",
            "    configure_resend_smtp(payload['resend_api_key'], payload.get('resend_from') or 'noreply@sahaab.app')",
            "if payload.get('cad_engine_url'):",
            "    frappe.db.set_single_value('Sahaab Settings', 'cad_engine_url', payload['cad_engine_url'])",
            "frappe.db.commit()",
            "frappe.destroy()",
        ])
        payload = json.dumps({
            "email": owner_email,
            "name": owner_name,
            "password": user_pw,
            "language": language,
            "resend_api_key": settings.resend_api_key,
            "resend_from": _extract_email_addr(settings.resend_from_email),
            "cad_engine_url": os.getenv("SAHAAB_CAD_ENGINE_URL", "").strip(),
        })
        ures = subprocess.run(
            [py_bin, "-c", bootstrap_code, str(Path(settings.bench_dir) / "sites"), site_name, payload],
            cwd=settings.bench_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        if ures.returncode != 0:
            raise RuntimeError((ures.stderr or ures.stdout or "owner user setup failed")[-500:])

        subprocess.run([bench, "--site", site_name, "enable-scheduler"], cwd=settings.bench_dir, env=env, check=False)
        subprocess.run([bench, "--site", site_name, "clear-cache"], cwd=settings.bench_dir, env=env, check=False)

        _set_status(settings.db_path, slug, "ready", "")
        send_workspace_ready_email(
            settings,
            owner_name=owner_name,
            owner_email=owner_email,
            studio_name=display_studio,
            slug=slug,
            plan_code=plan_code,
            trial_ends_on=trial_ends_on,
            language=language,
        )
        return {"site_name": site_name, "mode": "live", "status": "ready"}
    except Exception as exc:
        _set_status(settings.db_path, slug, "failed", str(exc))
        return {"site_name": site_name, "mode": "live", "status": "failed", "error": str(exc)}


def sync_tenant_subscription_to_site(
    settings: Settings,
    slug: str,
    plan_code: str | None,
    subscription_status: str,
    *,
    billing_provider: str | None = None,
    billing_cycle: str | None = None,
    paddle_customer_id: str | None = None,
    paddle_subscription_id: str | None = None,
    whop_user_id: str | None = None,
    whop_membership_id: str | None = None,
    current_period_end: str | None = None,
) -> bool:
    """Propagate Whop / Paddle subscription updates directly into the tenant's Frappe site_config.json."""
    if settings.dry_run_provisioning or not slug:
        return False
    site_name = f"{slug}.{settings.base_domain}"
    site_cfg_path = Path(settings.bench_dir) / "sites" / site_name / "site_config.json"
    if not site_cfg_path.exists():
        return False
    cfg = json.loads(site_cfg_path.read_text(encoding="utf-8"))
    cfg["sahaab_subscription_status"] = subscription_status
    if billing_provider:
        cfg["sahaab_billing_provider"] = billing_provider
    if billing_cycle:
        cfg["sahaab_billing_cycle"] = billing_cycle
    if paddle_customer_id:
        cfg["sahaab_paddle_customer_id"] = paddle_customer_id
        cfg["sahaab_has_billing_portal"] = True
    if paddle_subscription_id:
        cfg["sahaab_paddle_subscription_id"] = paddle_subscription_id
    if whop_user_id:
        cfg["sahaab_whop_user_id"] = whop_user_id
    if whop_membership_id:
        cfg["sahaab_whop_membership_id"] = whop_membership_id
        cfg["sahaab_has_billing_portal"] = True
    if current_period_end:
        cfg["sahaab_current_period_end"] = current_period_end
    if plan_code and plan_code in PLANS:
        plan = PLANS[plan_code]
        cfg["sahaab_plan_code"] = plan_code
        cfg["sahaab_max_users"] = plan["max_users"]
        cfg["sahaab_max_projects"] = plan["max_projects"]
        cfg["sahaab_plan_limits"] = {
            "enabled_users": plan["max_users"],
            "design_projects": plan["max_projects"],
        }
    site_cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    bench = _bench_bin(settings)
    env = os.environ.copy()
    env["PATH"] = f"{Path(settings.bench_dir).parent / '.local' / 'bin'}:/usr/local/bin:/usr/bin:/bin:" + env.get("PATH", "")
    subprocess.run([bench, "--site", site_name, "clear-cache"], cwd=settings.bench_dir, env=env, check=False)
    return True
