"""Resend Transactional Email Service & Architectural Branded Templates for Sahaab."""

from __future__ import annotations

import html as html_lib
import json
import logging
from urllib.error import HTTPError, URLError
from urllib.request import Request as UrlRequest, urlopen

from .config import PLANS, Settings

logger = logging.getLogger("sahaab.email")

RESEND_API_URL = "https://api.resend.com/emails"
RTL_LANGS = {"ar", "fa", "he", "ur"}


def _esc(val: str) -> str:
    return html_lib.escape(str(val or ""), quote=True)


def _render_shell(
    *,
    kicker: str,
    title: str,
    body_html: str,
    cta_label: str = "",
    cta_url: str = "",
    footer_note: str = "Sahaab Studio OS · 3D Stair & Furniture CAD + Interior ERP · sahaab.app",
    lang: str = "en",
) -> str:
    is_rtl = (lang or "en").lower().split("-")[0].split("_")[0] in RTL_LANGS
    direction = "rtl" if is_rtl else "ltr"
    align = "right" if is_rtl else "left"
    cta_block = ""
    if cta_label and cta_url:
        cta_block = (
            f'<div style="margin:26px 0 8px">'
            f'<a href="{_esc(cta_url)}" style="display:inline-block;padding:12px 24px;'
            f'border-radius:999px;background:#181715;color:#ffffff;text-decoration:none;'
            f'font-size:14px;font-weight:600;letter-spacing:0.01em">{_esc(cta_label)}</a>'
            f"</div>"
        )
    return f"""<!doctype html>
<html lang="{_esc(lang or 'en')}" dir="{direction}">
<body style="margin:0;padding:0;background:#faf9f6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Roboto,sans-serif;color:#181715;direction:{direction}">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#faf9f6;padding:32px 16px">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:580px;background:#ffffff;border:1px solid #e6e1d7;border-radius:18px;overflow:hidden;text-align:{align}">
          <tr>
            <td style="padding:22px 28px;border-bottom:1px solid #efeae0;background:#f7f4ee">
              <span style="font-size:16px;font-weight:700;letter-spacing:-0.02em;color:#181715">sahaab</span>
              <span style="margin:0 8px;color:#c9c1b2">·</span>
              <span style="font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;color:#8c5327">{_esc(kicker)}</span>
            </td>
          </tr>
          <tr>
            <td style="padding:28px">
              <h1 style="margin:0 0 14px;font-size:22px;line-height:1.3;font-weight:600;color:#181715">{_esc(title)}</h1>
              <div style="font-size:14.5px;line-height:1.65;color:#4a463f">{body_html}</div>
              {cta_block}
            </td>
          </tr>
          <tr>
            <td style="padding:16px 28px;background:#faf9f6;border-top:1px solid #efeae0;font-size:12px;color:#8a847a">
              {_esc(footer_note)}
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def send_resend_email(
    settings: Settings,
    *,
    to: str | list[str],
    subject: str,
    html: str,
    text: str = "",
    reply_to: str = "",
    tags: list[dict[str, str]] | None = None,
) -> dict:
    """Send a transactional email via Resend REST API. Never raises on missing key or transient HTTP error."""
    if not settings.resend_api_key:
        return {"sent": False, "skipped": True, "reason": "RESEND_API_KEY not configured"}

    recipients = [to] if isinstance(to, str) else [r for r in to if r]
    if not recipients:
        return {"sent": False, "skipped": True, "reason": "No recipients"}

    payload: dict = {
        "from": settings.resend_from_email,
        "to": recipients,
        "subject": subject,
        "html": html,
    }
    if text:
        payload["text"] = text
    if reply_to or settings.resend_reply_to:
        payload["reply_to"] = reply_to or settings.resend_reply_to
    if tags:
        payload["tags"] = tags

    req = UrlRequest(
        RESEND_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.resend_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "SahaabControlPlane/1.1",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {"sent": True, "id": data.get("id", "")}
    except HTTPError as exc:
        err = ""
        try:
            err = exc.read().decode("utf-8")[:240]
        except Exception:
            pass
        logger.warning("Resend API error (%s): %s", exc.code, err)
        return {"sent": False, "error": f"HTTP {exc.code}: {err}"}
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        logger.warning("Resend transport error: %s", exc)
        return {"sent": False, "error": str(exc)[:200]}


def send_workspace_ready_email(
    settings: Settings,
    *,
    owner_name: str,
    owner_email: str,
    studio_name: str,
    slug: str,
    plan_code: str,
    trial_ends_on: str,
    language: str = "en",
) -> dict:
    workspace_url = f"https://{slug}.{settings.base_domain}"
    setup_url = f"{workspace_url}/setup"
    plan_name = (PLANS.get(plan_code) or {}).get("name", plan_code.title())
    lang_short = (language or "en").lower().split("-")[0].split("_")[0]

    if lang_short == "ar":
        kicker = "مساحة العمل جاهزة"
        subject = f"مساحة عمل {studio_name} جاهزة على Sahaab"
        title = f"مرحباً {owner_name} — استوديوك السحابي جاهز الآن"
        cta = "افتح مساحة عمل Sahaab ←"
        body_html = (
            f"<p>تم إنشاء مساحة عمل <strong>{_esc(studio_name)}</strong> بقاعدة بيانات مستقلة بنجاح.</p>"
            f'<div style="background:#faf9f6;border:1px solid #e6e1d7;border-radius:12px;padding:14px 16px;margin:16px 0">'
            f"<div><strong>رابط الاستوديو:</strong> <a href=\"{_esc(workspace_url)}\">{_esc(workspace_url)}</a></div>"
            f"<div><strong>البريد المسجل:</strong> {_esc(owner_email)}</div>"
            f"<div><strong>الباقة التجريبية:</strong> {_esc(plan_name)} (تنتهي في {_esc(trial_ends_on)})</div>"
            f"</div>"
            f"<p>ابدأ بمعالج الإعداد السريع لتفعيل مشروع فيلا تجريبي بسلم ثلاثي الأبعاد، أو ابدأ مباشرة في استوديو CAD ثلاثي الأبعاد.</p>"
        )
    elif lang_short == "fr":
        kicker = "Espace Studio Prêt"
        subject = f"Votre espace {studio_name} est prêt sur Sahaab"
        title = f"Bienvenue {owner_name} — votre studio Sahaab est en ligne"
        cta = "Ouvrir votre espace Sahaab →"
        body_html = (
            f"<p>Votre espace isolé pour <strong>{_esc(studio_name)}</strong> est provisionné et prêt à l'emploi.</p>"
            f'<div style="background:#faf9f6;border:1px solid #e6e1d7;border-radius:12px;padding:14px 16px;margin:16px 0">'
            f"<div><strong>URL du studio :</strong> <a href=\"{_esc(workspace_url)}\">{_esc(workspace_url)}</a></div>"
            f"<div><strong>Compte administrateur :</strong> {_esc(owner_email)}</div>"
            f"<div><strong>Essai 14 jours :</strong> {_esc(plan_name)} (jusqu'au {_esc(trial_ends_on)})</div>"
            f"</div>"
            f"<p>Lancez l'assistant de configuration pour importer vos matériaux ou explorer notre escalier 3D de démonstration.</p>"
        )
    else:
        kicker = "Workspace Ready"
        subject = f"Your {studio_name} workspace is ready on Sahaab"
        title = f"Welcome {owner_name} — your Sahaab studio is live"
        cta = "Open Your Sahaab Workspace →"
        body_html = (
            f"<p>Your isolated cloud workspace for <strong>{_esc(studio_name)}</strong> has been provisioned and is ready to use.</p>"
            f'<div style="background:#faf9f6;border:1px solid #e6e1d7;border-radius:12px;padding:14px 16px;margin:16px 0">'
            f"<div><strong>Workspace URL:</strong> <a href=\"{_esc(workspace_url)}\">{_esc(workspace_url)}</a></div>"
            f"<div><strong>Admin Email:</strong> {_esc(owner_email)}</div>"
            f"<div><strong>14-Day Free Trial:</strong> {_esc(plan_name)} (ends {_esc(trial_ends_on)})</div>"
            f"</div>"
            f"<p>Complete the 10-second Studio Setup Wizard to pick your currency & units, explore the sample villa staircase in Browser 3D CAD, or import your AutoCAD .DXF/.DWG drawings.</p>"
        )

    html = _render_shell(kicker=kicker, title=title, body_html=body_html, cta_label=cta, cta_url=setup_url, lang=language)
    text = f"{title}\nWorkspace: {workspace_url}\nSetup: {setup_url}\nPlan: {plan_name} (trial ends {trial_ends_on})"
    return send_resend_email(
        settings,
        to=owner_email,
        subject=subject,
        html=html,
        text=text,
        tags=[{"name": "category", "value": "workspace_ready"}],
    )


def send_contact_inquiry_emails(
    settings: Settings,
    *,
    name: str,
    email: str,
    company: str,
    message: str,
    language: str = "en",
) -> dict:
    # 1. Notify Sahaab sales/engineering inbox with Reply-To set to the prospect
    internal_body = (
        f"<p>New studio inquiry submitted from <strong>sahaab.app/contact</strong>:</p>"
        f'<div style="background:#faf9f6;border:1px solid #e6e1d7;border-radius:12px;padding:14px 16px;margin:14px 0">'
        f"<div><strong>Name:</strong> {_esc(name)}</div>"
        f"<div><strong>Email:</strong> {_esc(email)}</div>"
        f"<div><strong>Studio / Company:</strong> {_esc(company or '—')}</div>"
        f"<div><strong>Language:</strong> {_esc(language or 'en')}</div>"
        f"</div>"
        f'<div style="white-space:pre-wrap;background:#ffffff;border-left:3px solid #8c5327;padding:10px 14px;margin-top:12px">{_esc(message)}</div>'
    )
    internal_html = _render_shell(
        kicker="New Contact Inquiry",
        title=f"Studio inquiry from {name}",
        body_html=internal_body,
        cta_label=f"Reply to {name}",
        cta_url=f"mailto:{email}",
        lang="en",
    )
    internal_res = send_resend_email(
        settings,
        to=settings.support_email,
        subject=f"[Sahaab Inquiry] {name}" + (f" — {company}" if company else ""),
        html=internal_html,
        text=f"From: {name} <{email}>\nCompany: {company}\n\n{message}",
        reply_to=email,
        tags=[{"name": "category", "value": "contact_internal"}],
    )

    # 2. Instant confirmation email to the prospect
    ack_body = (
        f"<p>Hi {_esc(name)},</p>"
        f"<p>Thanks for reaching out to Sahaab. Our CAD & studio ERP engineering team has received your message and will reply within 1 business day.</p>"
        f"<p style=\"color:#706b62;font-size:13px\">In the meantime, you can spin up a free 14-day isolated studio workspace anytime.</p>"
    )
    ack_html = _render_shell(
        kicker="Inquiry Received",
        title="We received your message",
        body_html=ack_body,
        cta_label="Start 14-Day Free Trial →",
        cta_url=f"https://{settings.base_domain}/start-trial",
        lang=language,
    )
    ack_res = send_resend_email(
        settings,
        to=email,
        subject="We received your Sahaab Studio inquiry",
        html=ack_html,
        text=f"Hi {name}, thanks for reaching out to Sahaab. Our team will reply within 1 business day.",
        tags=[{"name": "category", "value": "contact_ack"}],
    )
    return {"internal": internal_res, "ack": ack_res}


def send_billing_lifecycle_email(
    settings: Settings,
    *,
    event_kind: str,
    owner_name: str,
    owner_email: str,
    studio_name: str,
    slug: str,
    plan_code: str,
    billing_cycle: str = "month",
    current_period_end: str = "",
    language: str = "en",
) -> dict:
    if not owner_email:
        return {"sent": False, "skipped": True, "reason": "No owner_email"}
    billing_url = f"https://{slug}.{settings.base_domain}/desk/sahaab/subscription-billing"
    plan = PLANS.get(plan_code) or PLANS["workshop"]
    cycle_label = "Annual" if billing_cycle == "year" else "Monthly"

    if event_kind == "activated":
        subject = f"{studio_name} upgraded to Sahaab {plan['name']}"
        kicker = "Subscription Active"
        title = f"Your {plan['name']} plan is now active"
        cta = "Open Subscription & Billing →"
        body_html = (
            f"<p>Hi {_esc(owner_name or 'there')},</p>"
            f"<p>Thank you! Your workspace <strong>{_esc(studio_name)}</strong> is now active on <strong>{_esc(plan['name'])} ({cycle_label})</strong>.</p>"
            f'<div style="background:#faf9f6;border:1px solid #e6e1d7;border-radius:12px;padding:14px 16px;margin:14px 0">'
            f"<div><strong>Studio Seats:</strong> Up to {plan['max_users']} users</div>"
            f"<div><strong>Design Projects:</strong> Up to {plan['max_projects']} active projects</div>"
            + (f"<div><strong>Current Period Ends:</strong> {_esc(current_period_end)}</div>" if current_period_end else "")
            + "</div>"
            f"<p>You can download VAT invoices, update payment cards, or manage your subscription anytime from Subscription &amp; Billing inside Desk.</p>"
        )
    elif event_kind == "past_due":
        provider_label = "Whop" if getattr(settings, "billing_provider", "whop") == "whop" else "Paddle"
        subject = f"Action needed: Payment past due for {studio_name}"
        kicker = "Payment Attention"
        title = "Please update your payment method"
        cta = "Update Payment Method →"
        body_html = (
            f"<p>Hi {_esc(owner_name or 'there')},</p>"
            f"<p>{provider_label} was unable to process the latest renewal payment for <strong>{_esc(studio_name)}</strong> ({_esc(slug)}.{_esc(settings.base_domain)}).</p>"
            f"<p>Open Subscription &amp; Billing and click <strong>Manage Billing &amp; Invoices</strong> to update your card and avoid any interruption to creating new projects.</p>"
        )
    else:
        subject = f"Subscription cancelled for {studio_name}"
        kicker = "Subscription Cancelled"
        title = "Your Sahaab subscription has been cancelled"
        cta = "Reactivate Workspace →"
        body_html = (
            f"<p>Hi {_esc(owner_name or 'there')},</p>"
            f"<p>This confirms that the subscription for <strong>{_esc(studio_name)}</strong> ({_esc(slug)}.{_esc(settings.base_domain)}) has been cancelled.</p>"
            f"<p>Your existing CAD revisions, cutlists, and records remain intact — you can reactivate any plan whenever your studio is ready.</p>"
        )

    html = _render_shell(kicker=kicker, title=title, body_html=body_html, cta_label=cta, cta_url=billing_url, lang=language)
    return send_resend_email(
        settings,
        to=owner_email,
        subject=subject,
        html=html,
        text=f"{title}\nWorkspace: {billing_url}",
        tags=[{"name": "category", "value": f"billing_{event_kind}"}],
    )
