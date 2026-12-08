"""1-Click Guided First-Run Sample Interior Studio Data Mode (safe & removable)."""

from __future__ import annotations

import json
import frappe
from frappe import _
from frappe.utils import add_days, today

DEMO_TAG = "[Sahaab Sample]"


@frappe.whitelist()
def get_demo_status() -> dict:
    user = frappe.session.user
    if not user or user == "Guest":
        return {"allowed": False, "demo_loaded": False, "is_empty_workspace": False}
    roles = set(frappe.get_roles(user))
    allowed = bool(roles & {"System Manager", "Sahaab Studio Manager"})
    demo_loaded = bool(frappe.db.exists("Interior Design Project", {"design_title": ["like", f"%{DEMO_TAG}%"]}))
    total_projects = frappe.db.count("Interior Design Project")
    return {
        "allowed": allowed,
        "demo_loaded": demo_loaded,
        "is_empty_workspace": total_projects == 0,
    }


@frappe.whitelist(methods=["POST"])
def load_demo_data() -> dict:
    roles = set(frappe.get_roles(frappe.session.user))
    if not (roles & {"System Manager", "Sahaab Studio Manager"}):
        frappe.throw(_("Only System Managers or Studio Managers can load sample studio data."), frappe.PermissionError)

    if frappe.db.exists("Interior Design Project", {"design_title": ["like", f"%{DEMO_TAG}%"]}):
        return {"loaded": True, "message": _("Sample interior studio data is already active.")}

    cg = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
    terr = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
    company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")

    clients = [
        ("Atelier Noor Architecture " + DEMO_TAG, "Architecture Studio", "Layla Mansour", "layla@ateliernoor.example"),
        ("Palm Horizon Residences " + DEMO_TAG, "Real Estate Developer", "Omar Haddad", "omar@palmhorizon.example"),
    ]
    for cname, ctype, contact, email in clients:
        if not frappe.db.exists("Customer", cname):
            frappe.get_doc({
                "doctype": "Customer",
                "customer_name": cname,
                "customer_type": "Company",
                "customer_group": cg,
                "territory": terr,
            }).insert(ignore_permissions=True)
        if not frappe.db.exists("Interior Client Profile", cname):
            frappe.get_doc({
                "doctype": "Interior Client Profile",
                "customer": cname,
                "client_name": cname,
                "client_type": ctype,
                "lead_designer_contact": contact,
                "contact_email": email,
                "preferred_units": "mm",
                "preferred_style": "Warm Architectural Minimalist",
            }).insert(ignore_permissions=True)

    # Site Survey
    survey = frappe.get_doc({
        "doctype": "Site Survey",
        "survey_title": f"Villa 14 Atrium Stairwell Survey {DEMO_TAG}",
        "customer": clients[0][0],
        "survey_date": today(),
        "surveyed_by": frappe.session.user,
        "status": "Approved for Design",
        "space_name": "Double-Height Main Atrium",
        "floor_to_floor_mm": 3200,
        "opening_length_mm": 4400,
        "opening_width_mm": 1200,
        "wall_structure": "Reinforced Concrete",
        "finish_floor_confirmed": 1,
        "site_notes": "Laser-verified FFL to FFL = 3,200 mm. Concrete slab edge ready for concealed steel spine plates.",
    }).insert(ignore_permissions=True)

    # 3 Design Projects (Staircase, Furniture, Cabinetry)
    stair_proj = frappe.get_doc({
        "doctype": "Interior Design Project",
        "design_title": f"Floating White Oak & Glass Staircase {DEMO_TAG}",
        "design_category": "Staircase",
        "status": "Client Review",
        "customer": clients[0][0],
        "company": company,
        "lead_designer": frappe.session.user,
        "site_survey": survey.name,
        "estimated_value": 24800,
        "target_delivery_date": add_days(today(), 28),
        "design_brief": "16-riser straight floating staircase with 40mm European White Oak treads, matte black concealed steel spine, and 15mm low-iron tempered glass balustrade.",
    }).insert(ignore_permissions=True)

    stair_spec = {
        "preset": "stair_straight",
        "floor_height_mm": 3200,
        "horizontal_run_mm": 4400,
        "width_mm": 1100,
        "risers": 16,
        "tread_depth_mm": 295,
        "tread_thickness_mm": 40,
        "support_system": "side_stringers",
        "glass_sides": "both",
        "tread_material": "MAT-OAK-40",
        "steel_material": "MAT-STEEL-BLK",
        "glass_material": "MAT-GLASS-15",
    }
    stair_rev = frappe.get_doc({
        "doctype": "Sahaab Design Revision",
        "design_project": stair_proj.name,
        "revision_number": 1,
        "revision_label": "Rev 01 · Client Presentation",
        "status": "Submitted for Review",
        "part_count": 21,
        "bbox_length_mm": 4400,
        "bbox_width_mm": 1100,
        "bbox_height_mm": 3200,
        "board_area_sqm": 5.2,
        "glass_area_sqm": 11.4,
        "steel_length_m": 11.2,
        "estimated_material_cost": 14650,
        "parametric_spec_json": json.dumps(stair_spec),
    }).insert(ignore_permissions=True)
    frappe.db.set_value("Interior Design Project", stair_proj.name, "active_revision", stair_rev.name)

    table_proj = frappe.get_doc({
        "doctype": "Interior Design Project",
        "design_title": f"Walnut & Brushed Brass Conference Table {DEMO_TAG}",
        "design_category": "Bespoke Furniture",
        "status": "In Fabrication",
        "customer": clients[1][0],
        "company": company,
        "lead_designer": frappe.session.user,
        "estimated_value": 6400,
        "target_delivery_date": add_days(today(), 14),
        "design_brief": "3,600 x 1,200 mm architectural American Black Walnut dining/boardroom table with brushed brass plinth inlays.",
    }).insert(ignore_permissions=True)

    table_spec = {
        "preset": "dining_table",
        "length_mm": 3600,
        "width_mm": 1200,
        "height_mm": 750,
        "top_thickness_mm": 45,
        "top_material": "MAT-WALNUT-32",
        "base_material": "MAT-BRASS-BR",
    }
    table_rev = frappe.get_doc({
        "doctype": "Sahaab Design Revision",
        "design_project": table_proj.name,
        "revision_number": 1,
        "revision_label": "Rev 01 · Approved for CNC",
        "status": "Client Approved",
        "part_count": 7,
        "bbox_length_mm": 3600,
        "bbox_width_mm": 1200,
        "bbox_height_mm": 750,
        "board_area_sqm": 4.32,
        "steel_length_m": 6.4,
        "estimated_material_cost": 2950,
        "parametric_spec_json": json.dumps(table_spec),
    }).insert(ignore_permissions=True)
    frappe.db.set_value("Interior Design Project", table_proj.name, "active_revision", table_rev.name)

    cab_proj = frappe.get_doc({
        "doctype": "Interior Design Project",
        "design_title": f"Matte Lacquer Walk-In Wardrobe & Millwork {DEMO_TAG}",
        "design_category": "Kitchen & Cabinetry",
        "status": "In Design",
        "customer": clients[1][0],
        "company": company,
        "lead_designer": frappe.session.user,
        "estimated_value": 15900,
        "target_delivery_date": add_days(today(), 35),
    }).insert(ignore_permissions=True)

    # Site Installation + Checklist + Snag
    inst = frappe.get_doc({
        "doctype": "Site Installation",
        "installation_title": f"Villa 14 Staircase Installation {DEMO_TAG}",
        "design_project": stair_proj.name,
        "customer": clients[0][0],
        "status": "Scheduled",
        "lead_installer": frappe.session.user,
        "scheduled_date": add_days(today(), 10),
        "checklist_items": [
            {"check_item": "Verify structural anchor torque & level on stringers", "is_required": 1},
            {"check_item": "Confirm uniform riser tolerance within ±2 mm", "is_required": 1},
            {"check_item": "Inspect tempered glass edge polish & standoff alignment", "is_required": 1},
            {"check_item": "Final wood oil buffing & client site walkthrough", "is_required": 1},
        ],
    }).insert(ignore_permissions=True)

    frappe.get_doc({
        "doctype": "Site Snag Issue",
        "subject": f"Adjust upper landing glass alignment +1.5mm {DEMO_TAG}",
        "site_installation": inst.name,
        "design_project": stair_proj.name,
        "severity": "Minor",
        "status": "Open",
        "assigned_to": frappe.session.user,
        "reported_on": today(),
        "issue_description": "Upper balustrade return panel requires 1.5 mm shim alignment against plaster wall.",
    }).insert(ignore_permissions=True)

    frappe.db.commit()
    return {"loaded": True, "message": _("Sample interior design projects, 3D CAD revisions, survey, and installation schedule loaded.")}


@frappe.whitelist(methods=["POST"])
def clear_demo_data() -> dict:
    roles = set(frappe.get_roles(frappe.session.user))
    if not (roles & {"System Manager", "Sahaab Studio Manager"}):
        frappe.throw(_("Only System Managers or Studio Managers can remove sample studio data."), frappe.PermissionError)

    for dt, field in [
        ("Site Snag Issue", "subject"),
        ("Site Installation", "installation_title"),
        ("Cutlist Takeoff Sheet", "sheet_title"),
    ]:
        for name in frappe.get_all(dt, filters={field: ["like", f"%{DEMO_TAG}%"]}, pluck="name"):
            frappe.delete_doc(dt, name, force=1, ignore_permissions=True)

    proj_names = frappe.get_all("Interior Design Project", filters={"design_title": ["like", f"%{DEMO_TAG}%"]}, pluck="name")
    for pname in proj_names:
        for rname in frappe.get_all("Sahaab Design Revision", filters={"design_project": pname}, pluck="name"):
            frappe.delete_doc("Sahaab Design Revision", rname, force=1, ignore_permissions=True)
        for cname in frappe.get_all("Cutlist Takeoff Sheet", filters={"design_project": pname}, pluck="name"):
            frappe.delete_doc("Cutlist Takeoff Sheet", cname, force=1, ignore_permissions=True)
        frappe.delete_doc("Interior Design Project", pname, force=1, ignore_permissions=True)

    for name in frappe.get_all("Site Survey", filters={"survey_title": ["like", f"%{DEMO_TAG}%"]}, pluck="name"):
        frappe.delete_doc("Site Survey", name, force=1, ignore_permissions=True)
    for name in frappe.get_all("Interior Client Profile", filters={"client_name": ["like", f"%{DEMO_TAG}%"]}, pluck="name"):
        frappe.delete_doc("Interior Client Profile", name, force=1, ignore_permissions=True)
    for name in frappe.get_all("Customer", filters={"customer_name": ["like", f"%{DEMO_TAG}%"]}, pluck="name"):
        frappe.delete_doc("Customer", name, force=1, ignore_permissions=True)

    frappe.db.commit()
    return {"cleared": True, "message": _("Removed all Sahaab sample studio records.")}
