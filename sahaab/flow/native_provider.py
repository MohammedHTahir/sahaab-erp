"""Provision Frappe's native Flow DeepSeek connection from platform-managed configuration.

The provider key is stored only in Flow Provider's encrypted Password field and is
never exposed to browser code, API responses, or logs.
"""

from __future__ import annotations

import frappe

PROVIDER = "deepseek"
DEFAULT_MODEL = "deepseek-chat"
DEFAULT_BASE_URL = "https://api.deepseek.com"


def ensure_native_deepseek() -> str | None:
    """Idempotently create/update the native DeepSeek Flow Provider and Chat Model."""
    config = frappe.conf or {}
    api_key = config.get("sahaab_deepseek_api_key") or config.get("medflow_deepseek_api_key")
    if not api_key:
        return None

    model_id = (
        config.get("sahaab_deepseek_flow_model")
        or config.get("medflow_deepseek_flow_model")
        or DEFAULT_MODEL
    ).strip()
    base_url = (
        config.get("sahaab_deepseek_base_url")
        or config.get("medflow_deepseek_base_url")
        or DEFAULT_BASE_URL
    ).strip().rstrip("/")

    if not model_id:
        model_id = DEFAULT_MODEL

    provider_name = frappe.db.get_value("Flow Provider", {"provider": PROVIDER}, "name")
    if provider_name:
        provider = frappe.get_doc("Flow Provider", provider_name)
    else:
        provider = frappe.get_doc({"doctype": "Flow Provider", "provider": PROVIDER})

    provider.enabled = 1
    provider.api_key = api_key
    provider.base_url = base_url
    provider.save(ignore_permissions=True)

    canonical_model_id = model_id if model_id.startswith(f"{PROVIDER}/") else f"{PROVIDER}/{model_id}"
    model_candidates = [canonical_model_id] if canonical_model_id == model_id else [canonical_model_id, model_id]
    model_name = frappe.db.get_value(
        "Flow Model",
        {"provider": PROVIDER, "model_id": ("in", model_candidates)},
        "name",
        order_by="creation asc",
    )
    if model_name:
        model = frappe.get_doc("Flow Model", model_name)
        changed = False
        if not model.enabled:
            model.enabled = 1
            changed = True
        if model.embedding:
            model.embedding = 0
            changed = True
        if model.base_url:
            model.base_url = None
            changed = True
        if model.api_key:
            model.api_key = None
            changed = True
        if changed:
            model.save(ignore_permissions=True)
        return model.name

    title = "Sahaab DeepSeek"
    if frappe.db.exists("Flow Model", title):
        title = f"{title} ({model_id})"
    model = frappe.get_doc({
        "doctype": "Flow Model",
        "title": title,
        "provider": PROVIDER,
        "model_id": model_id,
        "enabled": 1,
        "embedding": 0,
    })
    model.insert(ignore_permissions=True)
    return model.name
