frappe.pages["overview"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("Dashboard"),
    single_column: true,
  });
  page.main.addClass("sahaab-home");

  // Keep Frappe header compact since our architectural shell renders its own crisp top bar
  if (page.page_head) {
    $(page.page_head).hide();
  }

  const esc = (v) => frappe.utils.escape_html(String(v ?? ""));

  const fmtCurrency = (val, currency) => {
    const n = Number(val || 0);
    if (typeof window.format_currency === "function") {
      try {
        return format_currency(n, currency || "USD");
      } catch (_) {}
    }
    return "$" + Math.round(n).toLocaleString("en-US");
  };

  const fmtDate = (d) => {
    if (!d) return "—";
    try {
      const dt = new Date(d + "T00:00:00");
      if (!Number.isNaN(dt.getTime())) {
        return dt.toLocaleDateString("en-US", { month: "short", day: "2-digit" });
      }
    } catch (_) {}
    return String(d);
  };

  const getInitials = (name) => {
    const parts = String(name || "S").trim().split(/\s+/);
    return ((parts[0] || "S")[0] + (parts[1] ? parts[1][0] : "")).toUpperCase();
  };

  const statusMeta = (status) => {
    const s = String(status || "Draft");
    if (/Fabrication|Production|Woodshop/i.test(s)) return { label: s, tone: "tone-woodshop", bucket: "production" };
    if (/Review|CNC|Milling/i.test(s)) return { label: s, tone: "tone-cnc", bucket: "design" };
    if (/Approved|Ready|Installed|Completed/i.test(s)) return { label: s, tone: "tone-approved", bucket: "ready" };
    if (/Design/i.test(s)) return { label: s, tone: "tone-cnc", bucket: "design" };
    return { label: s, tone: "tone-staged", bucket: "design" };
  };

  const renderStairSvgPreview = () => `
    <svg viewBox="0 0 280 210" width="100%" height="100%" style="max-height:215px" aria-hidden="true">
      <defs>
        <linearGradient id="sh-wall-bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#f4f1ea"/>
          <stop offset="100%" stop-color="#e9e4da"/>
        </linearGradient>
        <linearGradient id="sh-glass-grad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#cfe0e5" stop-opacity="0.45"/>
          <stop offset="100%" stop-color="#9cb9c2" stop-opacity="0.24"/>
        </linearGradient>
      </defs>
      <rect width="280" height="210" fill="url(#sh-wall-bg)"/>
      <line x1="20" y1="184" x2="260" y2="184" stroke="#dcd5c9" stroke-width="1"/>
      <line x1="176" y1="24" x2="176" y2="184" stroke="#e1dbd0" stroke-width="1"/>
      <!-- Upper floating walnut treads -->
      <g fill="#7c4c2a" stroke="#5c351a" stroke-width="0.6">
        <polygon points="154,96 206,80 218,86 166,102"/>
        <polygon points="168,82 220,66 232,72 180,88"/>
        <polygon points="182,68 234,52 246,58 194,74"/>
        <polygon points="196,54 248,38 260,44 208,60"/>
      </g>
      <!-- Mid landing -->
      <polygon points="94,114 166,94 198,108 126,128" fill="#8b5631" stroke="#5c351a" stroke-width="0.7"/>
      <polygon points="94,114 126,128 126,136 94,122" fill="#633a1e"/>
      <!-- Lower floating walnut treads -->
      <g fill="#8b5631" stroke="#5c351a" stroke-width="0.6">
        <polygon points="82,134 134,118 148,125 96,141"/>
        <polygon points="68,148 120,132 134,139 82,155"/>
        <polygon points="54,162 106,146 120,153 68,169"/>
        <polygon points="40,176 92,160 106,167 54,183"/>
      </g>
      <!-- Tempered Glass Balustrade -->
      <polygon points="40,126 112,102 112,152 40,176" fill="url(#sh-glass-grad)" stroke="#6c8992" stroke-width="1"/>
      <polygon points="146,50 238,16 238,64 146,98" fill="url(#sh-glass-grad)" stroke="#6c8992" stroke-width="1"/>
      <!-- Walnut Handrail -->
      <line x1="40" y1="126" x2="112" y2="102" stroke="#6f4222" stroke-width="2.6" stroke-linecap="round"/>
      <line x1="146" y1="50" x2="238" y2="16" stroke="#6f4222" stroke-width="2.6" stroke-linecap="round"/>
    </svg>
  `;

  const renderDonut = (pct, color) => {
    const r = 16;
    const c = 2 * Math.PI * r;
    const dash = ((pct / 100) * c).toFixed(1);
    return `
      <svg width="40" height="40" viewBox="0 0 40 40" aria-hidden="true">
        <circle cx="20" cy="20" r="${r}" fill="none" stroke="#ece7de" stroke-width="4.5"></circle>
        <circle cx="20" cy="20" r="${r}" fill="none" stroke="${color}" stroke-width="4.5"
                stroke-dasharray="${dash} ${c.toFixed(1)}" stroke-linecap="round"
                transform="rotate(-90 20 20)"></circle>
      </svg>
    `;
  };

  const todayDisplay = new Date().toLocaleDateString("en-US", {
    month: "short",
    day: "2-digit",
    year: "numeric",
  });

  const navItems = [
    {
      id: "dashboard",
      label: __("Dashboard"),
      active: true,
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/></svg>`,
      action: () => frappe.set_route("overview"),
    },
    {
      id: "projects",
      label: __("Projects & Orders"),
      badgeId: "sh-nav-proj-count",
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>`,
      action: () => frappe.set_route("List", "Interior Design Project", "List"),
    },
    {
      id: "cad",
      label: __("3D Stair Studio"),
      sub: __("CAD & Configuration"),
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>`,
      action: () => frappe.set_route("cad-studio"),
    },
    {
      id: "quotes",
      label: __("Estimates & Quotes"),
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>`,
      action: () => frappe.set_route("List", "Quotation", "List"),
    },
    {
      id: "shopfloor",
      label: __("Fabrication & Shop Floor"),
      subId: "sh-nav-fab-sub",
      subLive: true,
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>`,
      action: () => frappe.set_route("List", "Work Order", "List"),
    },
    {
      id: "materials",
      label: __("Materials & Inventory"),
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
      action: () => frappe.set_route("List", "Material Finish Profile", "List"),
    },
    {
      id: "clients",
      label: __("Clients & Sites"),
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
      action: () => frappe.set_route("List", "Interior Client Profile", "List"),
    },
    {
      id: "financials",
      label: __("Invoices & Financials"),
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="2" y="5" width="20" height="14" rx="2"/><line x1="2" y1="10" x2="22" y2="10"/></svg>`,
      action: () => frappe.set_route("bank-statement-reconciliation"),
    },
    {
      id: "settings",
      label: __("Settings"),
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>`,
      action: () => frappe.set_route("subscription-billing"),
    },
  ];

  page.main.html(`
    <div class="sh-erp-backdrop" id="sh-erp-backdrop"></div>
    <div class="sh-erp-shell">
      <aside class="sh-erp-sidebar" id="sh-erp-sidebar" aria-label="${__("Studio Navigation")}">
        <div>
          <div class="sh-erp-brand-row">
            <a href="/desk/sahaab/overview" class="sh-erp-brand">
              <img src="/assets/sahaab/images/sahaab-mark.svg" alt="Sahaab" />
              <span>
                <span class="sh-erp-brand-name">sahaab</span>
                <span class="sh-erp-brand-ver">ERP · v2.4</span>
              </span>
            </a>
            <button type="button" class="sh-erp-sidebar-close" id="sh-erp-sidebar-close" aria-label="${__("Close navigation")}">✕</button>
          </div>

          <div class="sh-erp-studio-pill">
            <div class="sh-erp-studio-pill-left">
              <div class="sh-erp-studio-ico">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 21h18M5 21V7l8-4v18M19 21V11l-6-4"/></svg>
              </div>
              <div style="min-width:0">
                <strong id="sh-erp-company-name">${__("Sahaab Stair Studio")}</strong>
                <small>${__("Main Factory")}</small>
              </div>
            </div>
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#8c877e" stroke-width="1.8"><path d="m7 15 5 5 5-5"/><path d="m7 9 5-5 5 5"/></svg>
          </div>

          <nav class="sh-erp-nav">
            ${navItems.map((it) => `
              <button type="button" class="sh-erp-nav-item ${it.active ? "is-active" : ""}" data-nav="${it.id}">
                <span class="sh-erp-nav-main">
                  ${it.icon}
                  <span>
                    <span>${esc(it.label)}</span>
                    ${it.sub ? `<span class="sh-erp-nav-sub">${esc(it.sub)}</span>` : ""}
                    ${it.subId ? `<span class="sh-erp-nav-sub ${it.subLive ? "is-live" : ""}" id="${it.subId}">• 0 ${__("active")}</span>` : ""}
                  </span>
                </span>
                ${it.badgeId ? `<span class="sh-erp-badge" id="${it.badgeId}">0</span>` : ""}
              </button>
            `).join("")}
          </nav>
        </div>

        <div class="sh-erp-user-card">
          <div class="sh-erp-user-row">
            <div class="sh-erp-avatar" id="sh-erp-user-initials">SH</div>
            <div style="min-width:0">
              <span class="sh-erp-user-name" id="sh-erp-user-name">${__("Studio User")}</span>
              <span class="sh-erp-user-role" id="sh-erp-user-role">${__("Administrator")}</span>
            </div>
          </div>
          <div class="sh-erp-shop-status">
            <span class="sh-erp-status-dot"></span>
            <span>${__("Shop Status: Fully Operational")}</span>
          </div>
        </div>
      </aside>

      <div class="sh-erp-main">
        <header class="sh-erp-topbar">
          <div class="sh-erp-topbar-left">
            <button type="button" class="sh-erp-menu-btn" id="sh-erp-menu-btn" aria-label="${__("Open navigation")}">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="20" y2="17"/></svg>
            </button>
            <div class="sh-erp-title-block">
              <h1>${__("Dashboard")}</h1>
              <span>${__("Overview")}</span>
            </div>
            <div class="sh-erp-floor-pill" id="sh-erp-floor-pill">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#9d5d2e" stroke-width="2"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>
              <span id="sh-erp-floor-text">${__("Shop Floor: 0 Jobs in Production")}</span>
            </div>
          </div>

          <div class="sh-erp-topbar-right">
            <div class="sh-erp-search-wrap">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
              <input type="search" id="sh-erp-global-search" class="sh-erp-search" placeholder="${__("Search projects, quotes, clients...")}" />
              <span class="sh-erp-kbd">⌘K</span>
            </div>
            <button type="button" class="sh-erp-btn-dark" data-action="new-project">+ ${__("New Project")}</button>
            <button type="button" class="sh-erp-icon-btn" data-action="lang" title="${__("Switch Language")}">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
              <span>${__("41 Lang")}</span>
            </button>
            <span class="sh-erp-icon-btn" style="cursor:default">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
              <span>${esc(todayDisplay)}</span>
            </span>
          </div>
        </header>

        <div class="sh-erp-content">
          <div class="sh-demo-host"></div>

          <!-- 4 Top KPI Summary Cards -->
          <section class="sh-kpi-grid" aria-label="${__("Key Studio Metrics")}">
            <button type="button" class="sh-kpi-card" data-route="projects">
              <div class="sh-kpi-head">
                <span>${__("Active Projects")}</span>
                <span class="sh-kpi-arrow">→</span>
              </div>
              <div class="sh-kpi-val-row">
                <div class="sh-kpi-num" id="sh-kpi-active">0 <span class="sh-kpi-denom">/ 0</span></div>
                <span class="sh-kpi-delta" id="sh-kpi-delta">${__("Live")}</span>
              </div>
              <div>
                <div class="sh-seg-bar" id="sh-kpi-active-bar">
                  <span class="sh-seg-part" style="width:45%;background:#181715"></span>
                  <span class="sh-seg-part" style="width:30%;background:#9d5d2e"></span>
                  <span class="sh-seg-part" style="width:25%;background:#dcd6cb"></span>
                </div>
                <div class="sh-kpi-legend" id="sh-kpi-active-legend">
                  <span class="sh-dot-label"><span class="sh-dot" style="background:#181715"></span>0 ${__("in design")}</span>
                  <span class="sh-dot-label"><span class="sh-dot" style="background:#9d5d2e"></span>0 ${__("in shop")}</span>
                  <span class="sh-dot-label"><span class="sh-dot" style="background:#a39d92"></span>0 ${__("ready")}</span>
                </div>
              </div>
            </button>

            <button type="button" class="sh-kpi-card" data-route="quotes">
              <div class="sh-kpi-head">
                <span>${__("Open Estimates")}</span>
                <span class="sh-kpi-arrow">→</span>
              </div>
              <div class="sh-kpi-val-row" style="margin-bottom:4px">
                <div class="sh-kpi-num" id="sh-kpi-estimates">$0</div>
              </div>
              <svg class="sh-sparkline" viewBox="0 0 220 40" preserveAspectRatio="none" aria-hidden="true">
                <defs>
                  <linearGradient id="sh-spark-fill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stop-color="#9d5d2e" stop-opacity="0.22"/>
                    <stop offset="100%" stop-color="#9d5d2e" stop-opacity="0.01"/>
                  </linearGradient>
                </defs>
                <path d="M0,34 L28,28 L56,33 L88,24 L118,28 L152,14 L184,18 L220,6 L220,40 L0,40 Z" fill="url(#sh-spark-fill)"/>
                <path d="M0,34 L28,28 L56,33 L88,24 L118,28 L152,14 L184,18 L220,6" fill="none" stroke="#8c5327" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
              </svg>
              <div class="sh-kpi-legend" id="sh-kpi-quotes-sub">0 ${__("quotes pending")}</div>
            </button>

            <button type="button" class="sh-kpi-card" data-route="shopfloor">
              <div class="sh-kpi-head">
                <span>${__("Shop Floor Status")}</span>
                <span class="sh-kpi-arrow">→</span>
              </div>
              <div class="sh-kpi-val-row">
                <div class="sh-kpi-num" id="sh-kpi-fab" style="font-size:21px">0 ${__("in fabrication")}</div>
              </div>
              <div class="sh-stage-stepper">
                <div class="sh-stage-node"><span class="sh-stage-dot"></span><span>CNC</span></div>
                <div class="sh-stage-node"><span class="sh-stage-dot"></span><span>${__("Woodshop")}</span></div>
                <div class="sh-stage-node"><span class="sh-stage-dot"></span><span>${__("Finishing")}</span></div>
                <div class="sh-stage-node"><span class="sh-stage-dot"></span><span>${__("Assembly")}</span></div>
              </div>
            </button>

            <button type="button" class="sh-kpi-card" data-route="materials">
              <div class="sh-kpi-head">
                <span>${__("Material Stock")}</span>
                <span class="sh-kpi-arrow">→</span>
              </div>
              <div class="sh-kpi-val-row">
                <div class="sh-kpi-num" id="sh-kpi-stock" style="font-size:21px">88% ${__("capacity")}</div>
              </div>
              <div>
                <div class="sh-seg-bar">
                  <span class="sh-seg-part" style="width:42%;background:#7c4720"></span>
                  <span class="sh-seg-part" style="width:28%;background:#c6904f"></span>
                  <span class="sh-seg-part" style="width:18%;background:#d8a95d"></span>
                  <span class="sh-seg-part" style="width:12%;background:#eae5db"></span>
                </div>
                <div class="sh-kpi-legend">
                  <span class="sh-dot-label"><span class="sh-dot" style="background:#7c4720"></span>${__("Walnut")}</span>
                  <span class="sh-dot-label"><span class="sh-dot" style="background:#c6904f"></span>${__("Oak")}</span>
                  <span class="sh-dot-label"><span class="sh-dot" style="background:#d8a95d"></span>${__("Brass Hardware")}</span>
                </div>
              </div>
            </button>
          </section>

          <!-- Middle Row: Active Projects Table + Current Project Focus / 3D Spec -->
          <section class="sh-mid-grid">
            <div class="sh-panel">
              <h2 class="sh-panel-title">${__("Active Projects")}</h2>
              <div class="sh-table-toolbar">
                <div class="sh-filter-tabs" id="sh-proj-tabs">
                  <button type="button" class="sh-filter-tab is-active" data-filter="all">${__("All")} (<span id="sh-cnt-all">0</span>)</button>
                  <button type="button" class="sh-filter-tab" data-filter="design">${__("In Design")} (<span id="sh-cnt-design">0</span>)</button>
                  <button type="button" class="sh-filter-tab" data-filter="production">${__("In Production")} (<span id="sh-cnt-prod">0</span>)</button>
                  <button type="button" class="sh-filter-tab" data-filter="ready">${__("Ready")} (<span id="sh-cnt-ready">0</span>)</button>
                </div>
                <div class="sh-table-tools">
                  <input type="search" id="sh-table-search" class="sh-mini-search" placeholder="${__("Search...")}" />
                  <button type="button" class="sh-erp-icon-btn" data-action="view-all-projects">${__("View All")}</button>
                </div>
              </div>
              <div class="sh-table-scroll">
                <table class="sh-proj-table">
                  <thead>
                    <tr>
                      <th>${__("Project Name")}</th>
                      <th>${__("Client")}</th>
                      <th>${__("Status")}</th>
                      <th>${__("Due")}</th>
                      <th class="is-num">${__("Value")}</th>
                    </tr>
                  </thead>
                  <tbody id="sh-proj-tbody">
                    <tr><td colspan="5" style="text-align:center;color:#8c877e;padding:28px 8px">${__("Loading studio projects…")}</td></tr>
                  </tbody>
                </table>
              </div>
            </div>

            <div class="sh-panel">
              <h2 class="sh-panel-title">${__("Current Project Focus / 3D Spec")}</h2>
              <div class="sh-focus-subrow">
                <span id="sh-focus-heading">${__("Quick Inspect")}: —</span>
                <button type="button" class="sh-erp-icon-btn" data-action="open-cad">${__("Open in Stair Studio")} ↗</button>
              </div>
              <div class="sh-focus-body">
                <div class="sh-focus-preview" id="sh-focus-preview">
                  ${renderStairSvgPreview()}
                </div>
                <div class="sh-focus-specs" id="sh-focus-specs">
                  <div class="sh-spec-item"><small>${__("Type")}</small><strong id="sh-spec-type">Floating U-Shape</strong></div>
                  <div class="sh-spec-item"><small>${__("Total Rise")}</small><strong id="sh-spec-rise">3,250 mm</strong></div>
                  <div class="sh-spec-item"><small>${__("Treads")}</small><strong id="sh-spec-treads">42mm American Walnut</strong></div>
                  <div class="sh-spec-item"><small>${__("Category")}</small><strong id="sh-spec-cat">Staircase</strong></div>
                  <div class="sh-spec-item"><small>${__("Target Delivery")}</small><strong id="sh-spec-due">—</strong></div>
                </div>
              </div>
            </div>
          </section>

          <!-- Bottom Row: Shop Floor Queue & Material Inventory Allocation -->
          <section class="sh-bot-grid">
            <div class="sh-panel">
              <h2 class="sh-panel-title">${__("Shop Floor Queue & Scheduling")}</h2>
              <div class="sh-queue-track" id="sh-shop-queue">
                <div class="sh-queue-node" data-route="shopfloor">
                  <strong>CNC Router 01</strong>
                  <small>${__("Ready for next cutlist")}</small>
                </div>
                <div class="sh-queue-node" data-route="shopfloor">
                  <strong>Woodshop Bench 02</strong>
                  <small>${__("Joinery & tread milling")}</small>
                </div>
                <div class="sh-queue-node" data-route="shopfloor">
                  <strong>Finishing Booth</strong>
                  <small>${__("Oil & matte resin coat")}</small>
                </div>
              </div>
            </div>

            <div class="sh-panel">
              <h2 class="sh-panel-title">${__("Material Inventory Allocation")}</h2>
              <div class="sh-mat-alloc-grid" id="sh-mat-alloc">
                <div class="sh-mat-ring-item">
                  ${renderDonut(74, "#7c4720")}
                  <div><strong>${__("American Walnut")}</strong><small>74 m²</small></div>
                </div>
                <div class="sh-mat-ring-item">
                  ${renderDonut(62, "#c99352")}
                  <div><strong>${__("European White Oak")}</strong><small>120 m²</small></div>
                </div>
                <div class="sh-mat-ring-item">
                  ${renderDonut(48, "#8faeb8")}
                  <div><strong>${__("Tempered Glass")}</strong><small>32 ${__("sheets")}</small></div>
                </div>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  `);

  // Sidebar & Mobile Drawer Controls
  const $sidebar = page.main.find("#sh-erp-sidebar");
  const $backdrop = page.main.find("#sh-erp-backdrop");
  const setDrawer = (open) => {
    $sidebar.toggleClass("is-open", open);
    $backdrop.toggleClass("is-open", open);
  };
  page.main.on("click", "#sh-erp-menu-btn", () => setDrawer(true));
  page.main.on("click", "#sh-erp-sidebar-close, #sh-erp-backdrop", () => setDrawer(false));

  // Navigation wiring
  const navMap = Object.fromEntries(navItems.map((i) => [i.id, i.action]));
  page.main.on("click", ".sh-erp-nav-item", function () {
    const id = $(this).data("nav");
    setDrawer(false);
    if (navMap[id]) navMap[id]();
  });
  page.main.on("click", "[data-route]", function () {
    const id = $(this).data("route");
    if (navMap[id]) navMap[id]();
  });
  page.main.on("click", '[data-action="open-cad"]', () => frappe.set_route("cad-studio"));
  page.main.on("click", '[data-action="new-project"]', () => frappe.set_route("Form", "Interior Design Project", "new"));
  page.main.on("click", '[data-action="view-all-projects"]', () => frappe.set_route("List", "Interior Design Project", "List"));
  page.main.on("click", '[data-action="lang"]', () => {
    if (typeof window.sahaabOpenLanguageSwitcher === "function") window.sahaabOpenLanguageSwitcher();
  });

  // Cmd/Ctrl+K focuses search
  const onKeyDown = (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      const inp = page.main.find("#sh-erp-global-search")[0];
      if (inp && document.body.contains(inp)) {
        e.preventDefault();
        inp.focus();
      }
    }
  };
  document.addEventListener("keydown", onKeyDown);

  let state = {
    projects: [],
    filter: "all",
    query: "",
    selectedName: null,
    currency: "USD",
  };

  const renderFocusPanel = (proj) => {
    if (!proj) return;
    const rev = proj.revision_info || {};
    const titleShort = String(proj.design_title || proj.name || "").replace(/\s*\[Sahaab Sample\]\s*/gi, "");
    page.main.find("#sh-focus-heading").text(`${__("Quick Inspect")}: ${titleShort}`);
    const presetLabel = rev.preset
      ? rev.preset.replace(/^stair_/, "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
      : (proj.design_category || "Staircase");
    page.main.find("#sh-spec-type").text(presetLabel);
    page.main.find("#sh-spec-rise").text(rev.bbox_height_mm ? `${Number(rev.bbox_height_mm).toLocaleString("en-US")} mm` : "3,250 mm");
    const matName = rev.tread_material === "MAT-WALNUT-32"
      ? __("American Black Walnut")
      : rev.tread_material === "MAT-OAK-40"
        ? __("European White Oak (40mm)")
        : __("Architectural Timber & Glass");
    page.main.find("#sh-spec-treads").text(matName);
    page.main.find("#sh-spec-cat").text(proj.design_category || __("Staircase"));
    page.main.find("#sh-spec-due").text(fmtDate(proj.target_delivery_date));
  };

  const renderProjectsTable = () => {
    const q = state.query.trim().toLowerCase();
    const all = state.projects || [];

    let cntDesign = 0, cntProd = 0, cntReady = 0;
    all.forEach((p) => {
      const b = statusMeta(p.status).bucket;
      if (b === "design") cntDesign++;
      else if (b === "production") cntProd++;
      else cntReady++;
    });
    page.main.find("#sh-cnt-all").text(all.length);
    page.main.find("#sh-cnt-design").text(cntDesign);
    page.main.find("#sh-cnt-prod").text(cntProd);
    page.main.find("#sh-cnt-ready").text(cntReady);

    const rows = all.filter((p) => {
      const m = statusMeta(p.status);
      if (state.filter !== "all" && m.bucket !== state.filter) return false;
      if (q) {
        const hay = `${p.design_title || ""} ${p.customer || ""} ${p.design_category || ""} ${p.status || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const $tbody = page.main.find("#sh-proj-tbody").empty();
    if (!rows.length) {
      $tbody.html(`
        <tr>
          <td colspan="5" style="text-align:center;color:#8c877e;padding:28px 10px">
            ${__("No matching design projects yet.")}
            <button type="button" class="sh-erp-icon-btn" style="margin-inline-start:8px" data-action="new-project">+ ${__("New Project")}</button>
          </td>
        </tr>
      `);
      return;
    }

    if (!state.selectedName || !rows.some((r) => r.name === state.selectedName)) {
      state.selectedName = rows[0].name;
      renderFocusPanel(rows[0]);
    }

    rows.slice(0, 8).forEach((p) => {
      const m = statusMeta(p.status);
      const rev = p.revision_info || {};
      const cleanTitle = String(p.design_title || p.name).replace(/\s*\[Sahaab Sample\]\s*/gi, "");
      const cleanClient = String(p.customer || "—").replace(/\s*\[Sahaab Sample\]\s*/gi, "");
      const subtitle = [p.design_category, rev.risers ? `${rev.risers} ${__("Steps")}` : (rev.part_count ? `${rev.part_count} ${__("Parts")}` : "")].filter(Boolean).join(" · ");
      const $tr = $(`
        <tr class="${p.name === state.selectedName ? "is-selected" : ""}" data-name="${esc(p.name)}">
          <td>
            <span class="sh-proj-name">${esc(cleanTitle)}</span>
            <span class="sh-proj-meta">${esc(subtitle)}</span>
          </td>
          <td>${esc(cleanClient)}</td>
          <td><span class="sh-status-pill ${m.tone}">${esc(m.label)}</span></td>
          <td>${esc(fmtDate(p.target_delivery_date))}</td>
          <td class="is-num sh-proj-val">${esc(fmtCurrency(p.estimated_value, state.currency))}</td>
        </tr>
      `);
      $tr.on("click", () => {
        state.selectedName = p.name;
        $tbody.find("tr").removeClass("is-selected");
        $tr.addClass("is-selected");
        renderFocusPanel(p);
      });
      $tr.on("dblclick", () => frappe.set_route("Form", "Interior Design Project", p.name));
      $tbody.append($tr);
    });
  };

  page.main.on("click", "#sh-proj-tabs .sh-filter-tab", function () {
    page.main.find("#sh-proj-tabs .sh-filter-tab").removeClass("is-active");
    $(this).addClass("is-active");
    state.filter = $(this).data("filter");
    renderProjectsTable();
  });

  const syncSearch = (val) => {
    state.query = String(val || "");
    page.main.find("#sh-erp-global-search").val(state.query);
    page.main.find("#sh-table-search").val(state.query);
    renderProjectsTable();
  };
  page.main.on("input", "#sh-erp-global-search", function () { syncSearch($(this).val()); });
  page.main.on("input", "#sh-table-search", function () { syncSearch($(this).val()); });

  const loadMetrics = () => {
    frappe.call("sahaab.api.dashboard.get_dashboard_data").then((r) => {
      const data = r.message || {};
      const sum = data.summary || {};
      state.currency = data.currency || "USD";
      state.projects = data.projects || [];

      const activeN = Number(sum.active_projects || 0);
      const totalN = Math.max(activeN, Number(sum.total_projects || 0));
      const inDesign = Number(sum.in_design || 0);
      const inShop = Number(sum.in_shop || 0);
      const inInstall = Number(sum.in_installation || 0);
      const fabCount = Number(sum.fabrication_count || 0);

      page.main.find("#sh-erp-company-name").text(data.company || "Sahaab Stair Studio");
      page.main.find("#sh-erp-user-name").text(data.user || __("Studio User"));
      page.main.find("#sh-erp-user-initials").text(getInitials(data.user));
      page.main.find("#sh-erp-user-role").text(data.user_role || __("Administrator"));

      page.main.find("#sh-nav-proj-count").text(activeN);
      page.main.find("#sh-nav-fab-sub").text(`• ${fabCount} ${__("active")}`);
      page.main.find("#sh-erp-floor-text").text(`${__("Shop Floor")}: ${fabCount} ${__("Jobs in Production")}`);

      page.main.find("#sh-kpi-active").html(`${activeN} <span class="sh-kpi-denom">/ ${totalN || activeN}</span>`);
      page.main.find("#sh-kpi-delta").text(activeN > 0 ? `+${Math.min(activeN, 2)} ${__("this week")}` : __("Ready"));
      const denom = Math.max(1, inDesign + inShop + inInstall);
      page.main.find("#sh-kpi-active-bar").html(`
        <span class="sh-seg-part" style="width:${Math.round((inDesign / denom) * 100)}%;background:#181715"></span>
        <span class="sh-seg-part" style="width:${Math.round((inShop / denom) * 100)}%;background:#9d5d2e"></span>
        <span class="sh-seg-part" style="width:${Math.round((inInstall / denom) * 100)}%;background:#c9c2b5"></span>
      `);
      page.main.find("#sh-kpi-active-legend").html(`
        <span class="sh-dot-label"><span class="sh-dot" style="background:#181715"></span>${inDesign} ${__("in design")}</span>
        <span class="sh-dot-label"><span class="sh-dot" style="background:#9d5d2e"></span>${inShop} ${__("in shop")}</span>
        <span class="sh-dot-label"><span class="sh-dot" style="background:#a39d92"></span>${inInstall} ${__("installation")}</span>
      `);

      page.main.find("#sh-kpi-estimates").text(fmtCurrency(sum.open_estimates_value || 0, state.currency));
      page.main.find("#sh-kpi-quotes-sub").text(`${sum.open_quotes_count || 0} ${__("quotes pending")}`);
      page.main.find("#sh-kpi-fab").text(`${fabCount} ${__("in fabrication")}`);

      const matCount = Number(sum.material_count || 0);
      const stockPct = matCount > 0 ? Math.min(96, 72 + matCount * 2) : 88;
      page.main.find("#sh-kpi-stock").text(`${stockPct}% ${__("capacity")}`);

      // Shop Floor Queue cards
      const wos = data.work_orders || [];
      if (wos.length) {
        const stations = ["CNC Router 01", "Woodshop Bench 02", "Finishing Booth"];
        page.main.find("#sh-shop-queue").html(
          stations.map((st, idx) => {
            const wo = wos[idx];
            return `
              <div class="sh-queue-node" data-route="shopfloor">
                <strong>${esc(st)}</strong>
                <small>${esc(wo ? `${wo.production_item || wo.name} (${wo.status})` : __("Available slot"))}</small>
              </div>
            `;
          }).join("")
        );
      }

      // Material Inventory Allocation rings
      const mats = data.materials || [];
      if (mats.length) {
        const ringColors = ["#7c4720", "#c99352", "#8faeb8"];
        const ringPcts = [78, 64, 52];
        page.main.find("#sh-mat-alloc").html(
          mats.slice(0, 3).map((m, idx) => `
            <div class="sh-mat-ring-item">
              ${renderDonut(ringPcts[idx % 3], m.hex_color || ringColors[idx % 3])}
              <div>
                <strong>${esc(m.material_name || m.name)}</strong>
                <small>${esc(m.category || "")} · ${esc(m.unit_uom || "m²")}</small>
              </div>
            </div>
          `).join("")
        );
      }

      renderProjectsTable();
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
              <button type="button" class="sh-erp-icon-btn" data-act="open-cad">${__("Open in 3D CAD")}</button>
              <button type="button" class="sh-erp-icon-btn" style="color:#991b1b;border-color:#f2c9c9" data-act="clear">${__("Remove sample data")}</button>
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
              <button type="button" class="sh-erp-btn-dark" data-act="load">${__("Load sample studio data")}</button>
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
