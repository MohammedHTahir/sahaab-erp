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

  let selectedInterval = data.billing_cycle === "year" ? "year" : "month";

  function pct(used, maxVal) {
    if (!maxVal || maxVal <= 0) return 0;
    return Math.min(100, Math.round((used / maxVal) * 100));
  }

  function render() {
    const u = data.usage || { users: 1, max_users: 5, projects: 0, max_projects: 25 };
    const status = (data.subscription_status || "trialing").toLowerCase();
    const isExpired = Boolean(data.is_trial_expired) || status === "cancelled" || status === "past_due";
    const isYear = selectedInterval === "year";

    let statusNote = "";
    if (status === "trialing" && data.trial_days_left !== null && data.trial_days_left !== undefined) {
      statusNote =
        data.trial_days_left < 0
          ? __("Free trial ended — upgrade below to keep creating projects & users.")
          : __("{0} days left in free trial (ends {1})", [data.trial_days_left, data.trial_ends_on || ""]);
    } else if (status === "active" && data.current_period_end) {
      statusNote = __("Active ({0}) · Renews {1}", [
        data.billing_cycle === "year" ? __("Annual") : __("Monthly"),
        data.current_period_end,
      ]);
    } else if (status === "past_due") {
      statusNote = __("Payment past due — please update your payment method in the billing portal.");
    } else if (status === "cancelled") {
      statusNote = __("Subscription cancelled — select a plan below to reactivate.");
    }

    const badgeBg = isExpired ? "#fef2f2" : "#ecf6f0";
    const badgeBorder = isExpired ? "#fecaca" : "#cbe5d6";
    const badgeColor = isExpired ? "#991b1b" : "#2f6f4e";

    $(page.body).html(`
      <div style="max-width:1060px;margin:12px auto;padding:0 4px">
        ${isExpired ? `
          <div style="background:#fef2f2;border:1px solid #fecaca;color:#991b1b;border-radius:14px;padding:14px 18px;margin-bottom:16px;font-size:13.5px;font-weight:500">
            ${frappe.utils.escape_html(statusNote || __("Your workspace requires an active plan to create new projects or studio seats."))}
          </div>
        ` : ""}

        <div style="background:#ffffff;border:1px solid #eae6de;border-radius:16px;padding:22px 24px;margin-bottom:20px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:18px;box-shadow:0 1px 2px rgba(24,23,21,0.025)">
          <div>
            <div style="font-size:11px;text-transform:uppercase;letter-spacing:.06em;font-weight:600;color:#9d5d2e">${__("Active Workspace Plan")}</div>
            <h2 style="margin:6px 0 4px;color:#181715;font-size:22px;font-weight:600;display:flex;align-items:center;gap:10px;flex-wrap:wrap">
              ${frappe.utils.escape_html((data.plan_code || "trial").toUpperCase())}
              <span style="font-size:12px;font-weight:600;padding:3px 10px;border-radius:999px;background:${badgeBg};border:1px solid ${badgeBorder};color:${badgeColor}">
                ${frappe.utils.escape_html(status)}
              </span>
            </h2>
            ${statusNote ? `<div style="font-size:12.5px;color:#6c685f">${frappe.utils.escape_html(statusNote)}</div>` : ""}
          </div>

          <div style="display:flex;gap:24px;flex-wrap:wrap;align-items:center">
            <div style="min-width:120px">
              <div style="font-size:11.5px;color:#8c877e">${__("Studio Seats")}</div>
              <div style="font-size:19px;font-weight:600;color:#181715;font-variant-numeric:tabular-nums">${u.users} / ${u.max_users}</div>
              <div style="height:5px;background:#f0ece4;border-radius:99px;overflow:hidden;margin-top:4px">
                <div style="height:100%;width:${pct(u.users, u.max_users)}%;background:${pct(u.users, u.max_users) >= 90 ? "#b91c1c" : "#8c5327"}"></div>
              </div>
            </div>
            <div style="min-width:120px">
              <div style="font-size:11.5px;color:#8c877e">${__("Design Projects")}</div>
              <div style="font-size:19px;font-weight:600;color:#181715;font-variant-numeric:tabular-nums">${u.projects} / ${u.max_projects}</div>
              <div style="height:5px;background:#f0ece4;border-radius:99px;overflow:hidden;margin-top:4px">
                <div style="height:100%;width:${pct(u.projects, u.max_projects)}%;background:${pct(u.projects, u.max_projects) >= 90 ? "#b91c1c" : "#2f6f4e"}"></div>
              </div>
            </div>
            ${data.has_billing_portal ? `
              <button type="button" class="btn sh-portal-btn" style="padding:9px 16px;border-radius:999px;background:#faf8f4;border:1px solid #dfd9cd;color:#181715;font-weight:500;font-size:13px">
                ${__("Manage Billing & Invoices")} ↗
              </button>
            ` : ""}
          </div>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:16px">
          <div style="font-size:13px;color:#6c685f">${__("Choose your billing cycle and workspace capacity:")}</div>
          <div style="display:inline-flex;gap:4px;padding:4px;background:#f4f1ea;border:1px solid #e4dfd5;border-radius:999px">
            <button type="button" class="sh-cycle-btn" data-cycle="month" style="border:none;border-radius:999px;padding:6px 14px;font-size:12.5px;font-weight:600;cursor:pointer;background:${isYear ? "transparent" : "#181715"};color:${isYear ? "#6c685f" : "#ffffff"}">
              ${__("Monthly")}
            </button>
            <button type="button" class="sh-cycle-btn" data-cycle="year" style="border:none;border-radius:999px;padding:6px 14px;font-size:12.5px;font-weight:600;cursor:pointer;background:${isYear ? "#181715" : "transparent"};color:${isYear ? "#ffffff" : "#6c685f"}">
              ${__("Annual (Save 20%)")}
            </button>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px">
          ${(data.plans || []).map((p) => {
            const isCurrent = p.code === data.plan_code && status === "active" && (data.billing_cycle || "month") === selectedInterval;
            const displayPrice = isYear ? (p.price_annual_monthly_usd || Math.round((p.price_annual_usd || p.price_monthly_usd * 10) / 12)) : p.price_monthly_usd;
            const subline = isYear
              ? __("Billed ${0} annually", [(p.price_annual_usd || p.price_monthly_usd * 10).toLocaleString("en-US")])
              : __("Billed monthly · cancel anytime");
            return `
              <div style="background:#ffffff;border:${p.code === data.plan_code ? "1.5px solid #9d5d2e" : "1px solid #eae6de"};border-radius:16px;padding:22px;display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 1px 2px rgba(24,23,21,0.025)">
                <div>
                  <h3 style="margin:0 0 6px 0;color:#181715;font-weight:600">${frappe.utils.escape_html(p.name)}</h3>
                  <div style="font-size:30px;font-weight:600;color:#181715;margin-bottom:2px;font-variant-numeric:tabular-nums">$${displayPrice}<span style="font-size:13px;font-weight:500;color:#8c877e">/${__("mo")}</span></div>
                  <div style="font-size:12px;color:#8c877e;margin-bottom:12px">${frappe.utils.escape_html(subline)}</div>
                  <ul style="padding-inline-start:18px;font-size:13px;color:#5b574f;line-height:1.65">
                    ${(p.highlights || []).map((h) => `<li>${frappe.utils.escape_html(h)}</li>`).join("")}
                  </ul>
                </div>
                <button class="btn upgrade-plan-btn" data-plan="${p.code}" ${isCurrent ? "disabled" : ""} style="margin-top:16px;width:100%;padding:9px 16px;border-radius:999px;background:${isCurrent ? "#f5f2ec" : "#181715"};border:1px solid ${isCurrent ? "#e4dfd5" : "#181715"};color:${isCurrent ? "#181715" : "#ffffff"};font-weight:500">
                  ${isCurrent ? __("Current Plan") : __("Select {0}", [p.name])}
                </button>
              </div>
            `;
          }).join("")}
        </div>
      </div>
    `);

    page.body[0].querySelectorAll(".sh-cycle-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedInterval = btn.dataset.cycle === "year" ? "year" : "month";
        render();
      });
    });

    const portalBtn = page.body[0].querySelector(".sh-portal-btn");
    if (portalBtn) {
      portalBtn.addEventListener("click", async () => {
        portalBtn.disabled = true;
        try {
          const r = await frappe.call({
            method: "sahaab.api.billing.create_billing_portal_session",
            type: "POST",
          });
          if (r.message && r.message.portal_url) {
            window.open(r.message.portal_url, "_blank", "noopener");
          } else {
            frappe.msgprint(__("Billing portal is available after activating a paid plan."));
          }
        } finally {
          portalBtn.disabled = false;
        }
      });
    }

    page.body[0].querySelectorAll(".upgrade-plan-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const plan = btn.dataset.plan;
        const r = await frappe.call({
          method: "sahaab.api.billing.create_upgrade_checkout",
          type: "POST",
          args: { plan_code: plan, interval: selectedInterval },
        });
        if (r.message && r.message.checkout_url) {
          window.location.href = r.message.checkout_url;
        }
      });
    });
  }

  render();
};
