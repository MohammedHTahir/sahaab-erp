"""Keep Sahaab Desk cleanly branded and route default home to /desk/sahaab/overview."""

from __future__ import annotations

import frappe


def extend_bootinfo(bootinfo):
    sahaab_app = {
        "name": "sahaab",
        "title": "Sahaab",
        "logo": "/assets/sahaab/images/sahaab-mark.svg",
        "route": "/desk/sahaab/overview",
    }
    bootinfo["apps_data"] = {
        "apps": [sahaab_app],
        "is_desk_apps": 1,
        "default_path": "/desk/sahaab/overview",
    }
    bootinfo["home_shell"] = "Sahaab"
    if not frappe.is_setup_complete():
        bootinfo["setup_wizard_url"] = "/setup"
        bootinfo["setup_complete"] = False
    else:
        bootinfo["home_page"] = "overview"
        bootinfo["setup_complete"] = True
