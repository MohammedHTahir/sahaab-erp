"""Frappe v16 permission hooks for Sahaab studio DocTypes (always accept ptype=None and return bool)."""

from __future__ import annotations

import frappe


def has_studio_permission(doc, ptype=None, user=None) -> bool:
    user = user or frappe.session.user
    if not user or user == "Guest":
        return False
    roles = set(frappe.get_roles(user))
    if roles & {"System Manager", "Administrator", "Sahaab Studio Manager"}:
        return True
    if roles & {"Sahaab Interior Designer", "Sahaab Fabrication Engineer"}:
        return ptype != "delete"
    if "Sahaab Site Installer" in roles:
        return ptype in {None, "read", "write", "print", "email"}
    return False
