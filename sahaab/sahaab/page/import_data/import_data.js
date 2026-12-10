frappe.pages["import-data"].on_page_load = async function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("Import Studio Data (CSV)"),
    single_column: true,
  });

  const r = await frappe.call({ method: "sahaab.api.data_import.get_import_templates" });
  const templates = r.message || {};

  $(page.body).html(`
    <div style="max-width:860px;margin:12px auto;background:#ffffff;border:1px solid #eae6de;border-radius:16px;padding:24px;box-shadow:0 1px 2px rgba(24,23,21,0.025)">
      <h3 style="margin-top:0;color:#181715;font-weight:600">${__("Guided CSV Importer for Materials, Clients & CAD Assets")}</h3>
      <p style="color:#68645c;font-size:13px">${__("Download a clean template, fill it in Excel or Google Sheets, and import directly into Sahaab.")}</p>
      <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:16px 0">
        <select id="imp-target" class="form-control" style="max-width:280px;flex:1 1 200px">
          ${Object.entries(templates).map(([k, v]) => `<option value="${k}">${frappe.utils.escape_html(v.label)}</option>`).join("")}
        </select>
        <button class="btn btn-default" id="imp-dl-tpl">${__("Download CSV Template")}</button>
        <input type="file" id="imp-file" accept=".csv,text/csv" style="display:none" />
        <button class="btn btn-primary" id="imp-pick-file">${__("Upload CSV File")}</button>
      </div>
      <textarea id="imp-csv-box" class="form-control" rows="10" style="font-family:monospace;font-size:12px;background:#faf9f6;border-color:#e4dfd5"></textarea>
      <div style="margin-top:12px;display:flex;justify-content:flex-end;gap:8px">
        <button class="btn btn-primary" id="imp-run-btn">${__("Run Validated Import")}</button>
      </div>
      <div id="imp-result" style="margin-top:14px"></div>
    </div>
  `);

  const targetSel = page.body[0].querySelector("#imp-target");
  const csvBox = page.body[0].querySelector("#imp-csv-box");
  const syncSample = () => {
    const t = templates[targetSel.value];
    csvBox.value = t ? t.csv_content : "";
  };
  syncSample();
  targetSel.addEventListener("change", syncSample);

  page.body[0].querySelector("#imp-dl-tpl").addEventListener("click", () => {
    const t = templates[targetSel.value];
    if (!t) return;
    const blob = new Blob([t.csv_content], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `sahaab-${targetSel.value}-template.csv`;
    a.click();
  });

  const fileEl = page.body[0].querySelector("#imp-file");
  page.body[0].querySelector("#imp-pick-file").addEventListener("click", () => fileEl.click());
  fileEl.addEventListener("change", async (e) => {
    const f = e.target.files && e.target.files[0];
    if (f) csvBox.value = await f.text();
  });

  page.body[0].querySelector("#imp-run-btn").addEventListener("click", async () => {
    const res = await frappe.call({
      method: "sahaab.api.data_import.import_csv_records",
      type: "POST",
      freeze: true,
      args: { target: targetSel.value, csv_text: csvBox.value },
    });
    const m = res.message || {};
    page.body[0].querySelector("#imp-result").innerHTML = `
      <div class="alert alert-success">${frappe.utils.escape_html(m.message || "")}
        ${m.errors && m.errors.length ? `<pre style="margin-top:8px">${frappe.utils.escape_html(m.errors.join("\n"))}</pre>` : ""}
      </div>`;
  });
};
