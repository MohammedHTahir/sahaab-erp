import frappe
from frappe import _
from frappe.model.document import Document


class SiteInstallation(Document):
    def validate(self):
        if self.status == "Handed Over":
            for row in self.checklist_items or []:
                if row.is_required and row.result != "Pass":
                    frappe.throw(
                        _("All required installation QA checklist items must Pass before handover: {0}").format(
                            row.check_item
                        )
                    )
            if not (self.client_signoff_name or "").strip():
                frappe.throw(_("Record the client representative sign-off name before marking Handed Over."))
