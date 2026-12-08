(() => {
  const STUDIO_HOME = "overview";

  const sanitizeBoot = () => {
    if (!window.frappe || !frappe.boot) return;
    const app = {
      name: "sahaab",
      title: "Sahaab",
      logo: "/assets/sahaab/images/sahaab-mark.svg",
      route: "/desk/sahaab/" + STUDIO_HOME,
    };
    frappe.boot.apps_data = { apps: [app], is_desk_apps: 1, default_path: "/desk/sahaab/" + STUDIO_HOME };
    frappe.boot.home_shell = "Sahaab";
  };

  const applyBrand = () => {
    if (!document.body) return;
    document.body.classList.add("sahaab-desk");
    document.title = document.title.replace(/ERPNext/gi, "Sahaab").replace(/Frappe/gi, "Sahaab");
    const brand = document.querySelector(".navbar .navbar-brand");
    if (brand && !brand.querySelector(".sahaab-brand")) {
      brand.innerHTML = '<span class="sahaab-brand"><img src="/assets/sahaab/images/sahaab-mark.svg" alt=""><span>Sahaab</span></span>';
      brand.setAttribute("href", "/desk/sahaab/" + STUDIO_HOME);
    }
  };

  let cachedLangs = null;
  const openLanguageSwitcher = () => {
    if (!window.frappe || !frappe.ui || !frappe.ui.Dialog) return;
    const render = (payload) => {
      const current = String((payload && payload.current) || (frappe.boot && frappe.boot.lang) || "en");
      const list = Array.isArray(payload && payload.languages) ? payload.languages : [];
      const esc = frappe.utils.escape_html;
      const itemsHtml = list.map((it) => {
        const active = it.code === current || it.po_code === current;
        const s = `${it.native || ""} ${it.name || ""} ${it.code || ""}`.toLowerCase();
        return `<button type="button" class="sh-lang-opt ${active ? "is-active" : ""}" data-code="${esc(it.code)}" data-search="${esc(s)}">
          <span><strong>${esc(it.native)}</strong>${it.native !== it.name ? `<small>${esc(it.name)}</small>` : ""}</span>
          <span>${it.rtl ? `<em class="sh-rtl-tag">RTL</em>` : ""}${active ? " ✓" : ""}</span>
        </button>`;
      }).join("");
      const d = new frappe.ui.Dialog({
        title: __("Language"),
        fields: [{
          fieldtype: "HTML",
          fieldname: "lang_ui",
          options: `<div class="sh-lang-dlg">
            <input type="search" class="form-control sh-lang-q" placeholder="${__("Search 41 languages...")}">
            <div class="sh-lang-grid">${itemsHtml}</div>
          </div>`,
        }],
      });
      d.show();
      const $w = d.$wrapper.find(".sh-lang-dlg");
      $w.find(".sh-lang-q").on("input", function () {
        const q = String($(this).val() || "").trim().toLowerCase();
        $w.find(".sh-lang-opt").each(function () {
          $(this).toggle(!q || String($(this).attr("data-search") || "").includes(q));
        });
      });
      $w.on("click", ".sh-lang-opt", function () {
        const code = String($(this).attr("data-code") || "en");
        document.cookie = "preferred_language=" + encodeURIComponent(code) + "; path=/; max-age=31536000; SameSite=Lax";
        frappe.call({ method: "sahaab.i18n.set_user_language", type: "POST", args: { language: code } })
          .then(() => { d.hide(); window.location.reload(); });
      });
    };
    if (cachedLangs) return render(cachedLangs);
    frappe.call({ method: "sahaab.i18n.get_languages", callback(r) { cachedLangs = r.message || {}; render(cachedLangs); } });
  };
  window.sahaabOpenLanguageSwitcher = openLanguageSwitcher;

  const init = () => {
    sanitizeBoot();
    applyBrand();
    if (window.frappe && frappe.router && !window.__sahaabRouterBound) {
      window.__sahaabRouterBound = true;
      frappe.router.on("change", () => { sanitizeBoot(); applyBrand(); });
    }
  };

  sanitizeBoot();
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init, { once: true });
  else init();
})();
