frappe.pages["subscription-billing"].on_page_load = async function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("Subscription & Billing"),
    single_column: true,
  });

  async function loadSummary() {
    const r = await frappe.call({ method: "sahaab.api.billing.get_billing_summary" });
    return r.message || {};
  }

  let data = await loadSummary();

  // Bounded 8-attempt confirmation poll after returning from checkout (?upgraded=1)
  const params = new URLSearchParams(window.location.search);
  if (params.get("upgraded") === "1" && data.subscription_status !== "active") {
    for (let attempt = 0; attempt < 8; attempt++) {
      await new Promise((res) => setTimeout(res, 1500));
      data = await loadSummary();
      if (data.subscription_status === "active") break;
    }
  }

  const u = data.usage || { users: 1, max_users: 5, projects: 0, max_projects: 25 };
  $(page.body).html(`
    <div style="max-width:1060px;margin:12px auto">
      <div style="background:#141923;color:#f8fafc;border-radius:16px;padding:22px;margin-bottom:20px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:16px">
        <div>
          <div style="font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#c58b4e">${__("Active Workspace Plan")}</div>
          <h2 style="margin:4px 0;color:#ffffff">${frappe.utils.escape_html((data.plan_code || "trial").toUpperCase())} · <span style="font-size:14px;color:#5eead4">${frappe.utils.escape_html(data.subscription_status || "trialing")}</span></h2>
        </div>
        <div style="display:flex;gap:20px">
          <div><div style="font-size:11px;color:#94a3b8">${__("Studio Seats")}</div><div style="font-size:18px;font-weight:700">${u.users} / ${u.max_users}</div></div>
          <div><div style="font-size:11px;color:#94a3b8">${__("Design Projects")}</div><div style="font-size:18px;font-weight:700">${u.projects} / ${u.max_projects}</div></div>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px">
        ${(data.plans || []).map((p) => `
          <div style="background:#fff;border:1px solid ${p.code === data.plan_code ? "#c58b4e" : "#e2ddd3"};border-radius:14px;padding:20px;display:flex;flex-direction:column;justify-content:space-between">
            <div>
              <h3 style="margin:0 0 6px 0;color:#141923">${frappe.utils.escape_html(p.name)}</h3>
              <div style="font-size:28px;font-weight:800;color:#141923;margin-bottom:12px">$${p.price_monthly_usd}<span style="font-size:13px;font-weight:500;color:#64748b">/${__("mo")}</span></div>
              <ul style="padding-inline-start:18px;font-size:13px;color:#334155;line-height:1.6">
                ${(p.highlights || []).map((h) => `<li>${frappe.utils.escape_html(h)}</li>`).join("")}
              </ul>
            </div>
            <button class="btn btn-primary upgrade-plan-btn" data-plan="${p.code}" style="margin-top:14px;width:100%;background:#c58b4e;border-color:#c58b4e;color:#111827;font-weight:700">
              ${p.code === data.plan_code ? __("Current Plan") : __("Select {0}", [p.name])}
            </button>
          </div>
        `).join("")}
      </div>
    </div>
  `);

  page.body[0].querySelectorAll(".upgrade-plan-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const plan = btn.dataset.plan;
      const r = await frappe.call({
        method: "sahaab.api.billing.create_upgrade_checkout",
        type: "POST",
        args: { plan_code: plan },
      });
      if (r.message && r.message.checkout_url) {
        window.location.href = r.message.checkout_url;
      }
    });
  });
};
