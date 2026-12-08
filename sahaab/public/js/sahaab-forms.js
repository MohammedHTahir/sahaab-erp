/* Sahaab Desk Form Enhancements: 1-Click Launch into Browser 3D CAD Studio & CAD-to-ERP Bridge */

frappe.ui.form.on("Interior Design Project", {
  refresh(frm) {
    if (!frm.is_new()) {
      frm.add_custom_button(__("Open in 3D CAD Studio"), () => {
        frappe.route_options = {
          design_project: frm.doc.name,
          revision: frm.doc.active_revision || "",
        };
        frappe.set_route("cad-studio");
      }).addClass("btn-primary");
    }
  },
});

frappe.ui.form.on("Sahaab Design Revision", {
  refresh(frm) {
    if (!frm.is_new()) {
      frm.add_custom_button(__("Open Revision in 3D CAD"), () => {
        frappe.route_options = {
          design_project: frm.doc.design_project,
          revision: frm.doc.name,
        };
        frappe.set_route("cad-studio");
      });
      frm.add_custom_button(__("Generate ERPNext BOM & Quotation"), () => {
        frappe.confirm(
          __("Generate an ERPNext BOM (with material waste factors) and Draft Quotation directly from this 3D CAD revision?"),
          () => {
            frappe.dom.freeze(__("Generating ERPNext BOM & Quotation…"));
            frappe.call({
              method: "sahaab.api.cad_studio.generate_erp_from_revision",
              type: "POST",
              args: { revision_name: frm.doc.name, create_bom: 1, create_quotation: 1 },
            }).then((r) => {
              const res = r.message || {};
              frappe.msgprint({
                title: __("ERPNext Records Generated"),
                indicator: "green",
                message: `${__("BOM")}: <b>${frappe.utils.escape_html(res.bom || "—")}</b><br>${__("Quotation")}: <b>${frappe.utils.escape_html(res.quotation || "—")}</b>`,
              });
              frm.reload_doc();
            }).finally(() => frappe.dom.unfreeze());
          }
        );
      }, __("Actions"));
    }
  },
});
