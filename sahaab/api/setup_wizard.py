"""Sahaab Studio Onboarding & Setup Wizard API."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint

from sahaab.i18n import get_supported_languages
from sahaab.setup import grant_workspace_owner_roles, seed_default_materials


@frappe.whitelist()
def get_setup_state() -> dict:
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    settings = frappe.get_single("Sahaab Settings") if frappe.db.exists("DocType", "Sahaab Settings") else None
    companies = frappe.get_all("Company", fields=["name", "default_currency", "country"], limit=1)
    company = companies[0] if companies else {}
    return {
        "setup_complete": bool(cint(settings.setup_complete)) if settings else False,
        "studio_name": (settings.studio_name if settings and settings.studio_name else company.get("name") or ""),
        "country": company.get("country") or "United Arab Emirates",
        "currency": company.get("default_currency") or "USD",
        "default_units": (settings.default_units if settings and settings.default_units else "mm"),
        "language": frappe.db.get_value("User", frappe.session.user, "language") or "en",
        "languages": get_supported_languages(),
    }


@frappe.whitelist(methods=["POST"])
def complete_studio_setup(
    studio_name: str,
    country: str = "United Arab Emirates",
    currency: str = "USD",
    default_units: str = "mm",
    language: str = "en",
    load_sample_data: int = 1,
) -> dict:
    """Complete Sahaab Studio Setup Wizard cleanly without exposing Frappe/ERPNext setup."""
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    clean_name = (studio_name or "").strip() or "Sahaab Interior Studio"
    abbr = "".join([w[0].upper() for w in clean_name.split()[:4] if w]) or "SHB"

    if not frappe.db.exists("Currency", currency):
        currency = "USD"
    if not frappe.db.exists("Country", country):
        country = "United States"

    # Bootstrap ERPNext master fixtures (Warehouse Types, Item Groups, Customer Groups, UOMs, Accounts) if fresh site
    if not frappe.db.exists("Warehouse Type", "Transit"):
        try:
            from erpnext.setup.setup_wizard.operations.install_fixtures import install as install_erpnext_fixtures
            install_erpnext_fixtures(country)
        except Exception:
            if not frappe.db.exists("Warehouse Type", "Transit"):
                frappe.get_doc({"doctype": "Warehouse Type", "name": "Transit"}).insert(ignore_permissions=True)

    # Ensure architectural UOMs exist (m2, m, Nos)
    for uom_name, must_be_whole in (("Nos", 1), ("m2", 0), ("m", 0)):
        if not frappe.db.exists("UOM", uom_name):
            frappe.get_doc({"doctype": "UOM", "uom_name": uom_name, "must_be_whole_number": must_be_whole}).insert(ignore_permissions=True)

    # Ensure Company exists
    if not frappe.db.exists("Company", clean_name):
        existing = frappe.get_all("Company", pluck="name", limit=1)
        if existing:
            company_name = existing[0]
        else:
            co = frappe.get_doc({
                "doctype": "Company",
                "company_name": clean_name,
                "abbr": abbr[:5],
                "default_currency": currency,
                "country": country,
            })
            co.insert(ignore_permissions=True)
            company_name = co.name
    else:
        company_name = clean_name

    frappe.db.set_single_value("Global Defaults", "default_company", company_name)
    frappe.db.set_single_value("Global Defaults", "default_currency", currency)
    frappe.db.set_single_value("System Settings", "currency", currency)
    frappe.db.set_default("currency", currency)
    frappe.db.set_default("company", company_name)

    # Ensure active Fiscal Year exists for the current year so Quotations, Sales Orders & Invoices work immediately
    cur_year = frappe.utils.now_datetime().year
    fy_name = str(cur_year)
    if not frappe.db.exists("Fiscal Year", fy_name):
        frappe.get_doc({
            "doctype": "Fiscal Year",
            "year": fy_name,
            "year_start_date": f"{cur_year}-01-01",
            "year_end_date": f"{cur_year}-12-31",
            "companies": [{"company": company_name}],
        }).insert(ignore_permissions=True)
    frappe.db.set_single_value("Global Defaults", "current_fiscal_year", fy_name)
    for pl_name, selling, buying in (("Standard Selling", 1, 0), ("Standard Buying", 0, 1)):
        if not frappe.db.exists("Price List", pl_name):
            frappe.get_doc({
                "doctype": "Price List",
                "price_list_name": pl_name,
                "currency": currency,
                "selling": selling,
                "buying": buying,
                "enabled": 1,
            }).insert(ignore_permissions=True)
    frappe.db.set_single_value("Selling Settings", "selling_price_list", "Standard Selling")
    frappe.db.set_single_value("Buying Settings", "buying_price_list", "Standard Buying")
    frappe.db.set_single_value("System Settings", "setup_complete", 1)
    if language:
        frappe.db.set_single_value("System Settings", "language", language)
        frappe.db.set_value("User", frappe.session.user, "language", language, update_modified=False)

    if frappe.db.exists("DocType", "Sahaab Settings"):
        s = frappe.get_single("Sahaab Settings")
        s.studio_name = clean_name
        s.default_units = default_units if default_units in ("mm", "cm", "inch") else "mm"
        s.setup_complete = 1
        s.save(ignore_permissions=True)

    seed_default_materials()
    grant_workspace_owner_roles(frappe.session.user)

    # Mark all installed apps (frappe, erpnext, sahaab) setup complete and invalidate cache so Desk opens cleanly
    frappe.db.sql("UPDATE `tabInstalled Application` SET is_setup_complete = 1")
    try:
        frappe.client_cache.delete_value(
            frappe.get_document_cache_key("Installed Applications", "Installed Applications")
        )
        frappe.clear_cache()
    except Exception:
        pass

    sample_res = None
    if cint(load_sample_data):
        from sahaab.api.demo_data import load_demo_data
        sample_res = load_demo_data()

    frappe.db.commit()
    return {
        "ok": True,
        "company": company_name,
        "redirect": "/desk/sahaab/overview",
        "sample_data": sample_res,
    }
