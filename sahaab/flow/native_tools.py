"""Native Frappe Flow @tool wrappers for Sahaab's 20 audited read-only CAD & Interior Studio tools."""

from __future__ import annotations

import json
import frappe
from frappe.flow.lib.tool import ToolContext, tool

from sahaab.flow import tools as studio_tools


def _run_guarded(ctx: ToolContext, fn, **kwargs) -> dict:
    if not isinstance(ctx, ToolContext):
        raise frappe.PermissionError("Invalid Flow context.")
    user = frappe.session.user
    if not user or user == "Guest" or ctx.user != user:
        raise frappe.PermissionError("Flow authentication failed.")
    session = frappe.db.get_value("Flow Session", ctx.session_id, ["owner", "agent"], as_dict=True)
    if not session or session.owner != user:
        raise frappe.PermissionError("Flow session access denied.")
    try:
        res = fn(**kwargs)
        encoded = json.dumps(res, ensure_ascii=False, default=str)
        if len(encoded) > 28000:
            return {"ok": True, "result": json.loads(encoded[:28000] + '..."')} if False else {"ok": True, "summary": encoded[:28000]}
        return {"ok": True, "result": res}
    except frappe.PermissionError:
        return {"ok": False, "error": "permission_denied"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:240]}


@tool(name="sahaab_search_design_projects", description="Search Interior Design Projects (staircases, bespoke furniture, cabinetry, millwork) by title, status, or category.")
def search_design_projects(ctx: ToolContext, query: str = "", status: str = "", category: str = "", limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.search_design_projects, query=query, status=status, category=category, limit=limit)


@tool(name="sahaab_get_design_revision_details", description="Inspect a 3D CAD Design Revision's bounding box dimensions (mm), timber/glass/steel takeoffs, and part count.")
def get_design_revision_details(ctx: ToolContext, revision_name: str) -> dict:
    return _run_guarded(ctx, studio_tools.get_design_revision_details, revision_name=revision_name)


@tool(name="sahaab_search_cad_assets", description="Search imported AutoCAD (.DXF/.DWG), .STEP, .OBJ, .STL, and .GLB models in the CAD Model Asset library.")
def search_cad_assets(ctx: ToolContext, query: str = "", source_format: str = "", limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.search_cad_assets, query=query, source_format=source_format, limit=limit)


@tool(name="sahaab_get_cutlist_summary", description="Return workshop cutlist totals, part breakdown (L x W x T mm), and linked BOM/Quotation for a cutlist or design project.")
def get_cutlist_summary(ctx: ToolContext, cutlist_name: str = "", design_project: str = "") -> dict:
    return _run_guarded(ctx, studio_tools.get_cutlist_summary, cutlist_name=cutlist_name, design_project=design_project)


@tool(name="sahaab_search_materials", description="Search Material Finish Profiles (oak, walnut, tempered glass, steel, brass, marble) with pricing rates and waste factors.")
def search_materials_and_stock(ctx: ToolContext, query: str = "", category: str = "", limit: int = 25) -> dict:
    return _run_guarded(ctx, studio_tools.search_materials_and_stock, query=query, category=category, limit=limit)


@tool(name="sahaab_get_low_stock_materials", description="List workshop inventory stock items at or below a given quantity threshold.")
def get_low_stock_materials(ctx: ToolContext, threshold: float = 10.0, limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.get_low_stock_materials, threshold=threshold, limit=limit)


@tool(name="sahaab_search_clients", description="Search Interior Client Profiles, architect firms, and preferred design styles.")
def search_clients(ctx: ToolContext, query: str = "", limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.search_clients, query=query, limit=limit)


@tool(name="sahaab_search_site_surveys", description="Search laser-measured Site Surveys including floor-to-floor height and stairwell opening dimensions in mm.")
def search_site_surveys(ctx: ToolContext, query: str = "", status: str = "", limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.search_site_surveys, query=query, status=status, limit=limit)


@tool(name="sahaab_get_upcoming_installations", description="List scheduled Site Installations within the next N days.")
def get_upcoming_installations(ctx: ToolContext, days_ahead: int = 14) -> dict:
    return _run_guarded(ctx, studio_tools.get_upcoming_installations, days_ahead=days_ahead)


@tool(name="sahaab_get_open_site_snags", description="List unresolved Site Snag Issues / punchlist defects filtered optionally by severity.")
def get_open_site_snags(ctx: ToolContext, severity: str = "", limit: int = 25) -> dict:
    return _run_guarded(ctx, studio_tools.get_open_site_snags, severity=severity, limit=limit)


@tool(name="sahaab_search_quotations", description="Search client Quotations with grand totals and statuses.")
def search_quotations(ctx: ToolContext, status: str = "", limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.search_quotations, status=status, limit=limit)


@tool(name="sahaab_search_sales_orders", description="Search confirmed client Sales Orders and delivery progress.")
def search_sales_orders(ctx: ToolContext, status: str = "", limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.search_sales_orders, status=status, limit=limit)


@tool(name="sahaab_search_work_orders", description="Search workshop CNC and joinery fabrication Work Orders.")
def search_work_orders(ctx: ToolContext, status: str = "", limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.search_work_orders, status=status, limit=limit)


@tool(name="sahaab_search_purchase_orders", description="Search supplier Purchase Orders for timber, glass, stone, and hardware.")
def search_purchase_orders(ctx: ToolContext, status: str = "", limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.search_purchase_orders, status=status, limit=limit)


@tool(name="sahaab_get_pending_approvals", description="List pending Sahaab Approval Requests awaiting studio manager sign-off.")
def get_pending_approvals(ctx: ToolContext, limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.get_pending_approvals, limit=limit)


@tool(name="sahaab_get_cad_job_status", description="Check recent CadQuery / FreeCAD B-Rep geometry and STEP/DXF conversion jobs.")
def get_cad_job_status(ctx: ToolContext, limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.get_cad_job_status, limit=limit)


@tool(name="sahaab_get_studio_kpis", description="Get high-level studio KPIs across active design projects, 3D revisions, CAD assets, cutlists, installations, open snags, and quotations.")
def get_studio_kpis(ctx: ToolContext) -> dict:
    return _run_guarded(ctx, studio_tools.get_studio_kpis)


@tool(name="sahaab_validate_staircase_geometry", description="Run architectural Blondel's Law (2R + G) comfort and structural compliance check for a staircase given floor height, run, risers, and width in mm.")
def validate_staircase_geometry(ctx: ToolContext, floor_height_mm: float = 3000, horizontal_run_mm: float = 4200, risers: int = 16, width_mm: float = 1050) -> dict:
    return _run_guarded(
        ctx,
        studio_tools.validate_staircase_geometry,
        floor_height_mm=floor_height_mm,
        horizontal_run_mm=horizontal_run_mm,
        risers=risers,
        width_mm=width_mm,
    )


@tool(name="sahaab_estimate_material_takeoff", description="Calculate waste-adjusted material cost and suggested client quote for a given surface area (m²) and Material Finish Profile code.")
def estimate_material_takeoff(ctx: ToolContext, area_sqm: float = 10.0, material_code: str = "MAT-OAK-40", markup_pct: float = 45.0) -> dict:
    return _run_guarded(
        ctx,
        studio_tools.estimate_material_takeoff,
        area_sqm=area_sqm,
        material_code=material_code,
        markup_pct=markup_pct,
    )


@tool(name="sahaab_get_overdue_invoices", description="List overdue client Sales Invoices with outstanding receivable balances.")
def get_overdue_invoices(ctx: ToolContext, limit: int = 20) -> dict:
    return _run_guarded(ctx, studio_tools.get_overdue_invoices, limit=limit)


@tool(name="sahaab_generate_parametric_cad_design", description="Convert a natural-language staircase, table, wardrobe, or acoustic slat request into a validated 3D CAD preset, Blondel check, and direct 3D CAD Studio launch link.")
def generate_parametric_cad_design(ctx: ToolContext, prompt: str) -> dict:
    return _run_guarded(ctx, studio_tools.generate_parametric_cad_design, prompt=prompt)


ALL_NATIVE_TOOLS = [
    search_design_projects,
    get_design_revision_details,
    search_cad_assets,
    get_cutlist_summary,
    search_materials_and_stock,
    get_low_stock_materials,
    search_clients,
    search_site_surveys,
    get_upcoming_installations,
    get_open_site_snags,
    search_quotations,
    search_sales_orders,
    search_work_orders,
    search_purchase_orders,
    get_pending_approvals,
    get_cad_job_status,
    get_studio_kpis,
    validate_staircase_geometry,
    estimate_material_takeoff,
    get_overdue_invoices,
    generate_parametric_cad_design,
]
