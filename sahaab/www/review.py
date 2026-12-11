"""Public Shareable Client 3D Review & E-Sign Portal (/review?token=...)."""

import frappe


def get_context(context):
    context.no_cache = 1
    context.token = (frappe.form_dict.get("token") or "").strip()
    context.title = frappe._("Interactive 3D Design Review & E-Sign — Sahaab")
    return context
