"""Guided CSV Import API for Studio Clients, Material Finish Profiles, and CAD Assets."""

from __future__ import annotations

import csv
import io

import frappe
from frappe import _
from frappe.utils import flt


TEMPLATES = {
    "materials": {
        "label": "Material Finish Profiles",
        "columns": ["material_code", "material_name", "category", "unit_uom", "unit_rate", "thickness_mm", "waste_factor_pct", "hex_color"],
        "sample": [
            ["MAT-ASH-40", "Natural European Ash 40mm", "Timber & Veneer", "m2", "220", "40", "12", "#c8a97e"],
            ["MAT-MARBLE-20", "Calacatta Viola Marble 20mm", "Natural Stone", "m2", "490", "20", "15", "#e7dfd8"],
        ],
    },
    "clients": {
        "label": "Interior Clients",
        "columns": ["client_name", "client_segment", "architect_firm", "preferred_style", "budget_tier", "email", "phone"],
        "sample": [
            ["Noor Penthouse Residence", "Private Villa", "Atelier Noor Architects", "Minimalist Warm", "Luxury ($150k+)", "noor@example.com", "+971501234567"],
            ["Cedar Boutique Hotel", "Hospitality", "Studio Cedar", "Modern Classic", "Commercial Fit-Out", "procurement@cedarhotel.example", "+442079460958"],
        ],
    },
    "cad_assets": {
        "label": "CAD Model Assets",
        "columns": ["asset_name", "asset_role", "source_format", "source_units", "dim_x_mm", "dim_y_mm", "dim_z_mm"],
        "sample": [
            ["Helical Glass Balustrade Panel", "Staircase Component", "DXF", "mm", "1200", "1000", "15"],
            ["Fluted Walnut Credenza Door", "Furniture Model", "STEP", "mm", "600", "820", "22"],
        ],
    },
}


@frappe.whitelist()
def get_import_templates() -> dict:
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)
    out = {}
    for key, spec in TEMPLATES.items():
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(spec["columns"])
        w.writerows(spec["sample"])
        out[key] = {
            "label": _(spec["label"]),
            "columns": spec["columns"],
            "csv_content": buf.getvalue(),
        }
    return out


@frappe.whitelist(methods=["POST"])
def import_csv_records(target: str, csv_text: str) -> dict:
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)
    if target not in TEMPLATES:
        frappe.throw(_("Unknown import target: {0}").format(target))

    reader = csv.DictReader(io.StringIO(csv_text or ""))
    created, updated, errors = 0, 0, []

    for idx, row in enumerate(reader, start=2):
        try:
            if target == "materials":
                code = (row.get("material_code") or "").strip()
                if not code:
                    continue
                payload = {
                    "material_code": code,
                    "material_name": (row.get("material_name") or code).strip(),
                    "category": (row.get("category") or "Timber & Veneer").strip(),
                    "unit_uom": (row.get("unit_uom") or "m2").strip(),
                    "unit_rate": flt(row.get("unit_rate") or 100),
                    "thickness_mm": flt(row.get("thickness_mm") or 20),
                    "waste_factor_pct": flt(row.get("waste_factor_pct") or 12),
                    "hex_color": (row.get("hex_color") or "#b08968").strip(),
                }
                if frappe.db.exists("Material Finish Profile", code):
                    doc = frappe.get_doc("Material Finish Profile", code)
                    doc.update(payload)
                    doc.save()
                    updated += 1
                else:
                    frappe.get_doc({"doctype": "Material Finish Profile", **payload}).insert()
                    created += 1

            elif target == "clients":
                cname = (row.get("client_name") or "").strip()
                if not cname:
                    continue
                if not frappe.db.exists("Customer", cname):
                    cg = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
                    terr = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
                    frappe.get_doc({
                        "doctype": "Customer",
                        "customer_name": cname,
                        "customer_type": "Company",
                        "customer_group": cg,
                        "territory": terr,
                    }).insert(ignore_permissions=True)
                frappe.get_doc({
                    "doctype": "Interior Client Profile",
                    "client_name": cname,
                    "customer": cname,
                    "client_segment": (row.get("client_segment") or "Private Villa").strip(),
                    "architect_firm": (row.get("architect_firm") or "").strip(),
                    "preferred_style": (row.get("preferred_style") or "").strip(),
                    "budget_tier": (row.get("budget_tier") or "Premium ($50k-$150k)").strip(),
                    "email": (row.get("email") or "").strip(),
                    "phone": (row.get("phone") or "").strip(),
                }).insert()
                created += 1

            elif target == "cad_assets":
                aname = (row.get("asset_name") or "").strip()
                if not aname:
                    continue
                frappe.get_doc({
                    "doctype": "CAD Model Asset",
                    "asset_name": aname,
                    "asset_role": (row.get("asset_role") or "Imported AutoCAD Drawing").strip(),
                    "source_format": (row.get("source_format") or "DXF").strip().upper(),
                    "source_units": (row.get("source_units") or "mm").strip(),
                    "dim_x_mm": flt(row.get("dim_x_mm")),
                    "dim_y_mm": flt(row.get("dim_y_mm")),
                    "dim_z_mm": flt(row.get("dim_z_mm")),
                }).insert()
                created += 1
        except Exception as exc:
            errors.append(f"Row {idx}: {str(exc)[:140]}")

    frappe.db.commit()
    return {
        "created": created,
        "updated": updated,
        "errors": errors[:20],
        "message": _("Imported {0} new and updated {1} records.").format(created, updated),
    }
