"""Permission-aware Operations Dashboard KPIs & Workspace Data for Sahaab studios."""

from __future__ import annotations

import json
import frappe
from frappe import _
from frappe.utils import flt, today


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


def _safe_list(doctype: str, fields: list[str], filters: dict | None = None, order_by: str = "modified desc", limit: int = 12) -> list[dict]:
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return []
    try:
        return frappe.get_list(
            doctype,
            filters=filters or {},
            fields=fields,
            order_by=order_by,
            limit_page_length=limit,
        )
    except Exception:
        return []


@frappe.whitelist()
def get_dashboard_data() -> dict:
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    active_projects_count = _safe_count("Interior Design Project", {"status": ["not in", ["Completed", "Cancelled"]]})
    total_projects_count = _safe_count("Interior Design Project")
    in_design_count = _safe_count("Interior Design Project", {"status": ["in", ["Draft", "In Design", "Client Review"]]})
    in_shop_count = _safe_count("Interior Design Project", {"status": ["in", ["Approved", "In Fabrication"]]})
    in_install_count = _safe_count("Interior Design Project", {"status": ["in", ["Installed", "Completed"]]})
    open_quotes_count = _safe_count("Quotation", {"docstatus": ["<", 2], "status": ["in", ["Draft", "Open", "Replied"]]})
    active_wo_count = _safe_count("Work Order", {"status": ["in", ["Not Started", "In Process"]]})

    cards = [
        {
            "key": "projects",
            "label": _("Active Design Projects"),
            "doctype": "Interior Design Project",
            "value": active_projects_count,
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
            "value": open_quotes_count,
        },
        {
            "key": "work_orders",
            "label": _("Active Work Orders"),
            "doctype": "Work Order",
            "value": active_wo_count,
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

    projects = _safe_list(
        "Interior Design Project",
        fields=[
            "name",
            "design_title",
            "design_category",
            "customer",
            "status",
            "target_delivery_date",
            "estimated_value",
            "active_revision",
            "design_brief",
        ],
        filters={"status": ["!=", "Cancelled"]},
        limit=16,
    )

    rev_names = [p.get("active_revision") for p in projects if p.get("active_revision")]
    rev_map = {}
    if rev_names and frappe.has_permission("Sahaab Design Revision", "read"):
        revs = _safe_list(
            "Sahaab Design Revision",
            fields=["name", "part_count", "bbox_height_mm", "bbox_length_mm", "bbox_width_mm", "parametric_spec_json"],
            filters={"name": ["in", rev_names]},
            limit=len(rev_names),
        )
        for rv in revs:
            spec = {}
            try:
                if rv.get("parametric_spec_json"):
                    spec = json.loads(rv["parametric_spec_json"])
            except Exception:
                spec = {}
            rv["spec"] = spec
            rev_map[rv["name"]] = rv

    for p in projects:
        rv = rev_map.get(p.get("active_revision")) or {}
        p["revision_info"] = {
            "part_count": rv.get("part_count"),
            "bbox_height_mm": rv.get("bbox_height_mm"),
            "bbox_length_mm": rv.get("bbox_length_mm"),
            "bbox_width_mm": rv.get("bbox_width_mm"),
            "preset": (rv.get("spec") or {}).get("preset"),
            "risers": (rv.get("spec") or {}).get("risers"),
            "tread_material": (rv.get("spec") or {}).get("tread_material") or (rv.get("spec") or {}).get("top_material"),
        }

    open_estimates_value = sum(flt(p.get("estimated_value")) for p in projects)
    open_quotes = _safe_list(
        "Quotation",
        fields=["name", "grand_total", "status"],
        filters={"docstatus": ["<", 2], "status": ["in", ["Draft", "Open", "Replied"]]},
        limit=30,
    )
    if open_quotes:
        quotes_sum = sum(flt(q.get("grand_total")) for q in open_quotes)
        if quotes_sum > 0:
            open_estimates_value = quotes_sum

    work_orders = _safe_list(
        "Work Order",
        fields=["name", "production_item", "status", "qty", "produced_qty", "planned_start_date"],
        filters={"status": ["in", ["Not Started", "In Process"]]},
        limit=6,
    )

    materials = _safe_list(
        "Material Finish Profile",
        fields=["name", "material_name", "material_code", "category", "unit_uom", "hex_color", "unit_rate"],
        limit=8,
    )

    company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company") or "Sahaab Stair Studio"
    currency = frappe.db.get_single_value("Global Defaults", "default_currency") or "USD"
    roles = frappe.get_roles(frappe.session.user) or []
    user_role = (
        _("Administrator")
        if "System Manager" in roles
        else (_("Studio Manager") if "Sahaab Studio Manager" in roles else _("Studio Member"))
    )

    return {
        "cards": cards,
        "summary": {
            "active_projects": active_projects_count or 0,
            "total_projects": total_projects_count or 0,
            "in_design": in_design_count or 0,
            "in_shop": in_shop_count or 0,
            "in_installation": in_install_count or 0,
            "open_estimates_value": open_estimates_value,
            "open_quotes_count": open_quotes_count or 0,
            "fabrication_count": (active_wo_count or 0) or (in_shop_count or 0),
            "material_count": len(materials),
        },
        "projects": projects,
        "work_orders": work_orders,
        "materials": materials,
        "company": company,
        "currency": currency,
        "user": frappe.utils.get_fullname(frappe.session.user),
        "user_role": user_role,
        "as_of": today(),
    }
