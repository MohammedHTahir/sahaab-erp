"""Managed native Frappe Flow API overrides for Sahaab Studio AI (Ctrl+I side panel)."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.flow.api import api as flow_api

from sahaab.flow.agents import SAHAAB_AGENT_NAME, sync_flow_configuration

MANAGED_DOCTYPES = ("Flow Provider", "Flow Model", "Flow Agent", "Flow Settings")


def _managed_agent():
    if not frappe.db.exists("Flow Agent", SAHAAB_AGENT_NAME):
        sync_flow_configuration()
    if not frappe.db.exists("Flow Agent", SAHAAB_AGENT_NAME):
        frappe.throw(_("Sahaab AI is not configured for this workspace yet."), frappe.PermissionError)

    agent = frappe.get_doc("Flow Agent", SAHAAB_AGENT_NAME)
    if not agent.enabled or not agent.model or not frappe.db.exists("Flow Model", agent.model):
        frappe.throw(_("Sahaab AI is not enabled for this workspace."), frappe.PermissionError)
    model = frappe.get_doc("Flow Model", agent.model)
    if not model.enabled:
        frappe.throw(_("Sahaab AI model is disabled."), frappe.PermissionError)

    frappe.has_permission("Flow Agent", "read", agent.name, throw=True)
    frappe.has_permission("Flow Model", "read", model.name, throw=True)
    return agent, model


def _hide_admin_permissions(payload):
    permissions = payload.get("permissions") or {}
    for doctype in MANAGED_DOCTYPES:
        permissions[doctype] = []
    payload["permissions"] = permissions
    return payload


@frappe.whitelist()
def boot():
    payload = flow_api.boot()
    try:
        agent, model = _managed_agent()
    except frappe.PermissionError:
        payload.update({"agents": [], "models": [], "default_agent": None, "providers": [], "site_key": False})
        return _hide_admin_permissions(payload)

    agents = [row for row in payload.get("agents", []) if row.name == agent.name]
    models = [row for row in payload.get("models", []) if row.name == model.name]

    for row in agents:
        row.title = "Sahaab AI"
    for row in models:
        row.title = "Sahaab AI"
        row.provider = "Sahaab"

    payload.update({
        "agents": agents,
        "models": models,
        "default_agent": agent.name if agents and models else None,
        "providers": [],
        "site_key": False,
    })
    return _hide_admin_permissions(payload)


@frappe.whitelist(methods=["POST"])
def create_session(agent=None, model=None, title=None, approval_mode=None):
    managed_agent, _managed_model = _managed_agent()
    return flow_api.create_session(
        agent=managed_agent.name,
        model=None,
        title=title,
        approval_mode=approval_mode,
    )


@frappe.whitelist(methods=["POST"])
def set_model(session: str, model: str):
    doc = frappe.get_doc("Flow Session", session)
    frappe.has_permission("Flow Session", "write", doc, throw=True)
    agent, managed_model = _managed_agent()
    if doc.agent != agent.name or model != managed_model.name:
        frappe.throw(_("The Sahaab AI model is managed centrally."), frappe.PermissionError)
    return {"model": managed_model.name}


@frappe.whitelist()
def list_sessions(query=None, limit=20, before=None):
    rows = flow_api.list_sessions(query=query, limit=limit, before=before)
    return [row for row in rows if row.agent == SAHAAB_AGENT_NAME]


@frappe.whitelist()
def session(session: str):
    doc = frappe.get_doc("Flow Session", session)
    frappe.has_permission("Flow Session", "read", doc, throw=True)
    if doc.agent != SAHAAB_AGENT_NAME:
        frappe.throw(_("This conversation is not available in Sahaab AI."), frappe.PermissionError)
    return flow_api.session(session)
