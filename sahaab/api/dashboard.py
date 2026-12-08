"""Permission-aware Operations Dashboard KPIs for Sahaab interior & millwork studios."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import today


def _safe_count(doctype: str, filters: dict | None = None) -> int | None:
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return None
    try:
        rows = frappe.get_list(
            doctype,
            filters=filters or {},
            fields=[{"COUNT": "*", "as": "total"}],
            limit_page_length=1,
        )
        return int(rows[0].get("total") or 0) if rows else 0
    except frappe.PermissionError:
        return None


@frappe.whitelist()
def get_dashboard_data() -> dict:
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    cards = [
        {
            "key": "projects",
            "label": _("Active Design Projects"),
            "doctype": "Interior Design Project",
            "value": _safe_count("Interior Design Project", {"status": ["not in", ["Completed", "Cancelled"]]}),
        },
        {
            "key": "revisions",
            "label": _("3D CAD Revisions"),
            "doctype": "Sahaab Design Revision",
            "value": _safe_count("Sahaab Design Revision"),
        },
        {
            "key": "cad_assets",
            "label": _("CAD Model Library"),
            "doctype": "CAD Model Asset",
            "value": _safe_count("CAD Model Asset"),
        },
        {
            "key": "cutlists",
            "label": _("Workshop Cutlists"),
            "doctype": "Cutlist Takeoff Sheet",
            "value": _safe_count("Cutlist Takeoff Sheet"),
        },
        {
            "key": "surveys",
            "label": _("Site Surveys"),
            "doctype": "Site Survey",
            "value": _safe_count("Site Survey"),
        },
        {
            "key": "installations",
            "label": _("Scheduled Installations"),
            "doctype": "Site Installation",
            "value": _safe_count("Site Installation", {"status": ["in", ["Scheduled", "In Progress", "Awaiting Client Sign-Off"]]}),
        },
        {
            "key": "snags",
            "label": _("Open Site Snags"),
            "doctype": "Site Snag Issue",
            "value": _safe_count("Site Snag Issue", {"status": ["in", ["Open", "In Progress"]]}),
        },
        {
            "key": "quotations",
            "label": _("Open Quotations"),
            "doctype": "Quotation",
            "value": _safe_count("Quotation", {"docstatus": ["<", 2], "status": ["in", ["Draft", "Open", "Replied"]]}),
        },
        {
            "key": "work_orders",
            "label": _("Active Work Orders"),
            "doctype": "Work Order",
            "value": _safe_count("Work Order", {"status": ["in", ["Not Started", "In Process"]]}),
        },
        {
            "key": "clients",
            "label": _("Studio Clients & Architects"),
            "doctype": "Interior Client Profile",
            "value": _safe_count("Interior Client Profile"),
        },
        {
            "key": "materials",
            "label": _("Material Finish Profiles"),
            "doctype": "Material Finish Profile",
            "value": _safe_count("Material Finish Profile"),
        },
        {
            "key": "approvals",
            "label": _("Pending Approvals"),
            "doctype": "Sahaab Approval Request",
            "value": _safe_count("Sahaab Approval Request", {"status": "Pending"}),
        },
    ]

    return {
        "cards": cards,
        "user": frappe.utils.get_fullname(frappe.session.user),
        "as_of": today(),
    }
