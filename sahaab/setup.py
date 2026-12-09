"""Idempotent installation, roles, default material library, and workspace setup for Sahaab."""

from __future__ import annotations

import frappe

SAHAAB_ROLES = (
    "Sahaab Studio Manager",
    "Sahaab Interior Designer",
    "Sahaab Fabrication Engineer",
    "Sahaab Site Installer",
)

WORKSPACE_OWNER_ROLES = (
    "System Manager",
    "Sahaab Studio Manager",
    "Sahaab Interior Designer",
    "Sahaab Fabrication Engineer",
    "Sahaab Site Installer",
    "Sales Manager",
    "Sales Master Manager",
    "Sales User",
    "Item Manager",
    "Projects Manager",
    "Projects User",
    "Manufacturing Manager",
    "Manufacturing User",
    "Stock Manager",
    "Stock User",
    "Purchase Manager",
    "Purchase User",
    "Accounts Manager",
    "Accounts User",
    "Flow User",
)

DEFAULT_MATERIALS = (
    {
        "material_code": "MAT-OAK-40",
        "material_name": "European White Oak (40mm Solid)",
        "category": "Timber & Veneer",
        "unit_uom": "m2",
        "unit_rate": 185.0,
        "thickness_mm": 40.0,
        "waste_factor_pct": 14.0,
        "hex_color": "#c69f73",
        "roughness": 0.62,
        "metalness": 0.04,
        "opacity": 1.0,
    },
    {
        "material_code": "MAT-WALNUT-32",
        "material_name": "American Black Walnut (32mm)",
        "category": "Timber & Veneer",
        "unit_uom": "m2",
        "unit_rate": 240.0,
        "thickness_mm": 32.0,
        "waste_factor_pct": 15.0,
        "hex_color": "#6b442a",
        "roughness": 0.56,
        "metalness": 0.05,
        "opacity": 1.0,
    },
    {
        "material_code": "MAT-MDF-18",
        "material_name": "Matte Lacquered MDF (18mm)",
        "category": "Sheet Board (MDF/Plywood)",
        "unit_uom": "m2",
        "unit_rate": 68.0,
        "thickness_mm": 18.0,
        "waste_factor_pct": 12.0,
        "hex_color": "#e8e4dc",
        "roughness": 0.45,
        "metalness": 0.02,
        "opacity": 1.0,
    },
    {
        "material_code": "MAT-STEEL-BLK",
        "material_name": "Powder-Coated Matte Black Steel",
        "category": "Structural Steel",
        "unit_uom": "m",
        "unit_rate": 54.0,
        "thickness_mm": 10.0,
        "waste_factor_pct": 8.0,
        "hex_color": "#262b33",
        "roughness": 0.42,
        "metalness": 0.78,
        "opacity": 1.0,
    },
    {
        "material_code": "MAT-BRASS-BR",
        "material_name": "Brushed Architectural Brass",
        "category": "Structural Steel",
        "unit_uom": "m",
        "unit_rate": 95.0,
        "thickness_mm": 6.0,
        "waste_factor_pct": 8.0,
        "hex_color": "#c9a25e",
        "roughness": 0.28,
        "metalness": 0.88,
        "opacity": 1.0,
    },
    {
        "material_code": "MAT-GLASS-15",
        "material_name": "Tempered Laminated Glass (15mm)",
        "category": "Tempered Glass",
        "unit_uom": "m2",
        "unit_rate": 165.0,
        "thickness_mm": 15.0,
        "waste_factor_pct": 10.0,
        "hex_color": "#bfe3ec",
        "roughness": 0.08,
        "metalness": 0.12,
        "opacity": 0.38,
    },
    {
        "material_code": "MAT-MARBLE-20",
        "material_name": "Honed Carrara Marble Slab (20mm)",
        "category": "Natural Stone",
        "unit_uom": "m2",
        "unit_rate": 310.0,
        "thickness_mm": 20.0,
        "waste_factor_pct": 15.0,
        "hex_color": "#f1efe9",
        "roughness": 0.30,
        "metalness": 0.05,
        "opacity": 1.0,
    },
    {
        "material_code": "MAT-HW-SPIGOT",
        "material_name": "Stainless Glass Standoff & Hardware Kit",
        "category": "Hardware & Fittings",
        "unit_uom": "Nos",
        "unit_rate": 28.0,
        "thickness_mm": 12.0,
        "waste_factor_pct": 5.0,
        "hex_color": "#cbd5e1",
        "roughness": 0.22,
        "metalness": 0.92,
        "opacity": 1.0,
    },
)


def ensure_roles():
    for role_name in SAHAAB_ROLES:
        if not frappe.db.exists("Role", role_name):
            frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(ignore_permissions=True)


def grant_workspace_owner_roles(user: str | None = None):
    target = user or frappe.session.user
    if not target or target in {"Guest", "Administrator"}:
        return
    if not frappe.db.exists("User", target):
        return
    doc = frappe.get_doc("User", target)
    existing = {r.role for r in doc.roles}
    added = False
    for role in WORKSPACE_OWNER_ROLES:
        if role not in existing and frappe.db.exists("Role", role):
            doc.append("roles", {"role": role})
            added = True
    if added:
        doc.save(ignore_permissions=True)


def seed_default_materials():
    if not frappe.db.exists("DocType", "Material Finish Profile"):
        return
    for spec in DEFAULT_MATERIALS:
        if not frappe.db.exists("Material Finish Profile", spec["material_code"]):
            frappe.get_doc({"doctype": "Material Finish Profile", **spec}).insert(ignore_permissions=True)


def configure_sahaab_branding():
    try:
        ws = frappe.get_single("Website Settings")
        ws.app_name = "Sahaab"
        ws.app_logo = "/assets/sahaab/images/sahaab-logo.svg"
        ws.favicon = "/assets/sahaab/images/sahaab-favicon.svg"
        ws.splash_image = "/assets/sahaab/images/sahaab-splash.svg"
        ws.home_page = "index"
        ws.save(ignore_permissions=True)
    except Exception:
        pass

    try:
        if frappe.db.exists("DocType", "Installed Applications"):
            frappe.client_cache.delete_value(
                frappe.get_document_cache_key("Installed Applications", "Installed Applications")
            )
    except Exception:
        pass


def _sync_flow_safe():
    try:
        from sahaab.flow.agents import sync_flow_configuration
        sync_flow_configuration()
    except Exception:
        pass


def after_install():
    ensure_roles()
    seed_default_materials()
    configure_sahaab_branding()
    _sync_flow_safe()
    frappe.db.commit()


def after_migrate():
    ensure_roles()
    seed_default_materials()
    configure_sahaab_branding()
    _sync_flow_safe()
    frappe.db.commit()
