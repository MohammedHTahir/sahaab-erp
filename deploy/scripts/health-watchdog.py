#!/usr/bin/env python3
"""Lightweight 5-minute uptime & resource watchdog for SehaFlow + Sahaab with Resend email alerts."""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

STATE_FILE = Path(os.getenv("WATCHDOG_STATE_FILE", "/var/lib/sahaab-watchdog.json"))
ENDPOINTS = [
    ("sehaflow_web", "https://sehaflow.app/"),
    ("sehaflow_platform", "https://platform.sehaflow.app/health"),
    ("sahaab_web", "https://sahaab.app/"),
    ("sahaab_control_plane", "http://127.0.0.1:8090/health"),
]
DISK_WARN_PCT = float(os.getenv("WATCHDOG_DISK_WARN_PCT", "85"))
RAM_WARN_PCT = float(os.getenv("WATCHDOG_RAM_WARN_PCT", "90"))


def check_url(url: str) -> tuple[bool, str]:
    req = Request(url, headers={"User-Agent": "SahaabWatchdog/1.0"})
    try:
        with urlopen(req, timeout=12) as resp:
            if 200 <= resp.status < 400:
                return True, f"HTTP {resp.status}"
            return False, f"HTTP {resp.status}"
    except HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except (URLError, TimeoutError, OSError) as exc:
        return False, str(exc)[:140]


def check_resources() -> list[str]:
    issues: list[str] = []
    usage = shutil.disk_usage("/")
    disk_pct = (usage.used / usage.total) * 100.0
    if disk_pct >= DISK_WARN_PCT:
        issues.append(f"Disk usage high: {disk_pct:.1f}% (>= {DISK_WARN_PCT:.0f}%)")

    try:
        meminfo = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meminfo[k.strip()] = int(v.strip().split()[0])
        total = meminfo.get("MemTotal", 0)
        avail = meminfo.get("MemAvailable", 0)
        if total > 0:
            ram_pct = ((total - avail) / total) * 100.0
            if ram_pct >= RAM_WARN_PCT:
                issues.append(f"RAM usage high: {ram_pct:.1f}% (>= {RAM_WARN_PCT:.0f}%)")
    except Exception:
        pass
    return issues


def send_alert(subject: str, body_text: str) -> None:
    api_key = (os.getenv("RESEND_API_KEY") or "").strip()
    to_email = (os.getenv("WATCHDOG_ALERT_EMAIL") or os.getenv("SAHAAB_SUPPORT_EMAIL") or "support@sahaab.app").strip()
    from_email = (os.getenv("RESEND_FROM_EMAIL") or "Sahaab Watchdog <noreply@sahaab.app>").strip()
    if not api_key or not to_email:
        print(f"[watchdog] Alert (no RESEND_API_KEY): {subject} | {body_text}")
        return
    payload = json.dumps({
        "from": from_email,
        "to": [to_email],
        "subject": subject,
        "text": body_text,
    }).encode("utf-8")
    req = Request(
        "https://api.resend.com/emails",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "SahaabWatchdog/1.0",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=15) as resp:
            print(f"[watchdog] Sent alert email ({resp.status}): {subject}")
    except Exception as exc:
        print(f"[watchdog] Failed to send Resend alert: {exc}", file=sys.stderr)


def main() -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    failures: list[str] = []
    checks = list(ENDPOINTS)
    # Include CAD worker check automatically if port 8100 was enabled
    if Path("/home/frappe/medflow-bench/apps/sahaab/deploy/docker-compose.cad.yml").exists():
        ok_cad, detail_cad = check_url("http://127.0.0.1:8100/health")
        if ok_cad:
            checks.append(("sahaab_cad_worker", "http://127.0.0.1:8100/health"))

    for name, url in checks:
        ok, detail = check_url(url)
        if not ok:
            failures.append(f"- {name} ({url}): {detail}")

    for res_issue in check_resources():
        failures.append(f"- {res_issue}")

    prev = {}
    if STATE_FILE.exists():
        try:
            prev = json.loads(STATE_FILE.read_text())
        except Exception:
            prev = {}

    was_down = bool(prev.get("down"))
    is_down = bool(failures)

    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({
        "checked_at": now,
        "down": is_down,
        "failures": failures,
    }, indent=2))

    if is_down and not was_down:
        send_alert(
            "[ALERT] SehaFlow / Sahaab production health check failed",
            f"Checked at {now}\n\nDetected issues:\n" + "\n".join(failures),
        )
    elif not is_down and was_down:
        send_alert(
            "[RECOVERED] SehaFlow / Sahaab production services are healthy",
            f"All monitored endpoints and server resources recovered at {now}.",
        )
    else:
        status_str = "DEGRADED" if is_down else "HEALTHY"
        print(f"[watchdog] {now} -> {status_str} ({len(checks)} endpoints checked)")


if __name__ == "__main__":
    main()
