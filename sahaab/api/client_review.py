"""Shareable Client 3D Review & E-Sign Portal API for Sahaab Design Revisions."""

from __future__ import annotations

import hashlib
import json
import secrets

import frappe
from frappe import _
from frappe.utils import flt, now_datetime


def _require_user():
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)


def _revision_sha256(rev) -> str:
    raw = f"{rev.name}|{rev.revision_number}|{rev.scene_json or ''}|{rev.cutlist_json or ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16].upper()


@frappe.whitelist(methods=["POST"])
def create_client_review_link(
    revision_name: str,
    send_email: int = 0,
    client_email: str = "",
) -> dict:
    """Generate (or reuse) a secure client 3D review & e-sign link for a Design Revision."""
    _require_user()
    if not frappe.db.exists("Sahaab Design Revision", revision_name):
        frappe.throw(_("Design Revision {0} not found.").format(revision_name))

    rev = frappe.get_doc("Sahaab Design Revision", revision_name)
    rev.check_permission("read")

    token = str(rev.get("review_token") or "").strip()
    updates = {}
    if not token:
        token = secrets.token_urlsafe(24)
        updates["review_token"] = token
    if rev.status == "Draft":
        updates["status"] = "Submitted for Review"

    if updates:
        frappe.db.set_value("Sahaab Design Revision", rev.name, updates, update_modified=True)
        frappe.db.commit()

    review_url = frappe.utils.get_url(f"/review?token={token}")
    emailed = False
    target_email = (client_email or "").strip()

    if int(send_email or 0) and target_email:
        proj = frappe.get_doc("Interior Design Project", rev.design_project)
        try:
            frappe.sendmail(
                recipients=[target_email],
                subject=_("3D Design Review Ready: {0} ({1})").format(
                    proj.design_title or proj.name, rev.revision_label or rev.name
                ),
                message=_(
                    "<p>Your interactive 3D architectural design is ready to inspect in your browser — no login or CAD software required.</p>"
                    "<p><b>Project:</b> {0}<br><b>Revision:</b> {1}</p>"
                    "<p><a href='{2}' style='display:inline-block;padding:10px 20px;background:#181715;color:#ffffff;border-radius:999px;text-decoration:none;font-weight:600'>Open Interactive 3D Review &amp; E-Sign &rarr;</a></p>"
                ).format(
                    frappe.utils.escape_html(proj.design_title or proj.name),
                    frappe.utils.escape_html(rev.revision_label or rev.name),
                    review_url,
                ),
                now=True,
            )
            emailed = True
        except Exception:
            frappe.log_error(title="Sahaab Client Review Email Error")

    return {
        "revision": rev.name,
        "token": token,
        "review_url": review_url,
        "status": updates.get("status") or rev.status,
        "emailed": emailed,
    }


def _load_revision_by_token(token: str):
    clean = (token or "").strip()
    if len(clean) < 16:
        return None
    name = frappe.db.get_value("Sahaab Design Revision", {"review_token": clean}, "name")
    if not name:
        return None
    return frappe.get_doc("Sahaab Design Revision", name)


@frappe.whitelist(allow_guest=True)
def get_public_review_payload(token: str) -> dict:
    """Return safe client-facing 3D review payload for /review?token=... (no internal costs leaked)."""
    rev = _load_revision_by_token(token)
    if not rev:
        frappe.throw(_("This 3D review link is invalid or has expired."), frappe.DoesNotExistError)

    proj = frappe.get_doc("Interior Design Project", rev.design_project)
    company = proj.company or frappe.db.get_single_value("Global Defaults", "default_company") or "Sahaab Studio"
    currency = (
        frappe.db.get_value("Company", company, "default_currency")
        or frappe.db.get_single_value("Global Defaults", "default_currency")
        or "USD"
    )

    # Show linked quotation total if available, otherwise estimated client value (with studio markup)
    quote_total = flt(proj.get("estimated_value") or 0)
    if proj.get("quotation") and frappe.db.exists("Quotation", proj.quotation):
        quote_total = flt(frappe.db.get_value("Quotation", proj.quotation, "grand_total") or quote_total)
    if quote_total <= 0 and flt(rev.estimated_material_cost) > 0:
        quote_total = round(flt(rev.estimated_material_cost) * 1.45, 2)

    materials = frappe.get_all(
        "Material Finish Profile",
        fields=["material_code", "material_name", "category", "hex_color", "roughness", "metalness", "opacity"],
        limit_page_length=80,
        ignore_permissions=True,
    )

    # Extract unique finish codes referenced by the revision
    used_codes = set()
    try:
        for row in json.loads(rev.cutlist_json or "[]"):
            if row.get("material_profile"):
                used_codes.add(row["material_profile"])
    except Exception:
        pass
    used_finishes = [m for m in materials if m["material_code"] in used_codes] or materials[:4]

    audit_meta = {}
    try:
        audit_meta = json.loads(rev.get("client_approval_meta") or "{}")
    except Exception:
        pass

    return {
        "studio_name": company,
        "currency": currency,
        "project_code": proj.name,
        "project_title": proj.design_title or proj.name,
        "design_category": proj.design_category or "Staircase",
        "revision_name": rev.name,
        "revision_number": rev.revision_number,
        "revision_label": rev.revision_label or f"Rev {rev.revision_number:02d}",
        "status": rev.status,
        "part_count": rev.part_count,
        "bbox_length_mm": round(flt(rev.bbox_length_mm)),
        "bbox_width_mm": round(flt(rev.bbox_width_mm)),
        "bbox_height_mm": round(flt(rev.bbox_height_mm)),
        "board_area_sqm": round(flt(rev.board_area_sqm), 2),
        "glass_area_sqm": round(flt(rev.glass_area_sqm), 2),
        "steel_length_m": round(flt(rev.steel_length_m), 2),
        "estimated_client_total": round(quote_total, 2),
        "scene_json": rev.scene_json or "[]",
        "parametric_spec_json": rev.parametric_spec_json or "{}",
        "materials": materials,
        "used_finishes": used_finishes,
        "approved_by_client": rev.get("approved_by_client") or "",
        "approved_on": str(rev.get("approved_on") or ""),
        "client_signature_name": rev.get("client_signature_name") or "",
        "client_review_notes": rev.get("client_review_notes") or "",
        "verification_code": audit_meta.get("revision_hash") or _revision_sha256(rev),
    }


@frappe.whitelist(allow_guest=True, methods=["POST"])
def submit_client_review(
    token: str,
    action: str = "approve",
    signer_name: str = "",
    notes: str = "",
) -> dict:
    """Process client 3D revision approval & e-signature or change request from /review."""
    rev = _load_revision_by_token(token)
    if not rev:
        frappe.throw(_("Invalid or expired review link."), frappe.DoesNotExistError)

    act = (action or "approve").strip().lower()
    signer = (signer_name or "").strip()
    clean_notes = (notes or "").strip()[:2000]

    if act == "approve":
        if len(signer) < 2:
            frappe.throw(_("Please enter your full name to electronically sign and approve this revision."))
        now_ts = now_datetime()
        rev_hash = _revision_sha256(rev)
        req = getattr(frappe.local, "request", None)
        client_ip = getattr(frappe.local, "request_ip", "") or (req.remote_addr if req else "")
        ua = (req.headers.get("User-Agent", "")[:180] if req and getattr(req, "headers", None) else "")
        audit = {
            "signed_by": signer,
            "signed_at": str(now_ts),
            "ip": str(client_ip),
            "user_agent": ua,
            "revision_hash": rev_hash,
        }
        frappe.db.set_value(
            "Sahaab Design Revision",
            rev.name,
            {
                "status": "Client Approved",
                "approved_by_client": signer,
                "approved_on": now_ts,
                "client_signature_name": signer,
                "client_review_notes": clean_notes,
                "client_approval_meta": json.dumps(audit),
            },
            update_modified=True,
        )
        frappe.db.set_value(
            "Interior Design Project",
            rev.design_project,
            {"status": "Client Approved"},
            update_modified=True,
        )
        frappe.db.commit()

        # Notify studio designer via outgoing Resend SMTP if configured
        proj = frappe.get_doc("Interior Design Project", rev.design_project)
        recipient = proj.get("lead_designer") or proj.owner
        if recipient and "@" in str(recipient):
            try:
                frappe.sendmail(
                    recipients=[recipient],
                    subject=_("Client Approved & E-Signed: {0} ({1})").format(
                        proj.design_title or proj.name, rev.revision_label or rev.name
                    ),
                    message=_(
                        "<p><b>{0}</b> electronically signed and approved <b>{1}</b> ({2}).</p>"
                        "<p><b>Verification Hash:</b> <code>{3}</code></p>"
                        "<p><b>Notes:</b> {4}</p>"
                    ).format(
                        frappe.utils.escape_html(signer),
                        frappe.utils.escape_html(proj.design_title or proj.name),
                        frappe.utils.escape_html(rev.revision_label or rev.name),
                        rev_hash,
                        frappe.utils.escape_html(clean_notes or "None"),
                    ),
                    now=True,
                )
            except Exception:
                pass

        return {
            "ok": True,
            "status": "Client Approved",
            "approved_by_client": signer,
            "approved_on": str(now_ts),
            "verification_code": rev_hash,
        }

    # Change request path
    if not clean_notes:
        frappe.throw(_("Please add a brief note describing the changes you would like."))
    frappe.db.set_value(
        "Sahaab Design Revision",
        rev.name,
        {
            "status": "Submitted for Review",
            "client_review_notes": f"{signer + ': ' if signer else ''}{clean_notes}",
        },
        update_modified=True,
    )
    frappe.db.commit()
    return {"ok": True, "status": "Submitted for Review", "notes_saved": True}
