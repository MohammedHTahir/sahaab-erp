"""Shared 41-language catalog, RTL detection, and user language persistence for Sahaab."""

from __future__ import annotations

import frappe

SUPPORTED_LANGUAGES: tuple[dict, ...] = (
    {"code": "en", "name": "English", "native": "English", "rtl": False},
    {"code": "ar", "name": "Arabic", "native": "العربية", "rtl": True},
    {"code": "fr", "name": "French", "native": "Français", "rtl": False},
    {"code": "es", "name": "Spanish", "native": "Español", "rtl": False},
    {"code": "de", "name": "German", "native": "Deutsch", "rtl": False},
    {"code": "pt", "name": "Portuguese", "native": "Português", "rtl": False},
    {"code": "pt_BR", "name": "Portuguese (Brazil)", "native": "Português (Brasil)", "rtl": False},
    {"code": "tr", "name": "Turkish", "native": "Türkçe", "rtl": False},
    {"code": "it", "name": "Italian", "native": "Italiano", "rtl": False},
    {"code": "nl", "name": "Dutch", "native": "Nederlands", "rtl": False},
    {"code": "ru", "name": "Russian", "native": "Русский", "rtl": False},
    {"code": "zh", "name": "Chinese (Simplified)", "native": "简体中文", "rtl": False},
    {"code": "zh_TW", "name": "Chinese (Traditional)", "native": "繁體中文", "rtl": False},
    {"code": "hi", "name": "Hindi", "native": "हिन्दी", "rtl": False},
    {"code": "id", "name": "Indonesian", "native": "Bahasa Indonesia", "rtl": False},
    {"code": "ko", "name": "Korean", "native": "한국어", "rtl": False},
    {"code": "pl", "name": "Polish", "native": "Polski", "rtl": False},
    {"code": "fa", "name": "Persian", "native": "فارسی", "rtl": True},
    {"code": "uk", "name": "Ukrainian", "native": "Українська", "rtl": False},
    {"code": "vi", "name": "Vietnamese", "native": "Tiếng Việt", "rtl": False},
    {"code": "th", "name": "Thai", "native": "ไทย", "rtl": False},
    {"code": "sv", "name": "Swedish", "native": "Svenska", "rtl": False},
    {"code": "nb", "name": "Norwegian Bokmål", "native": "Norsk bokmål", "rtl": False},
    {"code": "da", "name": "Danish", "native": "Dansk", "rtl": False},
    {"code": "fi", "name": "Finnish", "native": "Suomi", "rtl": False},
    {"code": "cs", "name": "Czech", "native": "Čeština", "rtl": False},
    {"code": "hu", "name": "Hungarian", "native": "Magyar", "rtl": False},
    {"code": "ro", "name": "Romanian", "native": "Română", "rtl": False},
    {"code": "bg", "name": "Bulgarian", "native": "Български", "rtl": False},
    {"code": "hr", "name": "Croatian", "native": "Hrvatski", "rtl": False},
    {"code": "bs", "name": "Bosnian", "native": "Bosanski", "rtl": False},
    {"code": "sl", "name": "Slovenian", "native": "Slovenščina", "rtl": False},
    {"code": "sr", "name": "Serbian", "native": "Српски", "rtl": False},
    {"code": "sr_CS", "name": "Serbian (Latin)", "native": "Srpski (Latin)", "rtl": False},
    {"code": "af", "name": "Afrikaans", "native": "Afrikaans", "rtl": False},
    {"code": "ta", "name": "Tamil", "native": "தமிழ்", "rtl": False},
    {"code": "km", "name": "Khmer", "native": "ភាសាខ្មែរ", "rtl": False},
    {"code": "my", "name": "Burmese", "native": "မြန်မာဘာသာ", "rtl": False},
    {"code": "mn", "name": "Mongolian", "native": "Монгол", "rtl": False},
    {"code": "uz", "name": "Uzbek", "native": "Oʻzbek", "rtl": False},
    {"code": "eo", "name": "Esperanto", "native": "Esperanto", "rtl": False},
)

SUPPORTED_LANGUAGE_CODES: set[str] = {item["code"] for item in SUPPORTED_LANGUAGES}
RTL_LANGUAGE_CODES: set[str] = {item["code"] for item in SUPPORTED_LANGUAGES if item["rtl"]} | {"he", "ur", "ps"}

PO_TO_FRAPPE_LANG = {"pt_BR": "pt-BR", "zh_TW": "zh-TW", "sr_CS": "sr-CS"}
FRAPPE_TO_PO_LANG = {v: k for k, v in PO_TO_FRAPPE_LANG.items()}


def normalize_frappe_lang(code: str | None) -> str:
    raw = str(code or "en").strip()
    return PO_TO_FRAPPE_LANG.get(raw, raw or "en")


def is_rtl_language(code: str | None) -> bool:
    raw = str(code or "en").strip().lower().replace("-", "_")
    base = raw.split("_", 1)[0]
    return raw in RTL_LANGUAGE_CODES or base in RTL_LANGUAGE_CODES


def get_current_language() -> str:
    return str(getattr(frappe.local, "lang", None) or "en")


def get_language_options_for_ui() -> list[dict]:
    return [
        {
            "code": normalize_frappe_lang(item["code"]),
            "po_code": item["code"],
            "name": item["name"],
            "native": item["native"],
            "native_name": item["native"],
            "rtl": item["rtl"],
        }
        for item in SUPPORTED_LANGUAGES
    ]


get_supported_languages = get_language_options_for_ui


@frappe.whitelist()
def get_languages() -> dict:
    return {
        "current": get_current_language(),
        "languages": get_language_options_for_ui(),
    }


@frappe.whitelist(methods=["POST"])
def set_user_language(language: str = "en") -> dict:
    user = getattr(frappe.session, "user", None)
    canonical = normalize_frappe_lang(language)
    if not user or user == "Guest":
        return {"updated": False, "language": canonical}
    allowed = {normalize_frappe_lang(c) for c in SUPPORTED_LANGUAGE_CODES}
    if canonical not in allowed:
        canonical = "en"
    if frappe.db.exists("Language", canonical):
        frappe.db.set_value("User", user, "language", canonical, update_modified=False)
        frappe.db.commit()
        frappe.clear_cache(user=user)
        return {"updated": True, "language": canonical}
    return {"updated": False, "language": canonical}
