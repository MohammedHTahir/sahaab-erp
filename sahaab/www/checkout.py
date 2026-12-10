"""Hosted Paddle Billing v2 Checkout Page (/checkout)."""

import frappe


def _ensure_absolute_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return frappe.utils.get_url("/pricing")
    if url.startswith(("http://", "https://")):
        return url
    return frappe.utils.get_url(url if url.startswith("/") else f"/{url}")


def get_context(context):
    context.no_cache = 1
    plan = (frappe.form_dict.get("plan") or "workshop").strip().lower()
    if plan not in ("starter", "workshop", "atelier"):
        plan = "workshop"
    interval = (frappe.form_dict.get("interval") or "month").strip().lower()
    context.interval = "year" if interval in ("year", "annual", "yearly") else "month"
    context.plan = plan
    context.tenant = (frappe.form_dict.get("tenant") or "").strip().lower()
    default_return = (
        f"https://{context.tenant}.sahaab.app/desk/sahaab/subscription-billing?upgraded=1"
        if context.tenant
        else frappe.utils.get_url("/pricing?upgraded=1")
    )
    context.return_url = _ensure_absolute_url(frappe.form_dict.get("return_url") or default_return)
    context.cancel_url = frappe.form_dict.get("cancel_url") or "/pricing"
    context.title = frappe._("Secure Checkout — Sahaab Studio")
    return context
