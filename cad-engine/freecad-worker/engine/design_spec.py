"""Pure-Python validation shared by the API and FreeCAD macro.

All dimensional values are millimetres. This module deliberately does not import
FreeCAD so the schema can be unit-tested with ordinary CPython.
"""
from __future__ import annotations

import math
from typing import Any

SUPPORTED_FAMILIES = {"individual_supports", "side_supported"}
SUPPORTED_GLASS = {"none", "left", "right", "both"}


class DesignSpecError(ValueError):
    """Raised when a staircase specification is invalid."""


def _number(data: dict[str, Any], key: str, *, minimum: float = 0.001) -> float:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DesignSpecError(f"{key} must be a number in millimetres.")
    result = float(value)
    if not math.isfinite(result) or result < minimum:
        raise DesignSpecError(f"{key} must be finite and at least {minimum:g} mm.")
    return result


def _integer(data: dict[str, Any], key: str, *, minimum: int, maximum: int) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise DesignSpecError(f"{key} must be an integer.")
    if value < minimum or value > maximum:
        raise DesignSpecError(f"{key} must be between {minimum} and {maximum}.")
    return value


def validate_design_spec(raw: Any) -> dict[str, Any]:
    """Validate and normalize the first supported straight-stair specification."""
    if not isinstance(raw, dict):
        raise DesignSpecError("Design specification must be a JSON object.")

    family = raw.get("support_system", "individual_supports")
    if not isinstance(family, str) or family not in SUPPORTED_FAMILIES:
        raise DesignSpecError(f"support_system must be one of {sorted(SUPPORTED_FAMILIES)}.")

    glass = raw.get("glass", "both")
    if not isinstance(glass, str) or glass not in SUPPORTED_GLASS:
        raise DesignSpecError(f"glass must be one of {sorted(SUPPORTED_GLASS)}.")

    spec = {
        "schema": "sahaab.stair-design.v1",
        "shape": "straight",
        "units": "mm",
        "support_system": family,
        "glass": glass,
        "floor_height": _number(raw, "floor_height"),
        "horizontal_run": _number(raw, "horizontal_run"),
        "width": _number(raw, "width"),
        "risers": _integer(raw, "risers", minimum=2, maximum=60),
        "goings": _integer(raw, "goings", minimum=1, maximum=60),
        "tread_depth": _number(raw, "tread_depth"),
        "tread_thickness": _number(raw, "tread_thickness"),
        "support_width": _number(raw, "support_width") if "support_width" in raw else 80.0,
        "support_thickness": _number(raw, "support_thickness") if "support_thickness" in raw else 12.0,
        "glass_height": _number(raw, "glass_height") if "glass_height" in raw else 1000.0,
        "glass_thickness": _number(raw, "glass_thickness") if "glass_thickness" in raw else 17.52,
        "handrail_width": _number(raw, "handrail_width") if "handrail_width" in raw else 40.0,
        "handrail_height": _number(raw, "handrail_height") if "handrail_height" in raw else 40.0,
        "timber_finish": str(raw.get("timber_finish", "walnut")).strip().lower(),
        "steel_finish": str(raw.get("steel_finish", "powder_coated")).strip().lower(),
    }

    if spec["timber_finish"] not in {"oak", "walnut", "ash", "smoked_oak"}:
        raise DesignSpecError("timber_finish must be oak, walnut, ash or smoked_oak.")
    if spec["steel_finish"] not in {"powder_coated", "stainless_steel", "raw_steel"}:
        raise DesignSpecError("steel_finish must be powder_coated, stainless_steel or raw_steel.")

    bounded_dimensions = {
        "floor_height": (1000.0, 6000.0),
        "horizontal_run": (1000.0, 12000.0),
        "tread_depth": (150.0, 1000.0),
        "tread_thickness": (15.0, 150.0),
        "support_width": (20.0, 500.0),
        "support_thickness": (3.0, 100.0),
        "glass_height": (500.0, 2000.0),
        "glass_thickness": (5.0, 100.0),
        "handrail_width": (10.0, 150.0),
        "handrail_height": (10.0, 150.0),
    }
    for key, (lower, upper) in bounded_dimensions.items():
        if not lower <= spec[key] <= upper:
            raise DesignSpecError(f"{key} must be between {lower:g} and {upper:g} mm.")

    rise = spec["floor_height"] / spec["risers"]
    going = spec["horizontal_run"] / spec["goings"]
    if not 100.0 <= rise <= 250.0:
        raise DesignSpecError(f"Calculated riser height {rise:.2f} mm is outside the preliminary 100–250 mm range.")
    if not 100.0 <= going <= 1200.0:
        raise DesignSpecError("Calculated going must be between 100 and 1200 mm.")
    if spec["tread_depth"] < going * 0.5:
        raise DesignSpecError("Tread depth is too small relative to the calculated going.")
    if spec["width"] < 500.0 or spec["width"] > 3000.0:
        raise DesignSpecError("Stair width must be between 500 and 3000 mm for this first engine.")
    return spec


DEFAULT_STRAIGHT_SPEC = {
    "support_system": "individual_supports",
    "glass": "both",
    "floor_height": 3000,
    "horizontal_run": 4200,
    "width": 1000,
    "risers": 15,
    "goings": 14,
    "tread_depth": 280,
    "tread_thickness": 40,
    "timber_finish": "walnut",
}
