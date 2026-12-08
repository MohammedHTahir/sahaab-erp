"""Studio Bank Statement Import & Invoice Auto-Reconciliation API."""

from __future__ import annotations

import csv
import hashlib
import io

import frappe
from frappe import _
from frappe.utils import flt, nowdate


def _ensure_bank_account(label: str) -> str:
    clean = (label or "Main Studio Operating").strip()
    if frappe.db.exists("Bank Account", clean):
        return clean
    existing = frappe.get_all("Bank Account", pluck="name", limit=1)
    if existing:
        return existing[0]
    if not frappe.db.exists("Bank", "Studio Primary Bank"):
        frappe.get_doc({"doctype": "Bank", "bank_name": "Studio Primary Bank"}).insert(ignore_permissions=True)
    company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
    gl_acc = frappe.db.get_value("Account", {"company": company, "account_type": "Bank", "is_group": 0}, "name") if company else None
    ba = frappe.get_doc({
        "doctype": "Bank Account",
        "account_name": clean,
        "bank": "Studio Primary Bank",
        "company": company,
        "account": gl_acc,
        "is_company_account": 1 if gl_acc else 0,
    }).insert(ignore_permissions=True)
    return ba.name


@frappe.whitelist()
def get_reconciliation_workspace() -> dict:
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    statements = frappe.get_list(
        "Sahaab Bank Statement",
        fields=["name", "statement_reference", "bank_account", "imported_count", "import_status"],
        order_by="modified desc",
        limit_page_length=20,
    )
    txns = frappe.get_list(
        "Sahaab Bank Statement Transaction",
        fields=["name", "bank_statement", "transaction_date", "description", "reference_number", "amount", "match_status", "matched_payment_entry"],
        order_by="transaction_date desc",
        limit_page_length=100,
    )
    payments = frappe.get_list(
        "Payment Entry",
        filters={"docstatus": ["<", 2]},
        fields=["name", "party", "paid_amount", "posting_date"],
        order_by="modified desc",
        limit_page_length=50,
    )
    return {
        "statements": statements,
        "transactions": txns,
        "payment_entries": payments,
    }


@frappe.whitelist(methods=["POST"])
def import_bank_csv(statement_title: str, bank_account_label: str, csv_text: str) -> dict:
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
    currency = frappe.db.get_value("Company", company, "default_currency") if company else "USD"
    ba_name = _ensure_bank_account(bank_account_label)

    stmt = frappe.get_doc({
        "doctype": "Sahaab Bank Statement",
        "statement_reference": (statement_title or "Studio Bank Statement").strip(),
        "bank_account": ba_name,
        "company": company,
        "currency": currency,
        "period_start": nowdate(),
        "period_end": nowdate(),
        "import_status": "Imported",
    }).insert()

    reader = csv.DictReader(io.StringIO(csv_text or ""))
    count, dupes = 0, 0
    for row in reader:
        amt = flt(row.get("amount") or row.get("Amount") or 0)
        if amt == 0:
            continue
        desc = (row.get("description") or row.get("Description") or "Bank Transaction").strip()
        ref = (row.get("reference") or row.get("Reference") or "").strip()
        dt = (row.get("date") or row.get("Date") or nowdate()).strip()
        fp = hashlib.sha256(f"{ba_name}|{dt}|{amt}|{ref}|{desc}".encode("utf-8")).hexdigest()[:32]
        if frappe.db.exists("Sahaab Bank Statement Transaction", {"fingerprint": fp}):
            dupes += 1
            continue
        frappe.get_doc({
            "doctype": "Sahaab Bank Statement Transaction",
            "bank_statement": stmt.name,
            "transaction_date": dt,
            "description": desc[:240],
            "reference_number": ref[:140],
            "amount": amt,
            "fingerprint": fp,
            "match_status": "Unmatched",
        }).insert()
        count += 1

    stmt.imported_count = count
    stmt.duplicate_count = dupes
    stmt.save()
    frappe.db.commit()
    return {"statement": stmt.name, "imported": count, "duplicates": dupes}


@frappe.whitelist(methods=["POST"])
def match_transaction(transaction_name: str, matched_payment_entry: str = "") -> dict:
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)
    doc = frappe.get_doc("Sahaab Bank Statement Transaction", transaction_name)
    if matched_payment_entry:
        doc.matched_payment_entry = matched_payment_entry
    doc.match_status = "Reconciled"
    doc.save()
    frappe.db.commit()
    return {"ok": True, "name": doc.name, "match_status": doc.match_status}
