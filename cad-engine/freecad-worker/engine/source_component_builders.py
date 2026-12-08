"""Native FreeCAD shape builders for validated source-component profiles.

These functions return fresh Part shapes. They never mutate source objects; the
caller is responsible for comparing the candidate shape to its retained source
BRep and deciding whether it is safe to replace the displayed component.
"""
from __future__ import annotations

import math

import FreeCAD as App
import Part

from source_component_profiles import (
    validate_slotted_plate_profile,
    validate_wedge_profile,
)


def build_wedge_shape(raw_profile):
    """Build the original faceted radial-sector outline as a solid extrusion."""
    profile = validate_wedge_profile(raw_profile)
    cx, cy = profile["center_mm"]
    inner = profile["inner_radius_mm"]
    outer = profile["outer_radius_mm"]
    start = profile["start_angle_deg"]
    sweep = profile["sweep_angle_deg"]
    segments = profile["segments_per_arc"]
    z = profile["z_min_mm"]
    points = []
    for index in range(segments + 1):
        angle = math.radians(start + sweep * index / segments)
        points.append(App.Vector(cx + outer * math.cos(angle), cy + outer * math.sin(angle), z))
    for index in range(segments, -1, -1):
        angle = math.radians(start + sweep * index / segments)
        points.append(App.Vector(cx + inner * math.cos(angle), cy + inner * math.sin(angle), z))
    wire = Part.makePolygon(points + [points[0]])
    face = Part.Face(wire)
    shape = face.extrude(App.Vector(0, 0, profile["thickness_mm"]))
    if shape.isNull() or not shape.isValid() or len(shape.Solids) != 1:
        raise RuntimeError("Wedge profile did not produce one valid solid.")
    return shape


def build_slotted_plate_shape(raw_profile):
    """Build a plate in its local XY frame, with four holes and a capsule slot."""
    profile = validate_slotted_plate_profile(raw_profile)
    ox, oy, oz = profile["origin_mm"]
    ux, uy = profile["u_axis_xy"]
    vx, vy = -uy, ux
    width = profile["width_mm"]
    length = profile["length_mm"]
    thickness = profile["thickness_mm"]

    def world(point, z):
        x, y = point
        return App.Vector(ox + ux * x + vx * y, oy + uy * x + vy * y, z)

    corners = [
        world([0.0, 0.0], oz),
        world([width, 0.0], oz),
        world([width, length], oz),
        world([0.0, length], oz),
    ]
    blank = Part.Face(Part.makePolygon(corners + [corners[0]])).extrude(
        App.Vector(0, 0, thickness)
    )
    cutter_z = oz - 1.0
    cutter_height = thickness + 2.0
    for hole in profile["holes"]:
        cutter = Part.makeCylinder(
            hole["radius_mm"],
            cutter_height,
            world(hole["center_mm"], cutter_z),
            App.Vector(0, 0, 1),
        )
        blank = blank.cut(cutter)

    first = profile["slot_start_mm"]
    second = profile["slot_end_mm"]
    dx = second[0] - first[0]
    dy = second[1] - first[1]
    span = math.hypot(dx, dy)
    dx /= span
    dy /= span
    px, py = -dy, dx
    radius = profile["slot_radius_mm"]
    bridge_corners = [
        world([first[0] + px * radius, first[1] + py * radius], cutter_z),
        world([second[0] + px * radius, second[1] + py * radius], cutter_z),
        world([second[0] - px * radius, second[1] - py * radius], cutter_z),
        world([first[0] - px * radius, first[1] - py * radius], cutter_z),
    ]
    bridge = Part.Face(Part.makePolygon(bridge_corners + [bridge_corners[0]])).extrude(
        App.Vector(0, 0, cutter_height)
    )
    cap_a = Part.makeCylinder(radius, cutter_height, world(first, cutter_z), App.Vector(0, 0, 1))
    cap_b = Part.makeCylinder(radius, cutter_height, world(second, cutter_z), App.Vector(0, 0, 1))
    slot_tool = bridge.fuse(cap_a).fuse(cap_b)
    result = blank.cut(slot_tool)
    if result.isNull() or not result.isValid() or len(result.Solids) != 1:
        raise RuntimeError("Slotted plate profile did not produce one valid solid.")
    return result


def add_parametric_component(doc, source_obj, profile, kind):
    """Create a separate editable-feature candidate without touching source_obj."""
    if kind == "wedge":
        shape = build_wedge_shape(profile)
        schema = "sahaab.source-wedge-profile.v1"
    elif kind == "slotted_plate":
        shape = build_slotted_plate_shape(profile)
        schema = "sahaab.source-slotted-plate-profile.v1"
    else:
        raise ValueError("kind must be wedge or slotted_plate.")
    feature = doc.addObject("PartDesign::Feature", "Sahaab_" + kind + "_candidate")
    feature.Label = (getattr(source_obj, "Label", kind) + " · parametric candidate")
    feature.Shape = shape
    feature.addProperty("App::PropertyString", "SahaabProfileSchema", "Sahaab Parametric")
    feature.addProperty("App::PropertyString", "SahaabSourceObject", "Sahaab Parametric")
    feature.addProperty("App::PropertyString", "SahaabComponentId", "Sahaab Parametric")
    feature.SahaabProfileSchema = schema
    feature.SahaabSourceObject = source_obj.Name
    feature.SahaabComponentId = profile["component_id"]
    return feature
