"""Extract editable profiles from verified native source staircase solids.

The extraction rules mirror the reconstruction checks. Callers must rebuild and
compare the candidate against the source BRep before choosing it for export.
"""
from __future__ import print_function

import math


def _distance_xy(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _ordered_sector_points(points, center):
    entries = sorted(
        (math.degrees(math.atan2(p[1] - center[1], p[0] - center[0])) % 360.0, p)
        for p in points
    )
    gaps = []
    for index, entry in enumerate(entries):
        following = entries[(index + 1) % len(entries)][0]
        if index == len(entries) - 1:
            following += 360.0
        gaps.append((following - entry[0], index))
    _, gap_index = max(gaps)
    start_index = (gap_index + 1) % len(entries)
    return [entries[(start_index + offset) % len(entries)][1] for offset in range(len(entries))]


def _circle_center(points):
    points = _ordered_sector_points(points, (0.0, 0.0))
    a, b, c = points[0], points[len(points) // 2], points[-1]
    determinant = 2.0 * (
        a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1])
    )
    if abs(determinant) < 1e-8:
        raise ValueError("Wedge outer profile points are degenerate.")
    aa, bb, cc = (p[0] * p[0] + p[1] * p[1] for p in (a, b, c))
    cx = (aa * (b[1] - c[1]) + bb * (c[1] - a[1]) + cc * (a[1] - b[1])) / determinant
    cy = (aa * (c[0] - b[0]) + bb * (a[0] - c[0]) + cc * (b[0] - a[0])) / determinant
    return cx, cy


def _unwrap_angles(points, center):
    angles = sorted(math.degrees(math.atan2(p[1] - center[1], p[0] - center[0])) % 360.0 for p in points)
    gaps = []
    for index, angle in enumerate(angles):
        following = angles[(index + 1) % len(angles)]
        if index == len(angles) - 1:
            following += 360.0
        gaps.append((following - angle, index))
    largest_gap, gap_index = max(gaps)
    return angles[(gap_index + 1) % len(angles)], 360.0 - largest_gap


def extract_wedge_profile(shape, component_id):
    if shape.isNull() or not shape.isValid() or len(shape.Solids) != 1:
        raise ValueError("Wedge must be one valid solid.")
    points = []
    for vertex in shape.Vertexes:
        point = vertex.Point
        candidate = (float(point.x), float(point.y))
        if not any(_distance_xy(candidate, other) < 0.005 for other in points):
            points.append(candidate)
    if len(points) != 18:
        raise ValueError("Expected 18 unique wedge XY vertices; found %d." % len(points))
    radial = sorted(points, key=lambda p: math.hypot(p[0], p[1]))
    inner_points = radial[:9]
    outer_points = _ordered_sector_points(radial[9:], (0.0, 0.0))
    center = _circle_center(outer_points)
    inner_r = [_distance_xy(p, center) for p in inner_points]
    outer_r = [_distance_xy(p, center) for p in outer_points]
    inner = sum(inner_r) / len(inner_r)
    outer = sum(outer_r) / len(outer_r)
    inner_start, inner_sweep = _unwrap_angles(inner_points, center)
    outer_start, outer_sweep = _unwrap_angles(outer_points, center)
    start = (inner_start + outer_start) / 2.0
    sweep = (inner_sweep + outer_sweep) / 2.0
    if sweep <= 0 or sweep >= 90:
        raise ValueError("Unexpected wedge sweep angle: %.5f." % sweep)
    if max(inner_r) - min(inner_r) > 0.05 or max(outer_r) - min(outer_r) > 0.05:
        raise ValueError("Wedge radial facets do not fit a consistent sector.")
    bounds = shape.BoundBox
    return {
        "component_id": component_id,
        "center_mm": [center[0], center[1]],
        "inner_radius_mm": inner,
        "outer_radius_mm": outer,
        "start_angle_deg": start,
        "sweep_angle_deg": sweep,
        "segments_per_arc": 8,
        "thickness_mm": float(bounds.ZLength),
        "z_min_mm": float(bounds.ZMin),
    }


def _vec2(point):
    return float(point.x), float(point.y)


def _unique_points(points, tolerance=0.01):
    result = []
    for point in points:
        if not any(_distance_xy(point, other) <= tolerance for other in result):
            result.append(point)
    return result


def _curve_circle(edge, App):
    try:
        curve = edge.Curve
        radius = float(curve.Radius)
        center = curve.Center
        return {"radius": radius, "center": App.Vector(center.x, center.y, center.z)}
    except Exception:
        return None


def extract_slotted_plate_profile(shape, component_id, App):
    if shape.isNull() or not shape.isValid() or len(shape.Solids) != 1:
        raise ValueError("Mounting plate must be one valid solid.")
    top_faces = []
    for face in shape.Faces:
        try:
            u0, u1, v0, v1 = face.ParameterRange
            if face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).z > 0.999:
                top_faces.append(face)
        except Exception:
            pass
    if not top_faces:
        raise ValueError("No upward-facing planar top face found.")
    top = max(top_faces, key=lambda face: float(face.Area))
    wires = list(top.Wires)
    outer_wires = [w for w in wires if len(w.Edges) == 4]
    slot_wires = [w for w in wires if len(w.Edges) == 5]
    hole_wires = [w for w in wires if len(w.Edges) == 1]
    if len(outer_wires) != 1 or len(slot_wires) != 1 or len(hole_wires) != 4:
        raise ValueError("Plate topology does not match one blank, four holes and one capsule slot.")
    outer_wire = outer_wires[0]
    corners = _unique_points([_vec2(v.Point) for v in outer_wire.Vertexes])
    if len(corners) != 4:
        raise ValueError("Plate blank did not yield four corners.")
    short_edge = min(outer_wire.Edges, key=lambda edge: float(edge.Length))
    endpoints = short_edge.Vertexes
    if len(endpoints) != 2:
        raise ValueError("Could not infer plate local width axis.")
    ux = float(endpoints[1].Point.x - endpoints[0].Point.x)
    uy = float(endpoints[1].Point.y - endpoints[0].Point.y)
    width = math.hypot(ux, uy)
    if width <= 0.001:
        raise ValueError("Plate width axis is degenerate.")
    ux, uy = ux / width, uy / width
    vx, vy = -uy, ux
    length = float(max(outer_wire.Edges, key=lambda edge: float(edge.Length)).Length)
    center = (sum(p[0] for p in corners) / 4.0, sum(p[1] for p in corners) / 4.0)
    hole_centers, hole_radii = [], []
    for wire in hole_wires:
        circle = _curve_circle(wire.Edges[0], App)
        if circle is None:
            raise ValueError("A mounting-plate clearance hole is not circular.")
        hole_centers.append(circle["center"])
        hole_radii.append(circle["radius"])
    slot_circles = []
    for edge in slot_wires[0].Edges:
        circle = _curve_circle(edge, App)
        if circle is not None and not any(
            abs(circle["radius"] - old["radius"]) < 0.01
            and (circle["center"] - old["center"]).Length < 0.01 for old in slot_circles
        ):
            slot_circles.append(circle)
    if len(slot_circles) != 2 or abs(slot_circles[0]["radius"] - slot_circles[1]["radius"]) > 0.01:
        raise ValueError("Capsule slot must have two matching circular ends.")
    slot_radius = (slot_circles[0]["radius"] + slot_circles[1]["radius"]) / 2.0
    slot_centers = [item["center"] for item in slot_circles]
    slot_centers.sort(key=lambda p: (p - App.Vector(center[0], center[1], p.z)).dot(App.Vector(ux, uy, 0)))
    bounds = shape.BoundBox
    origin = [
        center[0] - ux * width / 2.0 - vx * length / 2.0,
        center[1] - uy * width / 2.0 - vy * length / 2.0,
        float(bounds.ZMin),
    ]

    def local(point):
        dx, dy = float(point.x) - origin[0], float(point.y) - origin[1]
        return [dx * ux + dy * uy, dx * vx + dy * vy]

    holes = [
        {"center_mm": local(point), "radius_mm": radius}
        for point, radius in zip(hole_centers, hole_radii)
    ]
    slot = [local(point) for point in slot_centers]
    return {
        "component_id": component_id,
        "origin_mm": origin,
        "u_axis_xy": [ux, uy],
        "width_mm": width,
        "length_mm": length,
        "thickness_mm": float(bounds.ZLength),
        "holes": holes,
        "slot_start_mm": slot[0],
        "slot_end_mm": slot[1],
        "slot_radius_mm": slot_radius,
    }
