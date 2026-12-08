"""Hosted Billing Checkout Redirect Page (/checkout)."""

import frappe


def get_context(context):
    context.no_cache = 1
    context.plan = frappe.form_dict.get("plan") or "workshop"
    context.cancel_url = frappe.form_dict.get("cancel_url") or "/pricing"
    context.title = frappe._("Sahaab Studio Checkout")
    return context
