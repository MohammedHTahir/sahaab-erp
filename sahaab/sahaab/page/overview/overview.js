frappe.pages["overview"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("Sahaab Studio"),
    single_column: true,
  });
  page.main.addClass("sahaab-home");

  page.set_primary_action(__("Open 3D CAD Studio"), () => frappe.set_route("cad-studio"), "cube");
  page.add_inner_button(__("Language"), () => {
    if (typeof window.sahaabOpenLanguageSwitcher === "function") window.sahaabOpenLanguageSwitcher();
  });
  if (frappe.user && frappe.user.has_role && frappe.user.has_role("System Manager")) {
    page.add_inner_button(__("Import Data"), () => frappe.set_route("import-data"));
    page.add_inner_button(__("Subscription & Billing"), () => frappe.set_route("subscription-billing"));
  }

  const shortcuts = [
    { label: __("Browser 3D CAD Studio"), route: ["cad-studio"], detail: __("Import AutoCAD DXF/DWG/STEP/OBJ/STL/GLB, design parametric stairs & furniture, generate BOMs") },
    { label: __("Interior Design Projects"), route: ["List", "Interior Design Project", "List"], detail: __("Staircases, bespoke furniture, kitchens, millwork & full fit-outs") },
    { label: __("CAD Model Library"), route: ["List", "CAD Model Asset", "List"], detail: __("Reusable AutoCAD profiles, steel brackets, treads & furniture assemblies") },
    { label: __("Workshop Cutlists & BOMs"), route: ["List", "Cutlist Takeoff Sheet", "List"], detail: __("Board m², linear metal, glass takeoffs synced to ERPNext BOM & Quotations") },
    { label: __("Site Surveys & Laser Dims"), route: ["List", "Site Survey", "List"], detail: __("Floor-to-floor heights, openings, DXF site plans & FFL verification") },
    { label: __("Site Installations & Snags"), route: ["List", "Site Installation", "List"], detail: __("Crew scheduling, QA checklists, snag resolution & signed client handover") },
    { label: __("Material Finish Profiles"), route: ["List", "Material Finish Profile", "List"], detail: __("Oak, walnut, steel, glass & stone rates, waste % and 3D PBR swatches") },
    { label: __("Studio Clients & Architects"), route: ["List", "Interior Client Profile", "List"], detail: __("Homeowners, architecture firms, developers & commercial fit-out accounts") },
  ];

  page.main.html(`
    <section class="sh-hero">
      <div>
        <div class="sh-eyebrow">${__("INTERIOR DESIGN, BESPOKE STAIRS & MILLWORK ERP")}</div>
        <h1>${__("Design in 3D. Fabricate with precision.")}</h1>
        <p>${__("Import AutoCAD 3D models, build parametric staircases and custom furniture in your browser, and turn every revision into an ERPNext BOM, quotation, work order, and site handover.")}</p>
        <div class="sh-hero-actions">
          <button type="button" class="sh-btn-primary" data-action="open-cad">${__("Launch 3D CAD Studio")} ↗</button>
          <button type="button" class="sh-btn-ghost" data-action="new-project">${__("New Design Project")}</button>
        </div>
      </div>
      <div class="sh-hero-mark" aria-hidden="true">
        <img src="/assets/sahaab/images/sahaab-mark.svg" alt="" width="64" height="64">
      </div>
    </section>
    <div class="sh-demo-host"></div>
    <section class="sh-sec">
      <div class="sh-sec-head"><h2>${__("Studio operations overview")}</h2><p>${__("Live design, fabrication, and installation records across your studio")}</p></div>
      <div class="sh-metrics"><div class="sh-loading">${__("Loading studio KPIs…")}</div></div>
    </section>
    <section class="sh-sec">
      <div class="sh-sec-head"><h2>${__("Core studio workflows")}</h2><p>${__("Jump straight into 3D CAD design, workshop takeoffs, or site execution")}</p></div>
      <div class="sh-shortcuts"></div>
    </section>
  `);

  page.main.on("click", '[data-action="open-cad"]', () => frappe.set_route("cad-studio"));
  page.main.on("click", '[data-action="new-project"]', () => frappe.set_route("Form", "Interior Design Project", "new"));

  const $scHost = page.main.find(".sh-shortcuts");
  shortcuts.forEach((s) => {
    const $btn = $(`
      <button type="button" class="sh-shortcut">
        <span><strong>${frappe.utils.escape_html(s.label)}</strong><small>${frappe.utils.escape_html(s.detail)}</small></span>
        <span class="sh-arrow" aria-hidden="true">→</span>
      </button>
    `);
    $btn.on("click", () => frappe.set_route(...s.route));
    $scHost.append($btn);
  });

  const loadMetrics = () => {
    frappe.call("sahaab.api.dashboard.get_dashboard_data").then((r) => {
      const cards = (r.message && r.message.cards) || [];
      const $host = page.main.find(".sh-metrics").empty();
      cards.forEach((c) => {
        const val = c.value === null ? "—" : frappe.format(c.value, { fieldtype: "Int" });
        const $card = $(`
          <button type="button" class="sh-metric">
            <span class="sh-metric-label">${frappe.utils.escape_html(c.label)}</span>
            <strong class="sh-metric-value">${val}</strong>
            <span class="sh-metric-foot">${__("View records")} ↗</span>
          </button>
        `);
        $card.on("click", () => frappe.set_route("List", c.doctype, "List"));
        $host.append($card);
      });
    });
  };

  const loadDemoBanner = () => {
    const $host = page.main.find(".sh-demo-host");
    frappe.call({ method: "sahaab.api.demo_data.get_demo_status", silent: true }).then((r) => {
      const st = r.message || {};
      $host.empty();
      if (!st.allowed) return;
      if (st.demo_loaded) {
        const $bar = $(`
          <section class="sh-demo-bar is-active">
            <div>
              <span class="sh-demo-pill">${__("SAMPLE STUDIO DATA ACTIVE")}</span>
              <p>${__("Sample luxury villa staircase, walnut conference table, wardrobe project, site survey, and installation checklist are loaded.")}</p>
            </div>
            <div class="sh-demo-btns">
              <button type="button" class="btn btn-default btn-sm" data-act="open-cad">${__("Open in 3D CAD")}</button>
              <button type="button" class="btn btn-danger btn-sm" data-act="clear">${__("Remove sample data")}</button>
            </div>
          </section>
        `);
        $bar.on("click", '[data-act="open-cad"]', () => frappe.set_route("cad-studio"));
        $bar.on("click", '[data-act="clear"]', () => {
          frappe.confirm(__("Remove all Sahaab sample studio records?"), () => {
            frappe.call({ method: "sahaab.api.demo_data.clear_demo_data", type: "POST" }).then((res) => {
              frappe.show_alert({ message: (res.message && res.message.message) || __("Sample data removed."), indicator: "green" });
              loadMetrics();
              loadDemoBanner();
            });
          });
        });
        $host.append($bar);
      } else if (st.is_empty_workspace) {
        const $bar = $(`
          <section class="sh-demo-bar">
            <div>
              <span class="sh-demo-pill">${__("GUIDED FIRST-RUN")}</span>
              <p>${__("Load a removable sample studio portfolio (floating oak staircase, walnut table, kitchen millwork, 3D revisions, and site survey) in one click.")}</p>
            </div>
            <div class="sh-demo-btns">
              <button type="button" class="btn btn-primary btn-sm" data-act="load">${__("Load sample studio data")}</button>
            </div>
          </section>
        `);
        $bar.on("click", '[data-act="load"]', function () {
          $(this).prop("disabled", true).text(__("Loading…"));
          frappe.call({ method: "sahaab.api.demo_data.load_demo_data", type: "POST" }).then((res) => {
            frappe.show_alert({ message: (res.message && res.message.message) || __("Sample data loaded."), indicator: "green" });
            loadMetrics();
            loadDemoBanner();
          });
        });
        $host.append($bar);
      }
    });
  };

  loadMetrics();
  loadDemoBanner();
};
