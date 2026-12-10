"""Hosted Paddle Billing v2 Checkout Page (/checkout)."""

import frappe


def get_context(context):
    context.no_cache = 1
    plan = (frappe.form_dict.get("plan") or "workshop").strip().lower()
    if plan not in ("starter", "workshop", "atelier"):
        plan = "workshop"
    interval = (frappe.form_dict.get("interval") or "month").strip().lower()
    context.interval = "year" if interval in ("year", "annual", "yearly") else "month"
    context.plan = plan
    context.tenant = (frappe.form_dict.get("tenant") or "").strip().lower()
    context.return_url = frappe.form_dict.get("return_url") or (
        f"https://{context.tenant}.sahaab.app/desk/sahaab/subscription-billing?upgraded=1"
        if context.tenant
        else "/pricing"
    )
    context.cancel_url = frappe.form_dict.get("cancel_url") or "/pricing"
    context.title = frappe._("Secure Checkout — Sahaab Studio")
    return context
