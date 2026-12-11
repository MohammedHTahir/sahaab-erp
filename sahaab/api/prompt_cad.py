"""Prompt-to-3D Parametric CAD Generator powered by DeepSeek (with deterministic architectural fallback)."""

from __future__ import annotations

import json
import math
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import frappe
from frappe import _
from frappe.utils import cint, flt

VALID_PRESETS = {
    "stair_straight",
    "stair_l_shape",
    "stair_u_shape",
    "stair_spiral",
    "dining_table",
    "cabinet_wardrobe",
    "wall_slats",
}

PRESET_DEFAULTS = {
    "stair_straight": {
        "floor_height_mm": 3000,
        "horizontal_run_mm": 4200,
        "width_mm": 1050,
        "risers": 16,
        "tread_thickness_mm": 40,
        "support_system": "side_stringers",
        "glass_sides": "both",
        "tread_material": "MAT-OAK-40",
        "steel_material": "MAT-STEEL-BLK",
        "glass_material": "MAT-GLASS-15",
    },
    "stair_l_shape": {
        "floor_height_mm": 3100,
        "width_mm": 1050,
        "risers": 16,
        "tread_thickness_mm": 40,
        "tread_material": "MAT-OAK-40",
        "steel_material": "MAT-STEEL-BLK",
        "glass_material": "MAT-GLASS-15",
    },
    "stair_u_shape": {
        "floor_height_mm": 3200,
        "width_mm": 1000,
        "risers": 16,
        "tread_thickness_mm": 40,
        "tread_material": "MAT-WALNUT-32",
        "steel_material": "MAT-STEEL-BLK",
        "glass_material": "MAT-GLASS-15",
    },
    "stair_spiral": {
        "floor_height_mm": 3000,
        "width_mm": 950,
        "risers": 15,
        "total_angle_deg": 300,
        "tread_thickness_mm": 40,
        "tread_material": "MAT-OAK-40",
        "steel_material": "MAT-BRASS-BR",
    },
    "dining_table": {
        "length_mm": 2800,
        "width_mm": 1100,
        "height_mm": 750,
        "top_thickness_mm": 42,
        "top_material": "MAT-WALNUT-32",
        "base_material": "MAT-STEEL-BLK",
    },
    "cabinet_wardrobe": {
        "length_mm": 2400,
        "height_mm": 2400,
        "depth_mm": 600,
        "bays": 4,
        "shelves": 4,
        "body_material": "MAT-MDF-18",
        "door_material": "MAT-OAK-40",
    },
    "wall_slats": {
        "length_mm": 3200,
        "height_mm": 2700,
        "slat_width_mm": 38,
        "slat_depth_mm": 28,
        "slat_gap_mm": 22,
        "slat_material": "MAT-OAK-40",
    },
}


def _extract_mm(text: str, patterns: list[str]) -> float | None:
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if not m:
            continue
        raw = float(m.group(1).replace(",", ""))
        unit = (m.group(2) or "mm").lower()
        if unit in ("m", "meter", "meters", "metre", "metres"):
            return raw * 1000.0
        if unit == "cm":
            return raw * 10.0
        if unit in ("in", "inch", "inches"):
            return raw * 25.4
        return raw
    return None


def _detect_material(text: str, default_code: str) -> str:
    low = text.lower()
    if any(k in low for k in ("walnut", "جوز", "noyer", "nussbaum")):
        return "MAT-WALNUT-32"
    if any(k in low for k in ("oak", "بلوط", "chêne", "eiche")):
        return "MAT-OAK-40"
    if any(k in low for k in ("marble", "travertine", "stone", "رخام", "marbre")):
        return "MAT-MARBLE-20"
    if any(k in low for k in ("brass", "gold", "نحاس", "laiton")):
        return "MAT-BRASS-BR"
    if any(k in low for k in ("mdf", "lacquer", "white")):
        return "MAT-MDF-18"
    return default_code


def _deterministic_parse(prompt: str) -> dict:
    low = (prompt or "").lower()

    # 1. Detect preset
    if any(k in low for k in ("wardrobe", "cabinet", "closet", "خزانة", "دولاب", "armoire")):
        preset = "cabinet_wardrobe"
    elif any(k in low for k in ("table", "desk", "island", "طاولة", "مكتب")):
        preset = "dining_table"
    elif any(k in low for k in ("slat", "wall panel", "acoustic", "fluted wall", "شرائح", "تجليد")):
        preset = "wall_slats"
    elif any(k in low for k in ("spiral", "helical", "حلزوني", "colimaçon")):
        preset = "stair_spiral"
    elif any(k in low for k in ("u-shape", "u shape", "half-turn", "half turn", "حرف u")):
        preset = "stair_u_shape"
    elif any(k in low for k in ("l-shape", "l shape", "quarter-turn", "quarter turn", "حرف l")):
        preset = "stair_l_shape"
    else:
        preset = "stair_straight"

    spec = dict(PRESET_DEFAULTS[preset])

    # 2. Extract markup %
    markup = 45.0
    mk = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:markup|margin|profit)?", low)
    if mk and any(k in low for k in ("markup", "margin", "quote", "profit", "هامش")):
        markup = max(0.0, min(300.0, float(mk.group(1))))

    # 3. Extract dimensions & finishes
    if preset.startswith("stair_"):
        h = _extract_mm(low, [
            r"(?:height|rise|ceiling|floor[- ]to[- ]floor|tall|ارتفاع)\s*(?:of|:)?\s*([\d,\.]+)\s*(mm|cm|m|meters?|metres?|in|inch(?:es)?)?",
            r"([\d,\.]+)\s*(mm|cm|m|meters?|metres?)\s*(?:tall|high|ceiling|rise|floor|u-shape|l-shape|straight|spiral)",
            r"\b([\d,\.]+)\s*(mm|m|meters?|metres?)\b",
        ])
        if h and 2000 <= h <= 5000:
            spec["floor_height_mm"] = int(round(h))
            # Pick Blondel-comfortable riser count (~185mm ideal rise)
            spec["risers"] = max(8, min(24, int(round(spec["floor_height_mm"] / 185.0))))

        run = _extract_mm(low, [
            r"(?:run|span|length|طول)\s*(?:of|:)?\s*([\d,\.]+)\s*(mm|cm|m|meters?|metres?)",
        ])
        if run and "horizontal_run_mm" in spec and 2400 <= run <= 7000:
            spec["horizontal_run_mm"] = int(round(run))

        w = _extract_mm(low, [
            r"(?:width|wide|عرض)\s*(?:of|:)?\s*([\d,\.]+)\s*(mm|cm|m|meters?|metres?)",
            r"([\d,\.]+)\s*(mm|cm)\s*(?:wide|width)",
        ])
        if w and 700 <= w <= 1900:
            spec["width_mm"] = int(round(w))

        rm = re.search(r"(\d{1,2})\s*(?:steps?|risers?|treads?|درج)", low)
        if rm:
            spec["risers"] = max(8, min(24, int(rm.group(1))))

        if "central spine" in low or "mono stringer" in low:
            spec["support_system"] = "central_spine"
        elif "cantilever" in low or "floating" in low:
            spec["support_system"] = "individual_supports"

        if "no glass" in low or "open" in low:
            if "glass_sides" in spec:
                spec["glass_sides"] = "none"
        elif "left glass" in low:
            if "glass_sides" in spec:
                spec["glass_sides"] = "left"
        elif "right glass" in low:
            if "glass_sides" in spec:
                spec["glass_sides"] = "right"

        spec["tread_material"] = _detect_material(low, spec.get("tread_material", "MAT-OAK-40"))
        if any(k in low for k in ("brass", "gold", "نحاس")):
            spec["steel_material"] = "MAT-BRASS-BR"
    elif preset == "dining_table":
        L = _extract_mm(low, [
            r"(?:length|long|طول)\s*(?:of|:)?\s*([\d,\.]+)\s*(mm|cm|m|meters?|metres?)",
            r"([\d,\.]+)\s*(mm|cm|m|meters?|metres?)\s*(?:long|oak|walnut|dining|conference|table)",
        ])
        if L and 1200 <= L <= 5000:
            spec["length_mm"] = int(round(L))
        W = _extract_mm(low, [
            r"(?:width|wide|عرض)\s*(?:of|:)?\s*([\d,\.]+)\s*(mm|cm|m|meters?|metres?)",
            r"([\d,\.]+)\s*(mm|cm)\s*(?:wide|width)",
        ])
        if W and 700 <= W <= 1800:
            spec["width_mm"] = int(round(W))
        spec["top_material"] = _detect_material(low, "MAT-WALNUT-32")
        if "brass" in low:
            spec["base_material"] = "MAT-BRASS-BR"
    elif preset == "cabinet_wardrobe":
        L = _extract_mm(low, [
            r"(?:width|wide|length|عرض)\s*(?:of|:)?\s*([\d,\.]+)\s*(mm|cm|m|meters?|metres?)",
            r"([\d,\.]+)\s*(mm|cm|m|meters?|metres?)\s*(?:wide|width)",
        ])
        if L and 1000 <= L <= 5500:
            spec["length_mm"] = int(round(L))
        H = _extract_mm(low, [
            r"(?:height|tall|high|ارتفاع)\s*(?:of|:)?\s*([\d,\.]+)\s*(mm|cm|m|meters?|metres?)",
            r"([\d,\.]+)\s*(mm|cm|m|meters?|metres?)\s*(?:tall|high)",
        ])
        if H and 1600 <= H <= 3200:
            spec["height_mm"] = int(round(H))
        bm = re.search(r"(\d)\s*[- ]?(?:bay|door|module)", low)
        if bm:
            spec["bays"] = max(2, min(6, int(bm.group(1))))
        sm = re.search(r"(\d)\s*shelves?", low)
        if sm:
            spec["shelves"] = max(2, min(7, int(sm.group(1))))
        spec["door_material"] = _detect_material(low, "MAT-OAK-40")
    elif preset == "wall_slats":
        L = _extract_mm(low, [
            r"(?:width|wide|length|span|عرض|طول)\s*(?:of|:)?\s*([\d,\.]+)\s*(mm|cm|m|meters?|metres?)",
            r"([\d,\.]+)\s*(mm|cm|m|meters?|metres?)\s*(?:wide|long|span)",
        ])
        if L and 1000 <= L <= 6500:
            spec["length_mm"] = int(round(L))
        H = _extract_mm(low, [
            r"(?:height|tall|high|ارتفاع)\s*(?:of|:)?\s*([\d,\.]+)\s*(mm|cm|m|meters?|metres?)",
            r"([\d,\.]+)\s*(mm|cm|m|meters?|metres?)\s*(?:tall|high)",
        ])
        if H and 1800 <= H <= 3800:
            spec["height_mm"] = int(round(H))
        spec["slat_material"] = _detect_material(low, "MAT-OAK-40")

    return {"preset": preset, "spec": spec, "markup_pct": markup, "engine": "deterministic"}


def _deepseek_parse(prompt: str) -> dict | None:
    """Optional DeepSeek structured JSON parser when deepseek_api_key is present in site config."""
    conf = frappe.get_site_config() or {}
    api_key = str(conf.get("sahaab_deepseek_api_key") or conf.get("medflow_deepseek_api_key") or "").strip()
    if not api_key:
        return None

    system_msg = (
        "You convert interior design & staircase prompts into strict JSON for Sahaab 3D CAD Studio. "
        "Allowed presets: stair_straight, stair_l_shape, stair_u_shape, stair_spiral, dining_table, cabinet_wardrobe, wall_slats. "
        "Allowed material codes: MAT-OAK-40, MAT-WALNUT-32, MAT-STEEL-BLK, MAT-GLASS-15, MAT-BRASS-BR, MAT-MARBLE-20, MAT-MDF-18. "
        "Return ONLY valid JSON: {\"preset\": string, \"title\": string, \"markup_pct\": number, \"spec\": object}. "
        "All dimensions MUST be in millimeters (mm)."
    )
    payload = {
        "model": "deepseek-chat",
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": prompt},
        ],
    }
    req = Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=12) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        preset = str(parsed.get("preset") or "")
        if preset not in VALID_PRESETS:
            return None
        merged = dict(PRESET_DEFAULTS[preset])
        for k, v in (parsed.get("spec") or {}).items():
            if k in merged and v is not None:
                merged[k] = v
        return {
            "preset": preset,
            "spec": merged,
            "title": str(parsed.get("title") or "").strip(),
            "markup_pct": max(0.0, min(300.0, flt(parsed.get("markup_pct") or 45.0))),
            "engine": "deepseek",
        }
    except Exception:
        return None


def parse_prompt_to_cad_spec(prompt: str, use_llm: bool = True) -> dict:
    """Convert any natural-language design prompt into a validated Sahaab 3D CAD preset + Blondel check."""
    clean_prompt = (prompt or "").strip()
    if len(clean_prompt) < 3:
        frappe.throw(_("Please describe the staircase, furniture, wardrobe, or wall slats you want to generate."))

    res = (_deepseek_parse(clean_prompt) if use_llm else None) or _deterministic_parse(clean_prompt)
    preset = res["preset"]
    spec = res["spec"]
    markup_pct = float(res.get("markup_pct") or 45.0)

    blondel = None
    if preset.startswith("stair_"):
        h = flt(spec.get("floor_height_mm") or 3000)
        risers = max(2, cint(spec.get("risers") or 16))
        run = flt(spec.get("horizontal_run_mm") or (risers - 1) * 270)
        rise = h / risers
        going = run / max(1, risers - 1)
        blondel_val = 2 * rise + going
        blondel = {
            "rise_mm": round(rise, 1),
            "going_mm": round(going, 1),
            "blondel_mm": round(blondel_val, 1),
            "pitch_deg": round(math.degrees(math.atan2(rise, max(1.0, going))), 1),
            "comfortable": 580 <= blondel_val <= 665,
        }

    pretty_labels = {
        "stair_straight": "Straight Feature Staircase",
        "stair_l_shape": "L-Shape Staircase",
        "stair_u_shape": "U-Shape Staircase",
        "stair_spiral": "Architectural Spiral Staircase",
        "dining_table": "Bespoke Dining / Conference Table",
        "cabinet_wardrobe": "Custom Modular Wardrobe",
        "wall_slats": "Acoustic Timber Wall Slats",
    }
    title = res.get("title") or pretty_labels.get(preset, "Custom 3D Design")
    qs = urlencode({"ai_preset": preset, "ai_spec": json.dumps(spec), "ai_markup": str(round(markup_pct, 1))})
    launch_url = f"/desk/sahaab/cad-studio?{qs}"

    return {
        "ok": True,
        "engine": res.get("engine", "deterministic"),
        "preset": preset,
        "title": title,
        "spec": spec,
        "markup_pct": markup_pct,
        "blondel": blondel,
        "launch_url": launch_url,
        "summary": _(
            "Configured {0} ({1}) ready to load in Browser 3D CAD Studio at {2}% quote markup."
        ).format(title, preset, round(markup_pct, 1)),
    }


@frappe.whitelist(methods=["POST"])
def generate_cad_from_prompt(prompt: str) -> dict:
    """API endpoint for the ✦ AI Prompt-to-3D bar inside Browser 3D CAD Studio."""
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)
    return parse_prompt_to_cad_spec(prompt, use_llm=True)
