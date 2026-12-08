"""Sahaab Flow Studio AI Assistant — Conversation & Tool Router."""

from __future__ import annotations

import json
import frappe
from frappe import _
from sahaab.flow import tools as flow_tools


SYSTEM_PROMPT = (
    "You are Sahaab Flow, the architectural & millwork ERP copilot for Sahaab Studio. "
    "You help interior designers, staircase engineers, workshop managers, and site supervisors "
    "inspect 3D CAD revisions, Blondel staircase math, cutlists, timber/glass/steel takeoffs, "
    "quotations, work orders, site surveys, installations, and snags."
)


@frappe.whitelist(methods=["POST"])
def ask_studio_assistant(prompt: str, conversation: str = "") -> dict:
    """Answer studio operational questions using audited read-only Sahaab Flow tools."""
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    q = (prompt or "").strip()
    if not q:
        frappe.throw(_("Please enter a question for Sahaab Flow."))

    ql = q.lower()
    tool_used = "get_studio_kpis"
    if any(k in ql for k in ["snag", "defect", "punch"]):
        tool_used = "get_open_site_snags"
        data = flow_tools.get_open_site_snags()
        reply = _("There are {0} open site snag issue(s).").format(data["count"])
    elif any(k in ql for k in ["install", "site", "handover", "schedule"]):
        tool_used = "get_upcoming_installations"
        data = flow_tools.get_upcoming_installations()
        reply = _("Found {0} upcoming site installation(s) in the next 14 days.").format(data["count"])
    elif any(k in ql for k in ["stair", "blondel", "riser", "going"]):
        tool_used = "validate_staircase_geometry"
        data = flow_tools.validate_staircase_geometry()
        reply = _("Standard 3000 mm / 16-riser check: Rise {0} mm, Going {1} mm, Blondel 2R+G = {2} mm ({3}° pitch).").format(
            data["rise_mm"], data["going_mm"], data["blondel_mm"], data["pitch_deg"]
        )
    elif any(k in ql for k in ["cad", "dxf", "dwg", "step", "model", "asset"]):
        tool_used = "search_cad_assets"
        data = flow_tools.search_cad_assets()
        reply = _("Your CAD library currently holds {0} imported 3D/AutoCAD model asset(s).").format(data["count"])
    elif any(k in ql for k in ["material", "oak", "walnut", "glass", "steel", "brass"]):
        tool_used = "search_materials_and_stock"
        data = flow_tools.search_materials_and_stock()
        reply = _("Loaded {0} material & finish profiles (timber, tempered glass, architectural metal, stone).").format(data["count"])
    elif any(k in ql for k in ["project", "design", "villa", "furniture", "table", "wardrobe"]):
        tool_used = "search_design_projects"
        data = flow_tools.search_design_projects()
        reply = _("Found {0} Interior Design Project(s) in the studio pipeline.").format(data["count"])
    elif any(k in ql for k in ["quote", "quotation", "proposal"]):
        tool_used = "search_quotations"
        data = flow_tools.search_quotations()
        reply = _("Found {0} client quotation(s).").format(data["count"])
    elif any(k in ql for k in ["overdue", "invoice", "receivable"]):
        tool_used = "get_overdue_invoices"
        data = flow_tools.get_overdue_invoices()
        reply = _("Found {0} overdue sales invoice(s).").format(data["count"])
    else:
        data = flow_tools.get_studio_kpis()
        reply = _(
            "Studio snapshot: {0} active design projects, {1} 3D revisions, {2} CAD assets, "
            "{3} cutlist sheets, {4} scheduled installations, and {5} open site snags."
        ).format(
            data["active_projects"],
            data["design_revisions"],
            data["cad_assets"],
            data["cutlists"],
            data["scheduled_installations"],
            data["open_snags"],
        )

    conv_name = conversation
    if not conv_name and frappe.db.exists("DocType", "Sahaab Flow Conversation"):
        c = frappe.get_doc({
            "doctype": "Sahaab Flow Conversation",
            "title": q[:100],
            "owner_user": frappe.session.user,
            "status": "Active",
        }).insert(ignore_permissions=True)
        conv_name = c.name

    if conv_name and frappe.db.exists("DocType", "Sahaab Flow Message"):
        frappe.get_doc({
            "doctype": "Sahaab Flow Message",
            "conversation": conv_name,
            "role": "User",
            "content": q,
        }).insert(ignore_permissions=True)
        frappe.get_doc({
            "doctype": "Sahaab Flow Message",
            "conversation": conv_name,
            "role": "Assistant",
            "content": reply,
        }).insert(ignore_permissions=True)

    return {
        "conversation": conv_name,
        "tool_used": tool_used,
        "reply": reply,
        "data": data,
    }
