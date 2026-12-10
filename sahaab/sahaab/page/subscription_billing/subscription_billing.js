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
    <div style="max-width:1060px;margin:12px auto;padding:0 4px">
      <div style="background:#ffffff;border:1px solid #eae6de;border-radius:16px;padding:22px 24px;margin-bottom:20px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:16px;box-shadow:0 1px 2px rgba(24,23,21,0.025)">
        <div>
          <div style="font-size:11px;text-transform:uppercase;letter-spacing:.06em;font-weight:600;color:#9d5d2e">${__("Active Workspace Plan")}</div>
          <h2 style="margin:6px 0 0;color:#181715;font-size:22px;font-weight:600;display:flex;align-items:center;gap:10px;flex-wrap:wrap">${frappe.utils.escape_html((data.plan_code || "trial").toUpperCase())} <span style="font-size:12px;font-weight:600;padding:3px 10px;border-radius:999px;background:#ecf6f0;border:1px solid #cbe5d6;color:#2f6f4e">${frappe.utils.escape_html(data.subscription_status || "trialing")}</span></h2>
        </div>
        <div style="display:flex;gap:24px;flex-wrap:wrap">
          <div><div style="font-size:11.5px;color:#8c877e">${__("Studio Seats")}</div><div style="font-size:19px;font-weight:600;color:#181715;font-variant-numeric:tabular-nums">${u.users} / ${u.max_users}</div></div>
          <div><div style="font-size:11.5px;color:#8c877e">${__("Design Projects")}</div><div style="font-size:19px;font-weight:600;color:#181715;font-variant-numeric:tabular-nums">${u.projects} / ${u.max_projects}</div></div>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px">
        ${(data.plans || []).map((p) => `
          <div style="background:#ffffff;border:${p.code === data.plan_code ? "1.5px solid #9d5d2e" : "1px solid #eae6de"};border-radius:16px;padding:22px;display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 1px 2px rgba(24,23,21,0.025)">
            <div>
              <h3 style="margin:0 0 6px 0;color:#181715;font-weight:600">${frappe.utils.escape_html(p.name)}</h3>
              <div style="font-size:30px;font-weight:600;color:#181715;margin-bottom:12px;font-variant-numeric:tabular-nums">$${p.price_monthly_usd}<span style="font-size:13px;font-weight:500;color:#8c877e">/${__("mo")}</span></div>
              <ul style="padding-inline-start:18px;font-size:13px;color:#5b574f;line-height:1.65">
                ${(p.highlights || []).map((h) => `<li>${frappe.utils.escape_html(h)}</li>`).join("")}
              </ul>
            </div>
            <button class="btn upgrade-plan-btn" data-plan="${p.code}" style="margin-top:16px;width:100%;padding:9px 16px;border-radius:999px;background:${p.code === data.plan_code ? "#f5f2ec" : "#181715"};border:1px solid ${p.code === data.plan_code ? "#e4dfd5" : "#181715"};color:${p.code === data.plan_code ? "#181715" : "#ffffff"};font-weight:500">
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
