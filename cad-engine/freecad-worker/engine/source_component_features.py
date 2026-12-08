"""Persistent FreeCAD feature proxies for editable source staircase profiles.

The original imported BRep remains untouched. Each proxy owns a separate candidate
feature whose shape is regenerated from validated native properties on recompute.
"""
from __future__ import annotations

import json

import FreeCAD as App

from source_component_builders import build_slotted_plate_shape, build_wedge_shape


def _add(obj, prop_type, name, group, description):
    if name not in obj.PropertiesList:
        obj.addProperty(prop_type, name, group, description)


class EditableSourceComponentProxy:
    def __init__(self, obj, kind, profile):
        self.kind = kind
        self._busy = False
        if kind not in ("wedge", "slotted_plate"):
            raise ValueError("Unsupported editable source component kind.")
        obj.addProperty("App::PropertyString", "SahaabProfileKind", "Sahaab", "Editable source profile type")
        obj.addProperty("App::PropertyString", "SahaabComponentId", "Sahaab", "Stable source component ID")
        obj.addProperty("App::PropertyString", "SahaabSourceObject", "Sahaab", "Original source object name")
        obj.addProperty("App::PropertyString", "SahaabProfileSchema", "Sahaab", "Validated profile schema")
        obj.SahaabProfileKind = kind
        obj.SahaabComponentId = profile["component_id"]
        obj.SahaabSourceObject = ""
        obj.SahaabProfileSchema = (
            "sahaab.source-wedge-profile.v1" if kind == "wedge"
            else "sahaab.source-slotted-plate-profile.v1"
        )
        if kind == "wedge":
            fields = (
                ("App::PropertyFloat", "CenterX", profile["center_mm"][0]),
                ("App::PropertyFloat", "CenterY", profile["center_mm"][1]),
                ("App::PropertyFloat", "InnerRadius", profile["inner_radius_mm"]),
                ("App::PropertyFloat", "OuterRadius", profile["outer_radius_mm"]),
                ("App::PropertyFloat", "StartAngle", profile["start_angle_deg"]),
                ("App::PropertyFloat", "SweepAngle", profile["sweep_angle_deg"]),
                ("App::PropertyInteger", "SegmentsPerArc", profile["segments_per_arc"]),
                ("App::PropertyFloat", "Thickness", profile["thickness_mm"]),
                ("App::PropertyFloat", "ZMin", profile["z_min_mm"]),
            )
        else:
            fields = (
                ("App::PropertyFloat", "OriginX", profile["origin_mm"][0]),
                ("App::PropertyFloat", "OriginY", profile["origin_mm"][1]),
                ("App::PropertyFloat", "OriginZ", profile["origin_mm"][2]),
                ("App::PropertyFloat", "AxisX", profile["u_axis_xy"][0]),
                ("App::PropertyFloat", "AxisY", profile["u_axis_xy"][1]),
                ("App::PropertyFloat", "Width", profile["width_mm"]),
                ("App::PropertyFloat", "Length", profile["length_mm"]),
                ("App::PropertyFloat", "Thickness", profile["thickness_mm"]),
                ("App::PropertyString", "HolesJson", json.dumps(profile["holes"], separators=(",", ":"))),
                ("App::PropertyString", "SlotStartJson", json.dumps(profile["slot_start_mm"])),
                ("App::PropertyString", "SlotEndJson", json.dumps(profile["slot_end_mm"])),
                ("App::PropertyFloat", "SlotRadius", profile["slot_radius_mm"]),
            )
        for prop_type, name, value in fields:
            _add(obj, prop_type, name, "Editable profile", "Millimetres unless the property is an angle or unitless count")
            setattr(obj, name, value)
        obj.Proxy = self
        self.execute(obj)

    def __getstate__(self):
        return {"kind": self.kind}

    def __setstate__(self, state):
        self.kind = state.get("kind", "wedge") if isinstance(state, dict) else "wedge"
        self._busy = False

    def onChanged(self, obj, prop):
        # Geometry is regenerated in execute() during document recompute.
        pass

    def _wedge_profile(self, obj):
        return {
            "component_id": obj.SahaabComponentId,
            "center_mm": [obj.CenterX, obj.CenterY],
            "inner_radius_mm": obj.InnerRadius,
            "outer_radius_mm": obj.OuterRadius,
            "start_angle_deg": obj.StartAngle,
            "sweep_angle_deg": obj.SweepAngle,
            "segments_per_arc": obj.SegmentsPerArc,
            "thickness_mm": obj.Thickness,
            "z_min_mm": obj.ZMin,
        }

    def _plate_profile(self, obj):
        try:
            holes = json.loads(obj.HolesJson)
            slot_start = json.loads(obj.SlotStartJson)
            slot_end = json.loads(obj.SlotEndJson)
        except (TypeError, ValueError) as exc:
            raise ValueError("Plate hole and slot properties must contain valid JSON.") from exc
        return {
            "component_id": obj.SahaabComponentId,
            "origin_mm": [obj.OriginX, obj.OriginY, obj.OriginZ],
            "u_axis_xy": [obj.AxisX, obj.AxisY],
            "width_mm": obj.Width,
            "length_mm": obj.Length,
            "thickness_mm": obj.Thickness,
            "holes": holes,
            "slot_start_mm": slot_start,
            "slot_end_mm": slot_end,
            "slot_radius_mm": obj.SlotRadius,
        }

    def execute(self, obj):
        if self._busy:
            return
        self._busy = True
        try:
            profile = self._wedge_profile(obj) if self.kind == "wedge" else self._plate_profile(obj)
            candidate = build_wedge_shape(profile) if self.kind == "wedge" else build_slotted_plate_shape(profile)
            if candidate.isNull() or not candidate.isValid() or len(candidate.Solids) != 1:
                raise RuntimeError("Editable source feature did not produce one valid solid.")
            obj.Shape = candidate
        finally:
            self._busy = False


def add_editable_source_feature(doc, source_obj, profile, kind):
    """Create a separate parametric candidate; never alter or hide source_obj."""
    if kind not in ("wedge", "slotted_plate"):
        raise ValueError("kind must be wedge or slotted_plate.")
    name = "SahaabEditable_" + kind
    # A plain PartDesign::Feature is a native BRep container and does not expose
    # the Python Proxy slot. FeaturePython is required for persistent callbacks.
    feature = doc.addObject("PartDesign::FeaturePython", name)
    feature.Label = getattr(source_obj, "Label", kind) + " · editable candidate"
    EditableSourceComponentProxy(feature, kind, profile)
    feature.SahaabSourceObject = source_obj.Name
    doc.recompute()
    return feature
