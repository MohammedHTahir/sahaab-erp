"""Public website context, RTL/i18n wiring, and branding helpers for Sahaab."""

from __future__ import annotations

import frappe

SAHAAB_FAVICON = "/assets/sahaab/images/sahaab-favicon.svg"
SAHAAB_SPLASH = "/assets/sahaab/images/sahaab-splash.svg"
SAHAAB_LOGO = "/assets/sahaab/images/sahaab-logo.svg"
SAHAAB_MARK = "/assets/sahaab/images/sahaab-mark.svg"
SAHAAB_BRAND_HTML = (
    '<span class="sahaab-brand">'
    f'<img src="{SAHAAB_MARK}" alt="Sahaab"><span>Sahaab</span>'
    "</span>"
)


def get_welcome_email_subject():
    return frappe._("Welcome to Sahaab — Set your password to launch your studio workspace")


def get_home_page(user):
    if not user or user == "Guest":
        return "index"
    user_type = frappe.db.get_value("User", user, "user_type")
    if user_type == "System User":
        if not frappe.is_setup_complete():
            return "/setup"
        return "/desk/sahaab/overview"
    return None


def update_website_context(context):
    from sahaab.i18n import get_current_language, get_language_options_for_ui, is_rtl_language

    current_lang = get_current_language()
    context["lang"] = current_lang
    context["sf_lang"] = current_lang
    context["sf_is_rtl"] = is_rtl_language(current_lang)
    context["layout_direction"] = "rtl" if context["sf_is_rtl"] else "ltr"
    langs = get_language_options_for_ui()
    context["supported_languages"] = langs
    context["sahaab_languages"] = langs

    req = getattr(frappe.local, "request", None)
    if req and getattr(req, "cookies", None) and req.cookies.get("preferred_language"):
        context["no_cache"] = 1
    if getattr(frappe.local, "response_headers", None) is not None:
        frappe.local.response_headers["Vary"] = "Cookie, Accept-Language"

    context["favicon"] = SAHAAB_FAVICON
    context["splash_image"] = SAHAAB_SPLASH
    context["app_name"] = "Sahaab"
    context["brand_html"] = SAHAAB_BRAND_HTML
    if not context.get("logo") or any(t in str(context.get("logo")).lower() for t in ("erpnext", "frappe")):
        context["logo"] = SAHAAB_LOGO
    if not context.get("app_logo_url") or any(t in str(context.get("app_logo_url")).lower() for t in ("erpnext", "frappe")):
        context["app_logo_url"] = SAHAAB_LOGO
    return context
