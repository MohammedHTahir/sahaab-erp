"""20 Audited Read-Only Studio AI Tools for Sahaab Interior Design, CAD, Workshop & Site Ops."""

from __future__ import annotations

import json
import math

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate, add_days


def _audit(tool_name: str, args: dict, count: int) -> None:
    try:
        if frappe.db.exists("DocType", "Sahaab Flow Tool Audit"):
            frappe.get_doc({
                "doctype": "Sahaab Flow Tool Audit",
                "tool_name": tool_name,
                "user": frappe.session.user or "Guest",
                "args_json": json.dumps(args, default=str)[:4000],
                "result_count": cint(count),
            }).insert(ignore_permissions=True)
    except Exception:
        pass


def _guard_user():
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)


@frappe.whitelist()
def search_design_projects(query: str = "", status: str = "", category: str = "", limit: int = 20) -> dict:
    """Search Interior Design Projects by title, status, or design category."""
    _guard_user()
    filters = {}
    if status:
        filters["status"] = status
    if category:
        filters["design_category"] = category
    or_filters = None
    if query:
        like = f"%{query}%"
        or_filters = [["design_title", "like", like], ["name", "like", like], ["customer", "like", like]]
    rows = frappe.get_list(
        "Interior Design Project",
        filters=filters,
        or_filters=or_filters,
        fields=["name", "design_title", "design_category", "status", "customer", "estimated_value", "target_install_date", "active_revision"],
        order_by="modified desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("search_design_projects", {"query": query, "status": status, "category": category}, len(rows))
    return {"projects": rows, "count": len(rows)}


@frappe.whitelist()
def get_design_revision_details(revision_name: str) -> dict:
    """Inspect a 3D CAD Design Revision's dimensions, timber/glass/steel metrics, and part count."""
    _guard_user()
    if not frappe.db.exists("Sahaab Design Revision", revision_name):
        return {"found": False, "error": _("Revision not found")}
    doc = frappe.get_doc("Sahaab Design Revision", revision_name)
    doc.check_permission("read")
    data = {
        "found": True,
        "name": doc.name,
        "design_project": doc.design_project,
        "revision_number": doc.revision_number,
        "revision_label": doc.revision_label,
        "status": doc.status,
        "part_count": doc.part_count,
        "bbox_mm": [doc.bbox_length_mm, doc.bbox_width_mm, doc.bbox_height_mm],
        "board_area_sqm": doc.board_area_sqm,
        "glass_area_sqm": doc.glass_area_sqm,
        "steel_length_m": doc.steel_length_m,
        "estimated_material_cost": doc.estimated_material_cost,
    }
    _audit("get_design_revision_details", {"revision_name": revision_name}, 1)
    return data


@frappe.whitelist()
def search_cad_assets(query: str = "", source_format: str = "", limit: int = 20) -> dict:
    """Search imported AutoCAD (.DXF/.DWG), .STEP, .OBJ, .STL, and .GLB models in the CAD Asset Library."""
    _guard_user()
    filters = {"source_format": source_format.upper()} if source_format else {}
    or_filters = [["asset_name", "like", f"%{query}%"], ["asset_role", "like", f"%{query}%"]] if query else None
    rows = frappe.get_list(
        "CAD Model Asset",
        filters=filters,
        or_filters=or_filters,
        fields=["name", "asset_name", "asset_role", "source_format", "source_units", "dim_x_mm", "dim_y_mm", "dim_z_mm"],
        order_by="modified desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("search_cad_assets", {"query": query, "source_format": source_format}, len(rows))
    return {"assets": rows, "count": len(rows)}


@frappe.whitelist()
def get_cutlist_summary(cutlist_name: str = "", design_project: str = "") -> dict:
    """Return workshop cutlist totals, part breakdown, and linked BOM/Quotation."""
    _guard_user()
    target = cutlist_name
    if not target and design_project:
        target = frappe.db.get_value("Cutlist Takeoff Sheet", {"design_project": design_project}, "name", order_by="modified desc")
    if not target or not frappe.db.exists("Cutlist Takeoff Sheet", target):
        return {"found": False, "error": _("Cutlist sheet not found")}
    doc = frappe.get_doc("Cutlist Takeoff Sheet", target)
    doc.check_permission("read")
    items = [
        {
            "part_name": i.part_name,
            "material_profile": i.material_profile,
            "dims_mm": f"{int(flt(i.length_mm))}x{int(flt(i.width_mm))}x{int(flt(i.thickness_mm))}",
            "qty": i.qty,
            "amount": i.amount,
        }
        for i in (doc.items or [])[:40]
    ]
    _audit("get_cutlist_summary", {"cutlist_name": target}, len(items))
    return {
        "found": True,
        "name": doc.name,
        "sheet_title": doc.sheet_title,
        "status": doc.status,
        "total_parts": doc.total_parts,
        "total_board_sqm": doc.total_board_sqm,
        "total_material_cost": doc.total_material_cost,
        "erpnext_bom": doc.erpnext_bom,
        "quotation": doc.quotation,
        "items": items,
    }


@frappe.whitelist()
def search_materials_and_stock(query: str = "", category: str = "", limit: int = 25) -> dict:
    """Search timber, glass, stone, steel, and hardware Material Finish Profiles with rates and waste factors."""
    _guard_user()
    filters = {"category": category} if category else {}
    or_filters = [["material_name", "like", f"%{query}%"], ["material_code", "like", f"%{query}%"]] if query else None
    rows = frappe.get_list(
        "Material Finish Profile",
        filters=filters,
        or_filters=or_filters,
        fields=["name", "material_code", "material_name", "category", "unit_uom", "unit_rate", "thickness_mm", "waste_factor_pct"],
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("search_materials_and_stock", {"query": query, "category": category}, len(rows))
    return {"materials": rows, "count": len(rows)}


@frappe.whitelist()
def get_low_stock_materials(threshold: float = 10.0, limit: int = 20) -> dict:
    """List workshop stock items whose actual quantity is at or below threshold."""
    _guard_user()
    rows = frappe.get_list(
        "Bin",
        filters={"actual_qty": ["<=", flt(threshold)]},
        fields=["item_code", "warehouse", "actual_qty", "projected_qty", "reserved_qty"],
        order_by="actual_qty asc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("get_low_stock_materials", {"threshold": threshold}, len(rows))
    return {"low_stock": rows, "count": len(rows)}


@frappe.whitelist()
def search_clients(query: str = "", limit: int = 20) -> dict:
    """Search Interior Client Profiles and linked ERPNext Customers."""
    _guard_user()
    or_filters = [["client_name", "like", f"%{query}%"], ["architect_firm", "like", f"%{query}%"]] if query else None
    rows = frappe.get_list(
        "Interior Client Profile",
        or_filters=or_filters,
        fields=["name", "client_name", "client_segment", "architect_firm", "preferred_style", "budget_tier", "customer"],
        order_by="modified desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("search_clients", {"query": query}, len(rows))
    return {"clients": rows, "count": len(rows)}


@frappe.whitelist()
def search_site_surveys(query: str = "", status: str = "", limit: int = 20) -> dict:
    """Search laser-measured Site Surveys and room dimensions."""
    _guard_user()
    filters = {"status": status} if status else {}
    or_filters = [["survey_title", "like", f"%{query}%"], ["site_address", "like", f"%{query}%"]] if query else None
    rows = frappe.get_list(
        "Site Survey",
        filters=filters,
        or_filters=or_filters,
        fields=["name", "survey_title", "status", "survey_date", "floor_to_floor_mm", "opening_length_mm", "opening_width_mm", "customer"],
        order_by="survey_date desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("search_site_surveys", {"query": query, "status": status}, len(rows))
    return {"surveys": rows, "count": len(rows)}


@frappe.whitelist()
def get_upcoming_installations(days_ahead: int = 14) -> dict:
    """List scheduled Site Installations within the next N days."""
    _guard_user()
    end_date = add_days(nowdate(), max(1, cint(days_ahead)))
    rows = frappe.get_list(
        "Site Installation",
        filters={"scheduled_date": ["between", [nowdate(), end_date]], "status": ["not in", ["Handed Over", "Cancelled"]]},
        fields=["name", "installation_title", "design_project", "customer", "status", "scheduled_date", "site_supervisor"],
        order_by="scheduled_date asc",
        limit_page_length=30,
    )
    _audit("get_upcoming_installations", {"days_ahead": days_ahead}, len(rows))
    return {"installations": rows, "count": len(rows)}


@frappe.whitelist()
def get_open_site_snags(severity: str = "", limit: int = 25) -> dict:
    """List unresolved Site Snag Issues / punchlist items."""
    _guard_user()
    filters = {"status": ["not in", ["Closed", "Resolved"]]}
    if severity:
        filters["severity"] = severity
    rows = frappe.get_list(
        "Site Snag Issue",
        filters=filters,
        fields=["name", "snag_title", "site_installation", "design_project", "severity", "status", "due_date"],
        order_by="modified desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("get_open_site_snags", {"severity": severity}, len(rows))
    return {"snags": rows, "count": len(rows)}


@frappe.whitelist()
def search_quotations(status: str = "", limit: int = 20) -> dict:
    """List client Quotations with grand totals and status."""
    _guard_user()
    filters = {"status": status} if status else {}
    rows = frappe.get_list(
        "Quotation",
        filters=filters,
        fields=["name", "party_name", "status", "transaction_date", "grand_total", "currency"],
        order_by="modified desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("search_quotations", {"status": status}, len(rows))
    return {"quotations": rows, "count": len(rows)}


@frappe.whitelist()
def search_sales_orders(status: str = "", limit: int = 20) -> dict:
    """List confirmed client Sales Orders."""
    _guard_user()
    filters = {"status": status} if status else {}
    rows = frappe.get_list(
        "Sales Order",
        filters=filters,
        fields=["name", "customer", "status", "delivery_date", "grand_total", "per_delivered"],
        order_by="modified desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("search_sales_orders", {"status": status}, len(rows))
    return {"sales_orders": rows, "count": len(rows)}


@frappe.whitelist()
def search_work_orders(status: str = "", limit: int = 20) -> dict:
    """List workshop fabrication Work Orders (CNC, joinery, metalwork)."""
    _guard_user()
    filters = {"status": status} if status else {}
    rows = frappe.get_list(
        "Work Order",
        filters=filters,
        fields=["name", "production_item", "status", "qty", "produced_qty", "planned_start_date"],
        order_by="modified desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("search_work_orders", {"status": status}, len(rows))
    return {"work_orders": rows, "count": len(rows)}


@frappe.whitelist()
def search_purchase_orders(status: str = "", limit: int = 20) -> dict:
    """List supplier Purchase Orders for timber slabs, tempered glass, and architectural hardware."""
    _guard_user()
    filters = {"status": status} if status else {}
    rows = frappe.get_list(
        "Purchase Order",
        filters=filters,
        fields=["name", "supplier", "status", "schedule_date", "grand_total", "per_received"],
        order_by="modified desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("search_purchase_orders", {"status": status}, len(rows))
    return {"purchase_orders": rows, "count": len(rows)}


@frappe.whitelist()
def get_pending_approvals(limit: int = 20) -> dict:
    """List pending Sahaab Approval Requests awaiting sign-off."""
    _guard_user()
    rows = frappe.get_list(
        "Sahaab Approval Request",
        filters={"status": "Pending"},
        fields=["name", "reference_doctype", "reference_name", "requested_by", "approver_role", "amount", "creation"],
        order_by="creation desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("get_pending_approvals", {}, len(rows))
    return {"approvals": rows, "count": len(rows)}


@frappe.whitelist()
def get_cad_job_status(limit: int = 20) -> dict:
    """List recent CadQuery / FreeCAD B-Rep geometry & STEP/DXF export jobs."""
    _guard_user()
    rows = frappe.get_list(
        "Sahaab CAD Job",
        fields=["name", "design_project", "job_type", "engine", "status", "duration_ms", "error_message"],
        order_by="modified desc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("get_cad_job_status", {}, len(rows))
    return {"cad_jobs": rows, "count": len(rows)}


@frappe.whitelist()
def get_studio_kpis() -> dict:
    """Return high-level studio KPIs across CAD projects, cutlists, installations, snags, and open quotations."""
    _guard_user()
    data = {
        "active_projects": frappe.db.count("Interior Design Project", {"status": ["not in", ["Handed Over", "Cancelled"]]}),
        "design_revisions": frappe.db.count("Sahaab Design Revision"),
        "cad_assets": frappe.db.count("CAD Model Asset"),
        "cutlists": frappe.db.count("Cutlist Takeoff Sheet"),
        "scheduled_installations": frappe.db.count("Site Installation", {"status": ["in", ["Scheduled", "In Progress"]]}),
        "open_snags": frappe.db.count("Site Snag Issue", {"status": ["not in", ["Resolved", "Closed"]]}),
        "open_quotations": frappe.db.count("Quotation", {"status": "Open"}),
    }
    _audit("get_studio_kpis", {}, 1)
    return data


@frappe.whitelist()
def validate_staircase_geometry(floor_height_mm: float = 3000, horizontal_run_mm: float = 4200, risers: int = 16, width_mm: float = 1050) -> dict:
    """Run architectural Blondel's Law (2R + G) comfort & structural compliance check for a staircase."""
    _guard_user()
    from sahaab.api.cad_studio import validate_stair_engineering

    res = validate_stair_engineering(json.dumps({
        "floor_height_mm": flt(floor_height_mm),
        "horizontal_run_mm": flt(horizontal_run_mm),
        "risers": cint(risers),
        "width_mm": flt(width_mm),
    }))
    _audit("validate_staircase_geometry", {"floor_height_mm": floor_height_mm, "risers": risers}, 1)
    return res


@frappe.whitelist()
def estimate_material_takeoff(area_sqm: float = 10.0, material_code: str = "MAT-OAK-40", markup_pct: float = 45.0) -> dict:
    """Quickly calculate waste-adjusted material cost and client selling estimate for timber, glass, or stone."""
    _guard_user()
    rate = 240.0
    waste = 12.0
    mat_name = material_code
    if frappe.db.exists("Material Finish Profile", material_code):
        m = frappe.get_doc("Material Finish Profile", material_code)
        rate = flt(m.unit_rate or rate)
        waste = flt(m.waste_factor_pct or waste)
        mat_name = m.material_name
    gross_qty = round(flt(area_sqm) * (1.0 + waste / 100.0), 3)
    mat_cost = round(gross_qty * rate, 2)
    sell_est = round(mat_cost * (1.0 + flt(markup_pct) / 100.0), 2)
    _audit("estimate_material_takeoff", {"area_sqm": area_sqm, "material_code": material_code}, 1)
    return {
        "material": mat_name,
        "net_qty": flt(area_sqm),
        "waste_factor_pct": waste,
        "gross_qty_with_waste": gross_qty,
        "unit_rate": rate,
        "estimated_material_cost": mat_cost,
        "suggested_client_quote": sell_est,
    }


@frappe.whitelist()
def get_overdue_invoices(limit: int = 20) -> dict:
    """List overdue client Sales Invoices with outstanding balances."""
    _guard_user()
    rows = frappe.get_list(
        "Sales Invoice",
        filters={"docstatus": 1, "outstanding_amount": [">", 0], "due_date": ["<", nowdate()]},
        fields=["name", "customer", "due_date", "grand_total", "outstanding_amount", "currency"],
        order_by="due_date asc",
        limit_page_length=min(50, max(1, cint(limit))),
    )
    _audit("get_overdue_invoices", {}, len(rows))
    return {"overdue_invoices": rows, "count": len(rows)}


def generate_parametric_cad_design(prompt: str) -> dict:
    """Generate a validated 3D parametric staircase/furniture/wardrobe spec & Studio launch link from natural language."""
    from sahaab.api.prompt_cad import parse_prompt_to_cad_spec

    return parse_prompt_to_cad_spec(prompt, use_llm=False)
