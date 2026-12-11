"""2D CNC Sheet Nesting Optimizer (Guillotine / MaxRects) & Multi-Layer Nested .DXF Exporter for Sahaab."""

from __future__ import annotations

import html as html_lib
import json
from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt


def _require_user():
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)


class _MaxRectsSheet:
    """2D MaxRects Best-Short-Side-Fit bin packer with kerf & trim margin."""

    def __init__(self, width: float, height: float, kerf: float = 3.2, margin: float = 10.0):
        self.sheet_w = float(width)
        self.sheet_h = float(height)
        self.kerf = max(0.0, float(kerf))
        self.margin = max(0.0, float(margin))
        usable_w = max(10.0, self.sheet_w - 2 * self.margin)
        usable_h = max(10.0, self.sheet_h - 2 * self.margin)
        self.free_rects: list[tuple[float, float, float, float]] = [
            (self.margin, self.margin, usable_w, usable_h)
        ]
        self.placements: list[dict] = []

    def try_place(self, part: dict, allow_rotation: bool = True) -> bool:
        pw = float(part["length_mm"])
        ph = float(part["width_mm"])
        # Reserve kerf on right & top edges
        rw = pw + self.kerf
        rh = ph + self.kerf

        best_score = (float("inf"), float("inf"))
        best_choice = None

        for fx, fy, fw, fh in self.free_rects:
            # Normal orientation
            if pw <= fw + 1e-6 and ph <= fh + 1e-6:
                short_side = min(fw - pw, fh - ph)
                long_side = max(fw - pw, fh - ph)
                score = (short_side, long_side)
                if score < best_score:
                    best_score = score
                    best_choice = (fx, fy, pw, ph, False)
            # 90-deg rotated orientation
            if allow_rotation and ph <= fw + 1e-6 and pw <= fh + 1e-6:
                short_side = min(fw - ph, fh - pw)
                long_side = max(fw - ph, fh - pw)
                score = (short_side, long_side)
                if score < best_score:
                    best_score = score
                    best_choice = (fx, fy, ph, pw, True)

        if best_choice is None:
            return False

        px, py, placed_w, placed_h, rotated = best_choice
        self.placements.append({
            "part_name": part["part_name"],
            "component_role": part.get("component_role", ""),
            "x": round(px, 2),
            "y": round(py, 2),
            "w": round(placed_w, 2),
            "h": round(placed_h, 2),
            "orig_l": round(pw, 1),
            "orig_w": round(ph, 1),
            "thickness_mm": round(float(part.get("thickness_mm") or 0), 1),
            "rotated": rotated,
        })

        # Split intersecting free rectangles with kerf padding
        occ_x, occ_y = px, py
        occ_w = min(placed_w + self.kerf, self.sheet_w - self.margin - px)
        occ_h = min(placed_h + self.kerf, self.sheet_h - self.margin - py)

        new_free: list[tuple[float, float, float, float]] = []
        for fx, fy, fw, fh in self.free_rects:
            if not (occ_x < fx + fw - 1e-6 and occ_x + occ_w > fx + 1e-6 and occ_y < fy + fh - 1e-6 and occ_y + occ_h > fy + 1e-6):
                new_free.append((fx, fy, fw, fh))
                continue
            if occ_x > fx + 1e-3:
                new_free.append((fx, fy, occ_x - fx, fh))
            if occ_x + occ_w < fx + fw - 1e-3:
                new_free.append((occ_x + occ_w, fy, (fx + fw) - (occ_x + occ_w), fh))
            if occ_y > fy + 1e-3:
                new_free.append((fx, fy, fw, occ_y - fy))
            if occ_y + occ_h < fy + fh - 1e-3:
                new_free.append((fx, occ_y + occ_h, fw, (fy + fh) - (occ_y + occ_h)))

        # Prune rectangles fully contained inside another free rectangle
        pruned: list[tuple[float, float, float, float]] = []
        for i, a in enumerate(new_free):
            if a[2] < 5.0 or a[3] < 5.0:
                continue
            contained = False
            for j, b in enumerate(new_free):
                if i != j and a[0] >= b[0] - 1e-6 and a[1] >= b[1] - 1e-6 and a[0] + a[2] <= b[0] + b[2] + 1e-6 and a[1] + a[3] <= b[1] + b[3] + 1e-6:
                    contained = True
                    break
            if not contained:
                pruned.append(a)
        self.free_rects = pruned
        return True

    def used_area_mm2(self) -> float:
        return sum(p["w"] * p["h"] for p in self.placements)

    def utilization_pct(self) -> float:
        total = max(1.0, self.sheet_w * self.sheet_h)
        return round(min(100.0, (self.used_area_mm2() / total) * 100.0), 1)


def _render_sheet_svg(sheet_idx: int, mat_label: str, sw: float, sh: float, placements: list[dict], accent: str) -> str:
    vb_w = sw
    vb_h = sh
    rects = []
    for idx, p in enumerate(placements, start=1):
        # Flip Y so origin (0,0) is bottom-left like CNC routers / AutoCAD
        ry = sh - p["y"] - p["h"]
        font_sz = max(24, min(54, int(min(p["w"], p["h"]) * 0.2)))
        short_lbl = html_lib.escape(str(p["part_name"])[:22])
        dim_lbl = f"{int(round(p['w']))}×{int(round(p['h']))}{' ↻' if p['rotated'] else ''}"
        rects.append(
            f'<g>'
            f'<rect x="{p["x"]:.1f}" y="{ry:.1f}" width="{p["w"]:.1f}" height="{p["h"]:.1f}" '
            f'fill="{accent}" fill-opacity="0.18" stroke="{accent}" stroke-width="5" rx="6" />'
            f'<text x="{p["x"] + p["w"]/2:.1f}" y="{ry + p["h"]/2 - font_sz*0.25:.1f}" '
            f'text-anchor="middle" dominant-baseline="middle" font-size="{font_sz}" font-weight="700" fill="#181715">{short_lbl}</text>'
            f'<text x="{p["x"] + p["w"]/2:.1f}" y="{ry + p["h"]/2 + font_sz*0.85:.1f}" '
            f'text-anchor="middle" dominant-baseline="middle" font-size="{max(20, int(font_sz*0.78))}" fill="#5b574f">{dim_lbl}</text>'
            f'</g>'
        )
    return (
        f'<svg viewBox="0 0 {vb_w:.0f} {vb_h:.0f}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;height:auto;background:#faf9f6;border:1px solid #e4dfd5;border-radius:10px;display:block">'
        f'<rect x="0" y="0" width="{vb_w:.0f}" height="{vb_h:.0f}" fill="#ffffff" stroke="#181715" stroke-width="8" />'
        + "".join(rects)
        + "</svg>"
    )


def _build_nested_dxf(sheets_payload: list[dict]) -> str:
    """Build valid multi-layer ASCII AutoCAD .DXF with SHEET_BOUNDARY, CUT_PART & PART_LABEL layers."""
    lines = [
        "0", "SECTION", "2", "HEADER",
        "9", "$INSUNITS", "70", "4",  # millimeters
        "0", "ENDSEC",
        "0", "SECTION", "2", "TABLES",
        "0", "TABLE", "2", "LAYER", "70", "3",
        "0", "LAYER", "2", "SHEET_BOUNDARY", "70", "0", "62", "8", "6", "CONTINUOUS",
        "0", "LAYER", "2", "CUT_PART", "70", "0", "62", "1", "6", "CONTINUOUS",
        "0", "LAYER", "2", "PART_LABEL", "70", "0", "62", "3", "6", "CONTINUOUS",
        "0", "ENDTAB",
        "0", "ENDSEC",
        "0", "SECTION", "2", "ENTITIES",
    ]

    def add_rect(layer: str, x: float, y: float, w: float, h: float):
        lines.extend([
            "0", "LWPOLYLINE", "8", layer, "90", "4", "70", "1",
            "10", f"{x:.2f}", "20", f"{y:.2f}",
            "10", f"{x + w:.2f}", "20", f"{y:.2f}",
            "10", f"{x + w:.2f}", "20", f"{y + h:.2f}",
            "10", f"{x:.2f}", "20", f"{y + h:.2f}",
        ])

    def add_text(layer: str, x: float, y: float, height: float, text: str):
        safe = str(text or "").replace("\n", " ").replace("\r", " ")[:48]
        lines.extend([
            "0", "TEXT", "8", layer,
            "10", f"{x:.2f}", "20", f"{y:.2f}", "30", "0.0",
            "40", f"{height:.2f}",
            "1", safe,
        ])

    x_cursor = 0.0
    gap = 250.0
    for s in sheets_payload:
        sw = float(s["sheet_length_mm"])
        sh = float(s["sheet_width_mm"])
        add_rect("SHEET_BOUNDARY", x_cursor, 0.0, sw, sh)
        add_text(
            "PART_LABEL",
            x_cursor + 20.0,
            sh + 45.0,
            35.0,
            f"SHEET {s['sheet_index']} | {s['material']} ({s['thickness_mm']}mm) | {s['utilization_pct']}%",
        )
        for p in s["placements"]:
            px = x_cursor + float(p["x"])
            py = float(p["y"])
            pw = float(p["w"])
            ph = float(p["h"])
            add_rect("CUT_PART", px, py, pw, ph)
            add_text(
                "PART_LABEL",
                px + 12.0,
                py + ph * 0.5,
                max(14.0, min(28.0, min(pw, ph) * 0.16)),
                f"{p['part_name']} ({int(round(pw))}x{int(round(ph))})",
            )
        x_cursor += sw + gap

    lines.extend(["0", "ENDSEC", "0", "EOF"])
    return "\n".join(lines) + "\n"


def nest_cutlist_parts(
    rows: list[dict],
    sheet_length_mm: float = 2440.0,
    sheet_width_mm: float = 1220.0,
    kerf_mm: float = 3.2,
    margin_mm: float = 10.0,
    allow_rotation: bool = True,
) -> dict:
    """Pure 2D CNC sheet nesting optimizer grouped by (material_profile, thickness_mm)."""
    sw = max(300.0, float(sheet_length_mm or 2440.0))
    sh = max(300.0, float(sheet_width_mm or 1220.0))
    kerf = max(0.0, min(25.0, float(kerf_mm if kerf_mm is not None else 3.2)))
    margin = max(0.0, min(100.0, float(margin_mm if margin_mm is not None else 10.0)))

    groups: dict[tuple[str, float], list[dict]] = defaultdict(list)
    oversized: list[dict] = []

    for r in rows or []:
        L = flt(r.get("length_mm"))
        W = flt(r.get("width_mm"))
        T = round(flt(r.get("thickness_mm")), 1)
        qty = max(1, cint(round(flt(r.get("qty") or 1))))
        if L <= 0 or W <= 0:
            continue
        mat = str(r.get("material_profile") or "MAT-OAK-40")
        part_name = str(r.get("part_name") or "Panel")
        role = str(r.get("component_role") or "")
        # Ensure L >= W for canonical checking
        a, b = (L, W) if L >= W else (W, L)
        fits_sheet = (a <= sw - 2 * margin and b <= sh - 2 * margin) or (
            allow_rotation and b <= sw - 2 * margin and a <= sh - 2 * margin
        )
        for q_i in range(qty):
            item = {
                "part_name": f"{part_name}" + (f" #{q_i + 1}" if qty > 1 else ""),
                "component_role": role,
                "material_profile": mat,
                "length_mm": L,
                "width_mm": W,
                "thickness_mm": T,
            }
            if not fits_sheet:
                oversized.append(item)
            else:
                groups[(mat, T)].append(item)

    palette = ["#8c5327", "#2f6f4e", "#2b5b84", "#7c4d8b", "#a16207"]
    sheets_out: list[dict] = []
    group_summaries: list[dict] = []
    global_sheet_idx = 0
    total_used_mm2 = 0.0
    total_sheet_mm2 = 0.0
    total_parts_nested = 0

    for g_idx, ((mat, thick), parts) in enumerate(sorted(groups.items())):
        # Largest area / longest side first (classic FFD heuristic)
        parts.sort(key=lambda p: (max(p["length_mm"], p["width_mm"]), p["length_mm"] * p["width_mm"]), reverse=True)
        accent = palette[g_idx % len(palette)]
        mat_sheets: list[_MaxRectsSheet] = []

        for part in parts:
            placed = False
            for sheet in mat_sheets:
                if sheet.try_place(part, allow_rotation=allow_rotation):
                    placed = True
                    break
            if not placed:
                ns = _MaxRectsSheet(sw, sh, kerf=kerf, margin=margin)
                if ns.try_place(part, allow_rotation=allow_rotation):
                    mat_sheets.append(ns)
                else:
                    oversized.append(part)

        g_used = sum(s.used_area_mm2() for s in mat_sheets)
        g_total = max(1.0, len(mat_sheets) * sw * sh)
        group_summaries.append({
            "material": mat,
            "thickness_mm": thick,
            "sheet_count": len(mat_sheets),
            "part_count": sum(len(s.placements) for s in mat_sheets),
            "utilization_pct": round((g_used / g_total) * 100.0, 1),
        })

        for local_i, s in enumerate(mat_sheets, start=1):
            global_sheet_idx += 1
            total_used_mm2 += s.used_area_mm2()
            total_sheet_mm2 += sw * sh
            total_parts_nested += len(s.placements)
            util = s.utilization_pct()
            sheets_out.append({
                "sheet_index": global_sheet_idx,
                "material": mat,
                "thickness_mm": thick,
                "sheet_length_mm": sw,
                "sheet_width_mm": sh,
                "part_count": len(s.placements),
                "utilization_pct": util,
                "waste_pct": round(max(0.0, 100.0 - util), 1),
                "placements": s.placements,
                "svg": _render_sheet_svg(global_sheet_idx, mat, sw, sh, s.placements, accent),
            })

    overall_util = round((total_used_mm2 / max(1.0, total_sheet_mm2)) * 100.0, 1) if sheets_out else 0.0
    dxf_content = _build_nested_dxf(sheets_out) if sheets_out else ""

    return {
        "sheet_length_mm": sw,
        "sheet_width_mm": sh,
        "kerf_mm": kerf,
        "margin_mm": margin,
        "allow_rotation": bool(allow_rotation),
        "total_sheets": len(sheets_out),
        "total_parts_nested": total_parts_nested,
        "overall_utilization_pct": overall_util,
        "overall_waste_pct": round(max(0.0, 100.0 - overall_util), 1),
        "groups": group_summaries,
        "sheets": sheets_out,
        "oversized_parts": oversized,
        "dxf_content": dxf_content,
    }


@frappe.whitelist(methods=["POST"])
def optimize_cnc_nesting(
    cutlist_json: str = "[]",
    cutlist_name: str = "",
    sheet_length_mm: float = 2440.0,
    sheet_width_mm: float = 1220.0,
    kerf_mm: float = 3.2,
    margin_mm: float = 10.0,
    allow_rotation: int = 1,
) -> dict:
    """Compute 2D CNC sheet nesting layouts + downloadable shop-floor .DXF from live CAD or a Cutlist Sheet."""
    _require_user()
    rows = []
    if cutlist_name and frappe.db.exists("Cutlist Takeoff Sheet", cutlist_name):
        doc = frappe.get_doc("Cutlist Takeoff Sheet", cutlist_name)
        doc.check_permission("read")
        for item in doc.get("items") or []:
            rows.append({
                "part_name": item.part_name,
                "component_role": item.component_role,
                "material_profile": item.material_profile or "MAT-OAK-40",
                "length_mm": flt(item.length_mm),
                "width_mm": flt(item.width_mm),
                "thickness_mm": flt(item.thickness_mm),
                "qty": flt(item.qty or 1),
            })
    else:
        rows = json.loads(cutlist_json) if isinstance(cutlist_json, str) else (cutlist_json or [])

    if not rows:
        frappe.throw(_("No cutlist panels found to nest. Build or import a 3D model first."))

    return nest_cutlist_parts(
        rows,
        sheet_length_mm=flt(sheet_length_mm or 2440.0),
        sheet_width_mm=flt(sheet_width_mm or 1220.0),
        kerf_mm=flt(kerf_mm if kerf_mm is not None else 3.2),
        margin_mm=flt(margin_mm if margin_mm is not None else 10.0),
        allow_rotation=bool(cint(allow_rotation)),
    )
