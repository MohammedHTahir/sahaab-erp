frappe.pages["bank-statement-reconciliation"].on_page_load = async function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("Bank Statement Reconciliation"),
    single_column: true,
  });

  async function render() {
    const r = await frappe.call({ method: "sahaab.api.banking.get_reconciliation_workspace" });
    const data = r.message || { statements: [], transactions: [], payment_entries: [] };
    const peOpts = (data.payment_entries || [])
      .map((p) => `<option value="${frappe.utils.escape_html(p.name)}">${frappe.utils.escape_html(p.name)} — ${frappe.utils.escape_html(p.party || "")} (${format_currency(p.paid_amount || 0)})</option>`)
      .join("");

    $(page.body).html(`
      <div style="max-width:1040px;margin:12px auto">
        <div style="background:#ffffff;border:1px solid #eae6de;border-radius:16px;padding:18px 20px;margin-bottom:16px">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px">
            <div>
              <h4 style="margin:0;color:#181715;font-weight:600">${__("Import Studio Bank Statement (CSV)")}</h4>
              <div style="font-size:12px;color:#68645c;margin-top:3px">${__("Columns: date, description, reference, amount (positive = deposit, negative = withdrawal)")}</div>
            </div>
            <button class="btn btn-primary" id="bank-import-btn">${__("+ Import CSV Statement")}</button>
          </div>
        </div>

        <div style="background:#ffffff;border:1px solid #eae6de;border-radius:16px;padding:18px 20px">
          <h4 style="margin-top:0;color:#181715;font-weight:600">${__("Bank Statement Transactions")} (${data.transactions.length})</h4>
          <div style="overflow-x:auto;-webkit-overflow-scrolling:touch">
          <table class="table table-bordered" style="font-size:12px;min-width:600px">
            <thead>
              <tr>
                <th>${__("Date")}</th>
                <th>${__("Description")}</th>
                <th style="text-align:end">${__("Amount")}</th>
                <th>${__("Status")}</th>
                <th>${__("Reconcile Payment Entry")}</th>
              </tr>
            </thead>
            <tbody>
              ${(data.transactions || []).map((t) => `
                <tr>
                  <td>${frappe.utils.escape_html(t.transaction_date || "")}</td>
                  <td><b>${frappe.utils.escape_html(t.description || "")}</b><div style="color:#68645c">${frappe.utils.escape_html(t.reference_number || "")}</div></td>
                  <td style="text-align:end;font-variant-numeric:tabular-nums">${format_currency(t.amount || 0)}</td>
                  <td><span class="indicator-pill ${t.match_status === "Reconciled" ? "green" : "orange"}">${frappe.utils.escape_html(t.match_status || "Unmatched")}</span></td>
                  <td>
                    ${t.match_status === "Reconciled"
                      ? `<span>${frappe.utils.escape_html(t.matched_payment_entry || __("Reconciled"))}</span>`
                      : `<div style="display:flex;gap:6px;flex-wrap:wrap">
                           <select class="form-control input-xs match-pe" data-txn="${t.name}"><option value="">${__("Mark Reconciled (Optional PE)...")}</option>${peOpts}</select>
                           <button class="btn btn-xs btn-default match-btn" data-txn="${t.name}">${__("Reconcile")}</button>
                         </div>`}
                  </td>
                </tr>`).join("") || `<tr><td colspan="5" style="text-align:center;color:#8c877e">${__("No bank transactions imported yet.")}</td></tr>`}
            </tbody>
          </table>
          </div>
        </div>
      </div>
    `);

    page.body[0].querySelector("#bank-import-btn").addEventListener("click", () => {
      const d = new frappe.ui.Dialog({
        title: __("Import Bank Statement CSV"),
        fields: [
          { fieldname: "statement_title", fieldtype: "Data", label: __("Statement Title"), reqd: 1, default: "Monthly Studio Operating Account" },
          { fieldname: "bank_account_label", fieldtype: "Data", label: __("Bank Account"), default: "Main Studio Operating" },
          { fieldname: "csv_text", fieldtype: "Code", label: __("CSV Content"), reqd: 1, default: "date,description,reference,amount\n2026-12-01,Al-Mansoor Villa Deposit,WIRE-8841,18500\n2026-12-02,European Oak Timber Supply,PO-204,-6400" },
        ],
        primary_action_label: __("Import"),
        primary_action: async (vals) => {
          d.hide();
          await frappe.call({ method: "sahaab.api.banking.import_bank_csv", type: "POST", args: vals });
          frappe.show_alert({ message: __("Bank statement imported"), indicator: "green" });
          render();
        },
      });
      d.show();
    });

    page.body[0].querySelectorAll(".match-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const txn = btn.dataset.txn;
        const pe = page.body[0].querySelector(`.match-pe[data-txn="${txn}"]`).value;
        await frappe.call({
          method: "sahaab.api.banking.match_transaction",
          type: "POST",
          args: { transaction_name: txn, matched_payment_entry: pe || "" },
        });
        frappe.show_alert({ message: __("Transaction reconciled"), indicator: "green" });
        render();
      });
    });
  }

  render();
};
