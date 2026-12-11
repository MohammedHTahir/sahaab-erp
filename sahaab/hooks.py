app_name = "sahaab"
app_title = "Sahaab"
app_publisher = "Bekheet LLC"
app_description = "Interior Design, Bespoke Staircases, Custom Furniture & Browser 3D CAD ERP"
app_logo_url = "/assets/sahaab/images/sahaab-mark.svg"
app_home = "/desk/sahaab/overview"

add_to_apps_screen = [
    {
        "name": app_name,
        "logo": app_logo_url,
        "title": app_title,
        "route": app_home,
        "sequence_id": 1,
    }
]

brand_html = (
    '<span class="sahaab-brand">'
    '<img src="/assets/sahaab/images/sahaab-mark.svg" alt="Sahaab"><span>Sahaab</span>'
    "</span>"
)
email_brand_image = "assets/sahaab/images/sahaab-mark.png"
welcome_email = "sahaab.website.get_welcome_email_subject"

app_include_css = ["/assets/sahaab/css/sahaab-desk.css?v=20261210"]
app_include_js = [
    "/assets/sahaab/js/sahaab-desk.js?v=20261210",
    "/assets/sahaab/js/sahaab-forms.js?v=20261210",
]
app_license = "MIT"

get_website_user_home_page = "sahaab.website.get_home_page"
website_context = {
    "favicon": "/assets/sahaab/images/sahaab-favicon.svg",
    "splash_image": "/assets/sahaab/images/sahaab-splash.svg",
    "brand_html": brand_html,
}
update_website_context = ["sahaab.website.update_website_context"]
extend_bootinfo = "sahaab.desk_boundary.extend_bootinfo"

after_install = "sahaab.setup.after_install"
after_migrate = ["sahaab.setup.after_migrate"]

doc_events = {
    "User": {
        "before_insert": "sahaab.limits.enforce_user_limit",
    },
    "Customer": {
        "before_insert": "sahaab.limits.enforce_customer_limit",
    },
    "Interior Design Project": {
        "before_insert": "sahaab.limits.enforce_design_project_limit",
    },
}

has_permission = {
    "Interior Design Project": "sahaab.permissions.studio.has_studio_permission",
    "Sahaab Design Revision": "sahaab.permissions.studio.has_studio_permission",
    "Site Survey": "sahaab.permissions.studio.has_studio_permission",
    "Site Installation": "sahaab.permissions.studio.has_studio_permission",
    "Site Snag Issue": "sahaab.permissions.studio.has_studio_permission",
}

sahaab_flow_tools = [
    "sahaab.flow.tools.search_design_projects",
    "sahaab.flow.tools.get_design_revision_details",
    "sahaab.flow.tools.search_cad_assets",
    "sahaab.flow.tools.get_cutlist_summary",
    "sahaab.flow.tools.search_materials_and_stock",
    "sahaab.flow.tools.get_low_stock_materials",
    "sahaab.flow.tools.search_clients",
    "sahaab.flow.tools.search_site_surveys",
    "sahaab.flow.tools.get_upcoming_installations",
    "sahaab.flow.tools.get_open_site_snags",
    "sahaab.flow.tools.search_quotations",
    "sahaab.flow.tools.search_sales_orders",
    "sahaab.flow.tools.search_work_orders",
    "sahaab.flow.tools.search_purchase_orders",
    "sahaab.flow.tools.get_pending_approvals",
    "sahaab.flow.tools.get_cad_job_status",
    "sahaab.flow.tools.get_studio_kpis",
    "sahaab.flow.tools.validate_staircase_geometry",
    "sahaab.flow.tools.estimate_material_takeoff",
    "sahaab.flow.tools.get_overdue_invoices",
    "sahaab.flow.tools.generate_parametric_cad_design",
]

flow_agents = ["sahaab.flow.agents.get_agents"]

override_whitelisted_methods = {
    "frappe.flow.api.boot": "sahaab.flow.native_api.boot",
    "frappe.flow.api.create_session": "sahaab.flow.native_api.create_session",
    "frappe.flow.api.set_model": "sahaab.flow.native_api.set_model",
    "frappe.flow.api.list_sessions": "sahaab.flow.native_api.list_sessions",
    "frappe.flow.api.session": "sahaab.flow.native_api.session",
}
