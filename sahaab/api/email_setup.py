"""Configure Resend SMTP (smtp.resend.com) as default outgoing Email Account inside Frappe sites."""

from __future__ import annotations

import frappe


def configure_resend_smtp(
    api_key: str,
    from_email: str = "noreply@sahaab.app",
    account_name: str = "Sahaab Resend Mail",
) -> dict:
    """Idempotently create/update a default outgoing Resend SMTP Email Account on the active site."""
    api_key = (api_key or "").strip()
    from_email = (from_email or "noreply@sahaab.app").strip()
    if not api_key:
        return {"ok": False, "reason": "Missing RESEND_API_KEY"}

    # Skip live SMTP handshake during automated provisioning/setup while preserving password encryption
    prev_install = getattr(frappe.flags, "in_install", False)
    prev_test = getattr(frappe.flags, "in_test", False)
    frappe.flags.in_test = True
    frappe.flags.in_install = True
    try:
        existing_name = (
            frappe.db.get_value("Email Account", {"email_account_name": account_name}, "name")
            or frappe.db.get_value("Email Account", {"email_id": from_email}, "name")
        )
        if existing_name:
            acc = frappe.get_doc("Email Account", existing_name)
        else:
            acc = frappe.new_doc("Email Account")
            acc.email_account_name = account_name

        acc.email_id = from_email
        acc.domain = ""
        acc.service = ""
        acc.enable_incoming = 0
        acc.enable_outgoing = 1
        acc.default_outgoing = 1
        acc.always_use_account_email_id_as_sender = 1
        acc.always_use_account_name_as_sender_name = 1
        acc.smtp_server = "smtp.resend.com"
        acc.smtp_port = 587
        acc.use_tls = 1
        acc.use_ssl_for_outgoing = 0
        acc.auth_method = "Basic"
        acc.login_id_is_different = 1
        acc.login_id = "resend"
        acc.password = api_key
        acc.flags.ignore_permissions = True
        acc.flags.ignore_mandatory = True
        if existing_name:
            acc.save(ignore_permissions=True)
        else:
            acc.insert(ignore_permissions=True)

        frappe.db.commit()
        return {"ok": True, "email_account": acc.name, "email_id": acc.email_id, "smtp_server": "smtp.resend.com"}
    finally:
        frappe.flags.in_install = prev_install
        frappe.flags.in_test = prev_test
