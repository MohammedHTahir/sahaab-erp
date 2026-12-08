"""Validated parametric profiles for source staircase components.

All dimensions are millimetres and angles are degrees. This module is deliberately
FreeCAD-independent so API/worker validation can share the same contracts.
The profiles describe reconstruction inputs; callers must still verify the rebuilt
BRep against the retained source shape before replacing source geometry.
"""
from __future__ import annotations

import math
from typing import Any


class SourceProfileError(ValueError):
    """Raised when a source-component profile is malformed or unsafe."""


def _record(value: Any, label: str, allowed: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SourceProfileError(label + " must be an object.")
    extra = set(value) - allowed
    missing = allowed - set(value)
    if extra or missing:
        raise SourceProfileError(
            label + " fields mismatch (missing=" + ",".join(sorted(missing))
            + "; extra=" + ",".join(sorted(extra)) + ")."
        )
    return value


def _number(value: Any, label: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SourceProfileError(label + " must be a number.")
    result = float(value)
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise SourceProfileError(
            label + " must be finite and between " + str(minimum) + " and " + str(maximum) + "."
        )
    return result


def _vector(value: Any, label: str, length: int, minimum: float, maximum: float) -> list[float]:
    if not isinstance(value, list) or len(value) != length:
        raise SourceProfileError(label + " must contain exactly " + str(length) + " numbers.")
    return [_number(item, label + "[" + str(index) + "]", minimum, maximum) for index, item in enumerate(value)]


def validate_wedge_profile(raw: Any) -> dict[str, Any]:
    """Validate a faceted radial-sector tread profile."""
    keys = {
        "component_id", "center_mm", "inner_radius_mm", "outer_radius_mm",
        "start_angle_deg", "sweep_angle_deg", "segments_per_arc",
        "thickness_mm", "z_min_mm",
    }
    data = _record(raw, "wedge_profile", keys)
    component_id = data["component_id"]
    if not isinstance(component_id, str) or not component_id or len(component_id) > 160:
        raise SourceProfileError("component_id must be a non-empty string of at most 160 characters.")
    center = _vector(data["center_mm"], "center_mm", 2, -100000.0, 100000.0)
    inner = _number(data["inner_radius_mm"], "inner_radius_mm", 10.0, 5000.0)
    outer = _number(data["outer_radius_mm"], "outer_radius_mm", 20.0, 10000.0)
    if outer <= inner:
        raise SourceProfileError("outer_radius_mm must be greater than inner_radius_mm.")
    start = _number(data["start_angle_deg"], "start_angle_deg", -360000.0, 360000.0)
    sweep = _number(data["sweep_angle_deg"], "sweep_angle_deg", 0.1, 180.0)
    segments = data["segments_per_arc"]
    if isinstance(segments, bool) or not isinstance(segments, int) or not 2 <= segments <= 64:
        raise SourceProfileError("segments_per_arc must be an integer between 2 and 64.")
    thickness = _number(data["thickness_mm"], "thickness_mm", 5.0, 500.0)
    z_min = _number(data["z_min_mm"], "z_min_mm", -100000.0, 100000.0)
    return {
        "schema": "sahaab.source-wedge-profile.v1",
        "component_id": component_id,
        "center_mm": center,
        "inner_radius_mm": inner,
        "outer_radius_mm": outer,
        "start_angle_deg": start,
        "sweep_angle_deg": sweep,
        "segments_per_arc": segments,
        "thickness_mm": thickness,
        "z_min_mm": z_min,
    }


def validate_slotted_plate_profile(raw: Any) -> dict[str, Any]:
    """Validate a local-frame rectangular plate with four holes and one capsule slot."""
    keys = {
        "component_id", "origin_mm", "u_axis_xy", "width_mm", "length_mm",
        "thickness_mm", "holes", "slot_start_mm", "slot_end_mm", "slot_radius_mm",
    }
    data = _record(raw, "slotted_plate_profile", keys)
    component_id = data["component_id"]
    if not isinstance(component_id, str) or not component_id or len(component_id) > 160:
        raise SourceProfileError("component_id must be a non-empty string of at most 160 characters.")
    origin = _vector(data["origin_mm"], "origin_mm", 3, -100000.0, 100000.0)
    axis = _vector(data["u_axis_xy"], "u_axis_xy", 2, -1.0, 1.0)
    norm = math.hypot(axis[0], axis[1])
    if abs(norm - 1.0) > 1e-5:
        raise SourceProfileError("u_axis_xy must be a unit vector in the plate plane.")
    width = _number(data["width_mm"], "width_mm", 30.0, 3000.0)
    length = _number(data["length_mm"], "length_mm", 30.0, 5000.0)
    thickness = _number(data["thickness_mm"], "thickness_mm", 3.0, 250.0)
    holes_raw = data["holes"]
    if not isinstance(holes_raw, list) or len(holes_raw) != 4:
        raise SourceProfileError("holes must contain exactly four hole definitions.")
    holes = []
    for index, item in enumerate(holes_raw):
        hole = _record(item, "holes[" + str(index) + "]", {"center_mm", "radius_mm"})
        center = _vector(hole["center_mm"], "holes[" + str(index) + "].center_mm", 2, -10000.0, 10000.0)
        radius = _number(hole["radius_mm"], "holes[" + str(index) + "].radius_mm", 1.0, 100.0)
        if not radius < center[0] < width - radius or not radius < center[1] < length - radius:
            raise SourceProfileError("Every clearance hole must lie fully inside the plate blank.")
        holes.append({"center_mm": center, "radius_mm": radius})
    slot_start = _vector(data["slot_start_mm"], "slot_start_mm", 2, -10000.0, 10000.0)
    slot_end = _vector(data["slot_end_mm"], "slot_end_mm", 2, -10000.0, 10000.0)
    slot_radius = _number(data["slot_radius_mm"], "slot_radius_mm", 2.0, 250.0)
    if math.dist(slot_start, slot_end) < 0.001:
        raise SourceProfileError("The slot centreline must have non-zero length.")
    for point in (slot_start, slot_end):
        if not slot_radius < point[0] < width - slot_radius or not slot_radius < point[1] < length - slot_radius:
            raise SourceProfileError("The rounded slot must lie fully inside the plate blank.")
    return {
        "schema": "sahaab.source-slotted-plate-profile.v1",
        "component_id": component_id,
        "origin_mm": origin,
        "u_axis_xy": axis,
        "width_mm": width,
        "length_mm": length,
        "thickness_mm": thickness,
        "holes": holes,
        "slot_start_mm": slot_start,
        "slot_end_mm": slot_end,
        "slot_radius_mm": slot_radius,
    }
