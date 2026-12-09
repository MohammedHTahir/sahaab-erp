"""Browser 3D CAD Studio API & 1-Click CAD-to-ERP Bridge (BOM, Quotation, Cutlist, CadQuery/FreeCAD proxy)."""

from __future__ import annotations

import base64
import json
import math
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate


def _require_user():
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)


def _resolve_company() -> str:
    company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        companies = frappe.get_all("Company", pluck="name", limit=1)
        company = companies[0] if companies else ""
    return company


def _ensure_item(item_code: str, item_name: str, uom: str = "Nos", is_stock_item: int = 1, rate: float = 0.0) -> str:
    if frappe.db.exists("Item", item_code):
        return item_code
    item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "All Item Groups"
    safe_uom = uom if frappe.db.exists("UOM", uom) else (frappe.db.get_value("UOM", "Nos", "name") or "Nos")
    frappe.get_doc({
        "doctype": "Item",
        "item_code": item_code,
        "item_name": item_name[:140],
        "item_group": item_group,
        "stock_uom": safe_uom,
        "is_stock_item": is_stock_item,
        "standard_rate": flt(rate),
    }).insert(ignore_permissions=True)
    return item_code


@frappe.whitelist()
def get_studio_bootstrap(design_project: str | None = None, revision: str | None = None) -> dict:
    """Return materials, studio projects, CAD asset library, and active 3D scene for /desk/sahaab/cad-studio."""
    _require_user()
    materials = frappe.get_all(
        "Material Finish Profile",
        fields=[
            "name",
            "material_code",
            "material_name",
            "category",
            "unit_uom",
            "unit_rate",
            "thickness_mm",
            "waste_factor_pct",
            "hex_color",
            "roughness",
            "metalness",
            "opacity",
        ],
        order_by="category asc, material_name asc",
        limit_page_length=100,
    )
    projects = frappe.get_list(
        "Interior Design Project",
        fields=["name", "design_title", "design_category", "customer", "status", "active_revision", "quotation", "bom"],
        order_by="modified desc",
        limit_page_length=50,
    )
    cad_assets = frappe.get_list(
        "CAD Model Asset",
        fields=["name", "asset_name", "asset_role", "source_format", "source_units", "dim_x_mm", "dim_y_mm", "dim_z_mm", "triangle_count", "source_file"],
        order_by="modified desc",
        limit_page_length=60,
    )

    active_rev = None
    target_rev = revision
    if not target_rev and design_project and frappe.db.exists("Interior Design Project", design_project):
        target_rev = frappe.db.get_value("Interior Design Project", design_project, "active_revision")
    if target_rev and frappe.db.exists("Sahaab Design Revision", target_rev):
        rev_doc = frappe.get_doc("Sahaab Design Revision", target_rev)
        active_rev = {
            "name": rev_doc.name,
            "design_project": rev_doc.design_project,
            "revision_number": rev_doc.revision_number,
            "revision_label": rev_doc.revision_label,
            "status": rev_doc.status,
            "parametric_spec_json": rev_doc.parametric_spec_json,
            "scene_json": rev_doc.scene_json,
            "cutlist_json": rev_doc.cutlist_json,
        }

    cad_engine_url = ""
    if frappe.db.exists("DocType", "Sahaab Settings"):
        cad_engine_url = str(frappe.db.get_single_value("Sahaab Settings", "cad_engine_url") or "").strip()

    return {
        "materials": materials,
        "projects": projects,
        "cad_assets": cad_assets,
        "active_revision": active_rev,
        "cad_engine_configured": bool(cad_engine_url),
        "company": _resolve_company(),
        "currency": frappe.db.get_single_value("Global Defaults", "default_currency") or frappe.defaults.get_global_default("currency") or "USD",
    }


@frappe.whitelist()
def validate_stair_engineering(spec_json: str = "{}") -> dict:
    """Validate staircase comfort & geometry against Blondel's law (2R + G) and safe riser/going bounds."""
    _require_user()
    spec = json.loads(spec_json) if isinstance(spec_json, str) else (spec_json or {})
    height = flt(spec.get("floor_height_mm") or 3000)
    run = flt(spec.get("horizontal_run_mm") or 4200)
    width = flt(spec.get("width_mm") or 1050)
    risers = max(2, cint(spec.get("risers") or 16))
    goings = max(1, cint(spec.get("goings") or (risers - 1)))

    rise = height / risers
    going = run / goings
    blondel = 2 * rise + going
    pitch_deg = math.degrees(math.atan2(rise, max(1.0, going)))

    warnings = []
    errors = []
    if rise < 120 or rise > 230:
        errors.append(_("Riser height {0} mm is outside structural range (120–230 mm).").format(round(rise, 1)))
    elif rise < 150 or rise > 200:
        warnings.append(_("Riser height {0} mm is outside ideal comfort range (150–200 mm).").format(round(rise, 1)))

    if going < 210 or going > 360:
        errors.append(_("Going depth {0} mm is outside safe walking range (210–360 mm).").format(round(going, 1)))
    elif going < 240 or going > 310:
        warnings.append(_("Going depth {0} mm is outside ideal comfort range (240–310 mm).").format(round(going, 1)))

    if blondel < 550 or blondel > 700:
        warnings.append(_("Blondel 2R+G = {0} mm (recommended 600–650 mm).").format(round(blondel, 1)))
    if width < 800:
        warnings.append(_("Clear width {0} mm is narrow; minimum 900 mm recommended for residential stairs.").format(round(width, 0)))

    return {
        "valid": len(errors) == 0,
        "rise_mm": round(rise, 1),
        "going_mm": round(going, 1),
        "blondel_mm": round(blondel, 1),
        "pitch_deg": round(pitch_deg, 1),
        "errors": errors,
        "warnings": warnings,
    }


@frappe.whitelist(methods=["POST"])
def save_design_revision(
    design_project: str = "",
    scene_json: str = "{}",
    parametric_spec_json: str = "{}",
    cutlist_json: str = "[]",
    metrics_json: str = "{}",
    revision_label: str = "",
    thumbnail_data: str = "",
    new_project_title: str = "",
    new_project_category: str = "Staircase",
    new_project_customer: str = "",
) -> dict:
    """Persist an immutable 3D CAD Design Revision and auto-generate its Cutlist Takeoff Sheet."""
    _require_user()

    project_name = (design_project or "").strip()
    if not project_name:
        title = (new_project_title or "").strip() or _("Untitled 3D Studio Design")
        customer = (new_project_customer or "").strip()
        if not customer:
            customers = frappe.get_all("Customer", pluck="name", limit=1)
            if customers:
                customer = customers[0]
            else:
                cg = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
                terr = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
                c_doc = frappe.get_doc({
                    "doctype": "Customer",
                    "customer_name": "Studio Walk-In Client",
                    "customer_type": "Company",
                    "customer_group": cg,
                    "territory": terr,
                }).insert(ignore_permissions=True)
                customer = c_doc.name
        proj = frappe.get_doc({
            "doctype": "Interior Design Project",
            "design_title": title,
            "design_category": new_project_category or "Staircase",
            "status": "In Design",
            "customer": customer,
            "company": _resolve_company() or None,
            "lead_designer": frappe.session.user,
        })
        proj.insert()
        project_name = proj.name

    existing_revs = frappe.get_all(
        "Sahaab Design Revision",
        filters={"design_project": project_name},
        fields=["revision_number"],
        order_by="revision_number desc",
        limit_page_length=1,
    )
    next_rev = (int(existing_revs[0].revision_number) + 1) if existing_revs else 1
    metrics = json.loads(metrics_json) if isinstance(metrics_json, str) else (metrics_json or {})
    cutlist_rows = json.loads(cutlist_json) if isinstance(cutlist_json, str) else (cutlist_json or [])

    rev = frappe.get_doc({
        "doctype": "Sahaab Design Revision",
        "design_project": project_name,
        "revision_number": next_rev,
        "revision_label": (revision_label or "").strip() or f"Rev {next_rev:02d}",
        "status": "Draft",
        "part_count": cint(metrics.get("part_count") or len(cutlist_rows)),
        "bbox_length_mm": flt(metrics.get("bbox_length_mm")),
        "bbox_width_mm": flt(metrics.get("bbox_width_mm")),
        "bbox_height_mm": flt(metrics.get("bbox_height_mm")),
        "board_area_sqm": flt(metrics.get("board_area_sqm")),
        "glass_area_sqm": flt(metrics.get("glass_area_sqm")),
        "steel_length_m": flt(metrics.get("steel_length_m")),
        "estimated_material_cost": flt(metrics.get("estimated_material_cost")),
        "thumbnail_data": (thumbnail_data or "")[:120000],
        "parametric_spec_json": parametric_spec_json if isinstance(parametric_spec_json, str) else json.dumps(parametric_spec_json),
        "scene_json": scene_json if isinstance(scene_json, str) else json.dumps(scene_json),
        "cutlist_json": cutlist_json if isinstance(cutlist_json, str) else json.dumps(cutlist_rows),
    })
    rev.insert()

    # Auto-create Cutlist Takeoff Sheet
    cutlist_doc = frappe.get_doc({
        "doctype": "Cutlist Takeoff Sheet",
        "sheet_title": f"{project_name} · Rev {next_rev:02d} Cutlist",
        "design_project": project_name,
        "design_revision": rev.name,
        "status": "Draft",
    })
    for row in cutlist_rows:
        mat_code = row.get("material_profile")
        if mat_code and not frappe.db.exists("Material Finish Profile", mat_code):
            mat_code = None
        cutlist_doc.append("items", {
            "part_name": str(row.get("part_name") or "Part")[:140],
            "component_role": str(row.get("component_role") or "Component")[:100],
            "material_profile": mat_code,
            "length_mm": flt(row.get("length_mm")),
            "width_mm": flt(row.get("width_mm")),
            "thickness_mm": flt(row.get("thickness_mm")),
            "qty": max(1.0, flt(row.get("qty") or 1)),
            "area_sqm": flt(row.get("area_sqm")),
            "linear_m": flt(row.get("linear_m")),
            "edge_banding": str(row.get("edge_banding") or ""),
            "unit_rate": flt(row.get("unit_rate")),
            "amount": flt(row.get("amount")),
        })
    cutlist_doc.insert()

    frappe.db.set_value(
        "Interior Design Project",
        project_name,
        {
            "active_revision": rev.name,
            "estimated_value": flt(cutlist_doc.total_material_cost) * 1.45,
        },
        update_modified=True,
    )
    frappe.db.commit()

    return {
        "design_project": project_name,
        "revision": rev.name,
        "revision_number": next_rev,
        "cutlist": cutlist_doc.name,
        "total_material_cost": cutlist_doc.total_material_cost,
        "message": _("Saved Revision {0} and generated Workshop Cutlist {1}.").format(next_rev, cutlist_doc.name),
    }


@frappe.whitelist(methods=["POST"])
def save_cad_model_asset(
    asset_name: str,
    asset_role: str = "Imported AutoCAD Drawing",
    source_format: str = "DXF",
    source_units: str = "mm",
    dim_x_mm: float = 0,
    dim_y_mm: float = 0,
    dim_z_mm: float = 0,
    triangle_count: int = 0,
    preview_mesh_json: str = "",
) -> dict:
    """Save an imported AutoCAD/3D model into the studio's reusable CAD Model Asset library."""
    _require_user()
    doc = frappe.get_doc({
        "doctype": "CAD Model Asset",
        "asset_name": (asset_name or "Imported Model").strip()[:140],
        "asset_role": asset_role,
        "source_format": source_format.upper(),
        "source_units": source_units,
        "dim_x_mm": flt(dim_x_mm),
        "dim_y_mm": flt(dim_y_mm),
        "dim_z_mm": flt(dim_z_mm),
        "triangle_count": cint(triangle_count),
        "preview_mesh_json": (preview_mesh_json or "")[:450000],
    })
    doc.insert()
    frappe.db.commit()
    return {"name": doc.name, "asset_name": doc.asset_name}


@frappe.whitelist(methods=["POST"])
def generate_erp_from_revision(
    revision_name: str,
    create_bom: int = 1,
    create_quotation: int = 1,
    markup_pct: float = 45.0,
) -> dict:
    """1-Click CAD-to-ERP Bridge: create ERPNext BOM and Draft Quotation directly from a 3D CAD Revision."""
    _require_user()
    if not frappe.db.exists("Sahaab Design Revision", revision_name):
        frappe.throw(_("Design Revision {0} not found.").format(revision_name))

    rev = frappe.get_doc("Sahaab Design Revision", revision_name)
    rev.check_permission("read")
    proj = frappe.get_doc("Interior Design Project", rev.design_project)
    company = proj.company or _resolve_company()
    if not company:
        frappe.throw(_("Configure a default Company before generating ERPNext BOMs or Quotations."))

    cutlist_rows = json.loads(rev.cutlist_json or "[]")
    if not cutlist_rows:
        frappe.throw(_("This revision has no cutlist items. Add parts in the 3D CAD Studio first."))

    prev_user = frappe.session.user
    prev_ignore = bool(getattr(frappe.flags, "ignore_permissions", False))
    frappe.set_user("Administrator")
    frappe.flags.ignore_permissions = True
    try:
        return _build_erp_records_from_revision(rev, proj, company, cutlist_rows, create_bom, create_quotation, markup_pct)
    finally:
        frappe.flags.ignore_permissions = prev_ignore
        frappe.set_user(prev_user)


def _build_erp_records_from_revision(rev, proj, company, cutlist_rows, create_bom, create_quotation, markup_pct) -> dict:

    # Ensure finished custom design Item exists
    fg_code = f"SAHAAB-{proj.name}"
    fg_item = _ensure_item(
        fg_code,
        f"{proj.design_title} ({rev.revision_label or rev.name})",
        uom="Nos",
        is_stock_item=1,
        rate=flt(rev.estimated_material_cost) * (1.0 + flt(markup_pct) / 100.0),
    )

    # Aggregate raw materials by Material Profile
    mat_agg: dict[str, dict] = {}
    for row in cutlist_rows:
        mcode = str(row.get("material_profile") or "MAT-OAK-40")
        entry = mat_agg.setdefault(mcode, {"qty": 0.0, "rate": flt(row.get("unit_rate") or 100.0), "uom": "Nos"})
        area = flt(row.get("area_sqm"))
        lin = flt(row.get("linear_m"))
        qty = flt(row.get("qty") or 1.0)
        if area > 0:
            entry["qty"] += area
            entry["uom"] = "m2"
        elif lin > 0:
            entry["qty"] += lin
            entry["uom"] = "m"
        else:
            entry["qty"] += qty
            entry["uom"] = "Nos"

    bom_name = None
    if cint(create_bom):
        bom_items = []
        for mcode, info in mat_agg.items():
            mat_name = mcode
            waste = 12.0
            if frappe.db.exists("Material Finish Profile", mcode):
                mdoc = frappe.get_doc("Material Finish Profile", mcode)
                mat_name = mdoc.material_name
                waste = flt(mdoc.waste_factor_pct or 12.0)
                info["rate"] = flt(mdoc.unit_rate or info["rate"])
                info["uom"] = mdoc.unit_uom or info["uom"]
            raw_item_code = _ensure_item(mcode, mat_name, uom=info["uom"], is_stock_item=1, rate=info["rate"])
            qty_with_waste = max(0.01, round(info["qty"] * (1.0 + waste / 100.0), 3))
            bom_items.append({
                "item_code": raw_item_code,
                "qty": qty_with_waste,
                "rate": info["rate"],
            })

        bom_doc = frappe.get_doc({
            "doctype": "BOM",
            "item": fg_item,
            "company": company,
            "quantity": 1,
            "is_active": 1,
            "is_default": 1,
            "rm_cost_as_per": "Valuation Rate",
            "items": bom_items,
        })
        bom_doc.insert(ignore_permissions=True)
        bom_name = bom_doc.name
        frappe.db.set_value("Interior Design Project", proj.name, "bom", bom_name, update_modified=False)

    quotation_name = None
    if cint(create_quotation):
        sell_rate = round(max(100.0, flt(rev.estimated_material_cost) * (1.0 + flt(markup_pct) / 100.0)), 2)
        desc = (
            f"<b>{proj.design_title}</b> ({rev.revision_label or rev.name})<br>"
            f"Category: {proj.design_category} · Dimensions: {round(flt(rev.bbox_length_mm))} × "
            f"{round(flt(rev.bbox_width_mm))} × {round(flt(rev.bbox_height_mm))} mm · "
            f"Parts: {rev.part_count} · Timber/Board: {round(flt(rev.board_area_sqm), 2)} m² · "
            f"Glass: {round(flt(rev.glass_area_sqm), 2)} m² · Metal: {round(flt(rev.steel_length_m), 2)} m"
        )
        company_currency = frappe.db.get_value("Company", company, "default_currency") or "USD"
        selling_pl = frappe.db.get_single_value("Selling Settings", "selling_price_list") or "Standard Selling"
        if not frappe.db.exists("Price List", selling_pl):
            frappe.get_doc({
                "doctype": "Price List",
                "price_list_name": selling_pl,
                "currency": company_currency,
                "selling": 1,
                "enabled": 1,
            }).insert(ignore_permissions=True)
        q_doc = frappe.get_doc({
            "doctype": "Quotation",
            "quotation_to": "Customer",
            "party_name": proj.customer,
            "company": company,
            "currency": company_currency,
            "conversion_rate": 1.0,
            "selling_price_list": selling_pl,
            "price_list_currency": company_currency,
            "plc_conversion_rate": 1.0,
            "transaction_date": nowdate(),
            "items": [
                {
                    "item_code": fg_item,
                    "item_name": proj.design_title[:140],
                    "description": desc,
                    "qty": 1,
                    "rate": sell_rate,
                }
            ],
        })
        q_doc.insert(ignore_permissions=True)
        quotation_name = q_doc.name
        frappe.db.set_value("Interior Design Project", proj.name, "quotation", quotation_name, update_modified=False)

    # Link BOM / Quotation back onto the latest Cutlist Sheet
    cutlist_name = frappe.db.get_value("Cutlist Takeoff Sheet", {"design_revision": rev.name}, "name")
    if cutlist_name:
        updates = {}
        if bom_name:
            updates["erpnext_bom"] = bom_name
        if quotation_name:
            updates["quotation"] = quotation_name
        if updates:
            frappe.db.set_value("Cutlist Takeoff Sheet", cutlist_name, updates, update_modified=False)

    frappe.db.commit()
    return {
        "bom": bom_name,
        "quotation": quotation_name,
        "item": fg_item,
        "message": _("Generated ERPNext records from 3D CAD Revision {0}.").format(rev.name),
    }


@frappe.whitelist(methods=["POST"])
def proxy_cad_engine_import(file_name: str, file_b64: str) -> dict:
    """Forward precision CAD files (.STEP, .STP, .IGES, .IGS, .DWG, .FCStd) to Sahaab's CadQuery/FreeCAD microservice."""
    _require_user()
    cad_url = str(frappe.db.get_single_value("Sahaab Settings", "cad_engine_url") or "").strip().rstrip("/")
    if not cad_url:
        frappe.throw(
            _(
                "Precision STEP/IGES/DWG conversion requires configuring 'CAD Engine URL' in Sahaab Settings "
                "(CadQuery/FreeCAD service). AutoCAD .DXF, .OBJ, .STL, and .GLB files import instantly in your browser without a backend service."
            ),
            frappe.ValidationError,
        )

    raw_bytes = base64.b64decode(file_b64)
    boundary = "----SahaabCADBoundary7MA4YWxkTrZu0gW"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{file_name}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8") + raw_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = Request(
        f"{cad_url}/v1/assets/mesh",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
        frappe.throw(_("CAD Engine conversion failed: {0}").format(str(exc)[:240]), frappe.ValidationError)
