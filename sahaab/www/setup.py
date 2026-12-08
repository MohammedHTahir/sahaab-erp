"""Sahaab Studio Setup Wizard (/setup)."""

import frappe
from sahaab.i18n import get_supported_languages, is_rtl_language


def get_context(context):
    context.no_cache = 1
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/setup"
        raise frappe.Redirect

    lang = frappe.local.lang or frappe.db.get_value("User", frappe.session.user, "language") or "en"
    context.sf_lang = lang
    context.sf_is_rtl = is_rtl_language(lang)
    context.languages = get_supported_languages()
    session_data = getattr(getattr(frappe.local, "session", None), "data", None) or {}
    context.csrf_token = session_data.get("csrf_token") or ""
    context.title = frappe._("Sahaab Studio Setup")
    return context
