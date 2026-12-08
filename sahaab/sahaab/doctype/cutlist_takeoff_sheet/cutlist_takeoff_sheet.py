import frappe
from frappe.model.document import Document


class CutlistTakeoffSheet(Document):
    def validate(self):
        total_parts = 0
        total_area = 0.0
        total_linear = 0.0
        total_cost = 0.0
        for row in self.items or []:
            qty = float(row.qty or 0)
            total_parts += int(round(qty))
            if not row.area_sqm and row.length_mm and row.width_mm:
                row.area_sqm = round((float(row.length_mm) * float(row.width_mm) / 1_000_000.0) * qty, 4)
            if not row.linear_m and row.length_mm:
                row.linear_m = round((float(row.length_mm) / 1000.0) * qty, 3)
            total_area += float(row.area_sqm or 0)
            total_linear += float(row.linear_m or 0)
            if not row.amount and row.unit_rate:
                basis = float(row.area_sqm or 0) if float(row.area_sqm or 0) > 0 else (float(row.linear_m or 0) or qty)
                row.amount = round(basis * float(row.unit_rate), 2)
            total_cost += float(row.amount or 0)
        self.total_parts = total_parts
        self.total_area_sqm = round(total_area, 3)
        self.total_linear_m = round(total_linear, 3)
        self.total_material_cost = round(total_cost, 2)
