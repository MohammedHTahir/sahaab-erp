/* Sahaab Browser 3D CAD Studio Desk Controller (/desk/sahaab/cad-studio) */

frappe.pages["cad-studio"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("3D CAD Studio"),
    single_column: true,
  });

  // Hide default Frappe page head margin so CAD fills the workspace cleanly
  $(wrapper).find(".layout-main-section").css({ padding: "8px 12px" });
  page.set_secondary_action(__("Studio Overview"), () => frappe.set_route("overview"));

  new SahaabCADStudioPage(page);
};

const SAHAAB_PRESET_SCHEMAS = {
  stair_straight: {
    label: "Straight Feature Staircase",
    category: "Staircase",
    isStair: true,
    defaults: {
      floor_height_mm: 3000,
      horizontal_run_mm: 4200,
      width_mm: 1050,
      risers: 16,
      tread_thickness_mm: 40,
      support_system: "side_stringers",
      glass_sides: "both",
      tread_material: "MAT-OAK-40",
      steel_material: "MAT-STEEL-BLK",
      glass_material: "MAT-GLASS-15",
    },
    fields: [
      { key: "floor_height_mm", label: "Floor-to-Floor Height (mm)", type: "range", min: 2200, max: 4600, step: 50 },
      { key: "horizontal_run_mm", label: "Horizontal Run (mm)", type: "range", min: 2600, max: 6500, step: 50 },
      { key: "width_mm", label: "Stair Clear Width (mm)", type: "range", min: 800, max: 1800, step: 25 },
      { key: "risers", label: "Risers Count", type: "range", min: 8, max: 24, step: 1 },
      { key: "tread_thickness_mm", label: "Tread Thickness (mm)", type: "range", min: 30, max: 70, step: 2 },
      {
        key: "support_system",
        label: "Structural System",
        type: "select",
        options: [
          ["side_stringers", "Twin Side Steel Stringers"],
          ["central_spine", "Central Spine Beam"],
          ["individual_supports", "Cantilever / Individual Supports"],
        ],
      },
      {
        key: "glass_sides",
        label: "Glass Balustrade Sides",
        type: "select",
        options: [
          ["both", "Both Sides"],
          ["left", "Left Side Only"],
          ["right", "Right Side Only"],
          ["none", "None (Open)"],
        ],
      },
      { key: "tread_material", label: "Tread Timber / Stone", type: "material" },
      { key: "steel_material", label: "Structure Metal Finish", type: "material" },
    ],
  },
  stair_l_shape: {
    label: "L-Shape Quarter-Turn Staircase",
    category: "Staircase",
    isStair: true,
    defaults: {
      floor_height_mm: 3100,
      width_mm: 1050,
      risers: 16,
      tread_thickness_mm: 40,
      tread_material: "MAT-OAK-40",
      steel_material: "MAT-STEEL-BLK",
      glass_material: "MAT-GLASS-15",
    },
    fields: [
      { key: "floor_height_mm", label: "Floor Height (mm)", type: "range", min: 2400, max: 4500, step: 50 },
      { key: "width_mm", label: "Flight Width (mm)", type: "range", min: 850, max: 1600, step: 25 },
      { key: "risers", label: "Total Risers", type: "range", min: 10, max: 24, step: 1 },
      { key: "tread_thickness_mm", label: "Tread Thickness (mm)", type: "range", min: 30, max: 65, step: 2 },
      { key: "tread_material", label: "Tread Material", type: "material" },
      { key: "steel_material", label: "Spine Beam Finish", type: "material" },
    ],
  },
  stair_u_shape: {
    label: "U-Shape Half-Turn Staircase",
    category: "Staircase",
    isStair: true,
    defaults: {
      floor_height_mm: 3200,
      width_mm: 1000,
      risers: 16,
      tread_thickness_mm: 40,
      tread_material: "MAT-WALNUT-32",
      steel_material: "MAT-STEEL-BLK",
      glass_material: "MAT-GLASS-15",
    },
    fields: [
      { key: "floor_height_mm", label: "Floor Height (mm)", type: "range", min: 2600, max: 4600, step: 50 },
      { key: "width_mm", label: "Flight Width (mm)", type: "range", min: 850, max: 1500, step: 25 },
      { key: "risers", label: "Total Risers", type: "range", min: 12, max: 24, step: 1 },
      { key: "tread_thickness_mm", label: "Tread Thickness (mm)", type: "range", min: 30, max: 65, step: 2 },
      { key: "tread_material", label: "Tread Material", type: "material" },
      { key: "steel_material", label: "Structure Finish", type: "material" },
    ],
  },
  stair_spiral: {
    label: "Architectural Spiral Staircase",
    category: "Staircase",
    isStair: true,
    defaults: {
      floor_height_mm: 3000,
      width_mm: 950,
      risers: 15,
      total_angle_deg: 300,
      tread_thickness_mm: 40,
      tread_material: "MAT-OAK-40",
      steel_material: "MAT-BRASS-BR",
    },
    fields: [
      { key: "floor_height_mm", label: "Floor Height (mm)", type: "range", min: 2400, max: 4200, step: 50 },
      { key: "width_mm", label: "Outer Radius (mm)", type: "range", min: 700, max: 1400, step: 25 },
      { key: "risers", label: "Treads Count", type: "range", min: 10, max: 24, step: 1 },
      { key: "total_angle_deg", label: "Sweep Angle (deg)", type: "range", min: 180, max: 450, step: 15 },
      { key: "tread_material", label: "Tread Timber", type: "material" },
      { key: "steel_material", label: "Column & Balusters", type: "material" },
    ],
  },
  dining_table: {
    label: "Bespoke Dining / Conference Table",
    category: "Bespoke Furniture",
    isStair: false,
    defaults: {
      length_mm: 2800,
      width_mm: 1100,
      height_mm: 750,
      top_thickness_mm: 42,
      top_material: "MAT-WALNUT-32",
      base_material: "MAT-STEEL-BLK",
    },
    fields: [
      { key: "length_mm", label: "Table Length (mm)", type: "range", min: 1400, max: 4400, step: 50 },
      { key: "width_mm", label: "Table Width (mm)", type: "range", min: 800, max: 1600, step: 25 },
      { key: "height_mm", label: "Table Height (mm)", type: "range", min: 680, max: 1050, step: 10 },
      { key: "top_thickness_mm", label: "Tabletop Slab Thickness (mm)", type: "range", min: 24, max: 75, step: 2 },
      { key: "top_material", label: "Tabletop Finish", type: "material" },
      { key: "base_material", label: "Plinth Base Finish", type: "material" },
    ],
  },
  cabinet_wardrobe: {
    label: "Custom Wardrobe / Millwork Cabinetry",
    category: "Kitchen & Cabinetry",
    isStair: false,
    defaults: {
      length_mm: 2400,
      height_mm: 2400,
      depth_mm: 600,
      bays: 4,
      shelves: 4,
      body_material: "MAT-MDF-18",
      door_material: "MAT-OAK-40",
    },
    fields: [
      { key: "length_mm", label: "Total Width (mm)", type: "range", min: 1200, max: 4800, step: 50 },
      { key: "height_mm", label: "Total Height (mm)", type: "range", min: 1800, max: 3000, step: 50 },
      { key: "depth_mm", label: "Carcass Depth (mm)", type: "range", min: 350, max: 750, step: 25 },
      { key: "bays", label: "Module Bays", type: "range", min: 2, max: 6, step: 1 },
      { key: "shelves", label: "Shelves per Bay", type: "range", min: 2, max: 7, step: 1 },
      { key: "body_material", label: "Carcass Board Material", type: "material" },
      { key: "door_material", label: "Door Facade Material", type: "material" },
    ],
  },
  wall_slats: {
    label: "Architectural Acoustic Timber Slats",
    category: "Wall Paneling & Doors",
    isStair: false,
    defaults: {
      length_mm: 3200,
      height_mm: 2700,
      slat_width_mm: 38,
      slat_depth_mm: 28,
      slat_gap_mm: 22,
      slat_material: "MAT-OAK-40",
    },
    fields: [
      { key: "length_mm", label: "Wall Span Length (mm)", type: "range", min: 1200, max: 6000, step: 100 },
      { key: "height_mm", label: "Wall Height (mm)", type: "range", min: 2000, max: 3600, step: 50 },
      { key: "slat_width_mm", label: "Slat Face Width (mm)", type: "range", min: 20, max: 80, step: 2 },
      { key: "slat_depth_mm", label: "Slat Projection Depth (mm)", type: "range", min: 18, max: 70, step: 2 },
      { key: "slat_gap_mm", label: "Gap Spacing (mm)", type: "range", min: 12, max: 60, step: 2 },
      { key: "slat_material", label: "Timber Slat Finish", type: "material" },
    ],
  },
};

function generateSampleAutoCadDxf() {
  // Valid ASCII AutoCAD DXF with ROOM_WALLS + STAIR_FOOTPRINT layers for 1-click AutoCAD testing
  return [
    "0", "SECTION", "2", "ENTITIES",
    // Outer room perimeter LWPOLYLINE (4200 x 3200 mm)
    "0", "LWPOLYLINE", "8", "ROOM_WALLS", "90", "4", "70", "1",
    "10", "0", "20", "0",
    "10", "4200", "20", "0",
    "10", "4200", "20", "3200",
    "10", "0", "20", "3200",
    // Feature dining island / staircase plinth footprint
    "0", "LWPOLYLINE", "8", "FEATURE_MILLWORK", "90", "4", "70", "1",
    "10", "900", "20", "900",
    "10", "3100", "20", "900",
    "10", "3100", "20", "1950",
    "10", "900", "20", "1950",
    // Architectural column circle
    "0", "CIRCLE", "8", "COLUMNS", "10", "600", "20", "2600", "40", "140",
    "0", "ENDSEC", "0", "EOF",
  ].join("\n");
}

class SahaabCADStudioPage {
  constructor(page) {
    this.page = page;
    this.viewport = null;
    this.bootstrap = { materials: [], projects: [], cad_assets: [], active_revision: null };
    this.currentPreset = "stair_straight";
    this.currentSpec = { ...SAHAAB_PRESET_SCHEMAS.stair_straight.defaults };
    this.currentProject = frappe.route_options?.design_project || "";
    this.lastRevision = null;
    this.lastCutlist = null;
    this.lastState = { parts: [], selected: null, cutlist: [], metrics: {} };
    this.measureActive = false;
    this.projection = "persp";
    this.init();
  }

  async init() {
    this.renderShell();
    try {
      await new Promise((resolve, reject) => {
        frappe.require("sahaab-cad-engine.bundle.js", () => {
          if (window.SahaabCADStudio) resolve();
          else reject(new Error("SahaabCADStudio bundle did not load."));
        });
      });
    } catch (err) {
      frappe.msgprint({
        title: __("CAD Engine Error"),
        indicator: "red",
        message: __("Could not load Three.js CAD engine bundle: {0}", [err.message || err]),
      });
      return;
    }

    const r = await frappe.call({
      method: "sahaab.api.cad_studio.get_studio_bootstrap",
      args: {
        design_project: this.currentProject || null,
        revision: frappe.route_options?.revision || null,
      },
    });
    this.bootstrap = r.message || this.bootstrap;
    this.populateProjectsDropdown();
    this.renderAssetLibrary();

    const canvasEl = this.root.querySelector("#sahaab-cad-canvas");
    this.viewport = window.SahaabCADStudio.createViewport(canvasEl, {
      materials: this.bootstrap.materials || [],
      onSelect: (part) => this.renderInspector(part),
      onChange: (state) => this.onSceneChange(state),
      onMeasure: (m) => this.onMeasureUpdate(m),
    });

    this.bindControls();
    this.bindKeyboard();
    this.renderParametricForm();

    // Check if launched from Sahaab Flow AI with ?ai_preset=...&ai_spec=...
    const urlParams = new URLSearchParams(window.location.search);
    const aiPreset = urlParams.get("ai_preset");
    const aiSpecRaw = urlParams.get("ai_spec");
    if (aiPreset && SAHAAB_PRESET_SCHEMAS[aiPreset]) {
      this.currentPreset = aiPreset;
      let parsedSpec = {};
      try { parsedSpec = JSON.parse(aiSpecRaw || "{}"); } catch (e) {}
      this.currentSpec = { ...SAHAAB_PRESET_SCHEMAS[aiPreset].defaults, ...parsedSpec };
      const pSel = this.root.querySelector("#cad-preset-select");
      if (pSel) pSel.value = aiPreset;
      const aiMarkup = urlParams.get("ai_markup");
      const mInp = this.root.querySelector("#cad-markup-pct");
      if (aiMarkup && mInp) mInp.value = aiMarkup;
      this.renderParametricForm();
      this.viewport.loadParametric(this.currentPreset, this.currentSpec);
      this.validateStair();
      this.updateStatusPill(__("Loaded from Sahaab Flow AI"));
      return;
    }

    if (this.bootstrap.active_revision && this.bootstrap.active_revision.scene_json) {
      try {
        const snap = JSON.parse(this.bootstrap.active_revision.scene_json);
        if (Array.isArray(snap) && snap.length) {
          this.lastRevision = this.bootstrap.active_revision.name;
          this.viewport.loadSceneSnapshot(snap);
          this.updateStatusPill(__("Loaded {0}", [this.bootstrap.active_revision.revision_label || this.lastRevision]));
          return;
        }
      } catch (e) {
        console.warn("Could not restore revision scene_json", e);
      }
    }

    this.viewport.loadParametric(this.currentPreset, this.currentSpec);
    this.validateStair();
  }

  renderShell() {
    const html = `
      <div class="sahaab-cad-shell" id="sahaab-cad-root">
        <div class="sahaab-cad-ribbon">
          <div class="sahaab-cad-ribbon-group">
            <select id="cad-project-select" class="sahaab-cad-select" title="${__("Interior Design Project")}"></select>
            <span class="sahaab-cad-divider"></span>
            <button class="sahaab-cad-btn primary" id="cad-btn-import">
              <span>📂</span> ${__("Import AutoCAD / 3D")}
            </button>
            <button class="sahaab-cad-btn" id="cad-btn-sample-dxf" title="${__("Load a multi-layer AutoCAD .DXF sample immediately")}">
              <span>📐</span> ${__("Sample .DXF")}
            </button>
            <input type="file" id="cad-file-input" style="display:none" accept=".dxf,.dwg,.step,.stp,.iges,.igs,.fcstd,.obj,.stl,.glb,.gltf" />
            <span class="sahaab-cad-divider"></span>
            <button class="sahaab-cad-btn" id="cad-add-box">+ ${__("Box")}</button>
            <button class="sahaab-cad-btn" id="cad-add-cyl">+ ${__("Column")}</button>
            <button class="sahaab-cad-btn" id="cad-undo" title="${__("Undo (Ctrl+Z)")}">↶</button>
            <button class="sahaab-cad-btn" id="cad-redo" title="${__("Redo (Ctrl+Y)")}">↷</button>
          </div>
          <div class="sahaab-cad-ribbon-group">
            <select id="cad-export-select" class="sahaab-cad-select">
              <option value="">${__("Export CAD...")}</option>
              <option value="dxf">${__("AutoCAD .DXF (2D/3D)")}</option>
              <option value="glb">${__("3D Web Model .GLB")}</option>
              <option value="stl">${__("3D Print / CNC .STL")}</option>
              <option value="obj">${__("Wavefront .OBJ")}</option>
            </select>
            <button class="sahaab-cad-btn" id="cad-cnc-nest-btn" title="${__("Optimize 2D CNC Sheet Nesting & Export Nested .DXF")}">
              🧩 ${__("CNC Nesting")}
            </button>
            <button class="sahaab-cad-btn" id="cad-share-review-btn" title="${__("Generate Shareable Client 3D Review & E-Sign Link")}">
              🔗 ${__("Share 3D Review")}
            </button>
            <button class="sahaab-cad-btn primary" id="cad-save-rev">
              💾 ${__("Save Revision & Cutlist")}
            </button>
            <button class="sahaab-cad-btn emerald" id="cad-gen-erp">
              ⚡ ${__("Generate BOM & Quote")}
            </button>
          </div>
        </div>

        <div class="sahaab-cad-subbar">
          <div class="sahaab-cad-ribbon-group">
            <button class="sahaab-cad-btn active" data-tmode="translate" title="${__("Move (G)")}">${__("Move")}</button>
            <button class="sahaab-cad-btn" data-tmode="rotate" title="${__("Rotate (R)")}">${__("Rotate")}</button>
            <button class="sahaab-cad-btn" data-tmode="scale" title="${__("Scale (S)")}">${__("Scale")}</button>
            <span class="sahaab-cad-divider"></span>
            <label style="margin:0;color:#475569;font-weight:600">${__("Snap")}:</label>
            <select id="cad-snap-select" class="sahaab-cad-select" style="width:78px">
              <option value="0">${__("Off")}</option>
              <option value="1">1 mm</option>
              <option value="10" selected>10 mm</option>
              <option value="25">25 mm</option>
              <option value="50">50 mm</option>
            </select>
            <span class="sahaab-cad-divider"></span>
            <button class="sahaab-cad-btn" id="cad-measure-btn" title="${__("3D Distance Ruler (M)")}">📏 ${__("Ruler")}</button>
            <button class="sahaab-cad-btn" id="cad-collision-btn">🛡️ ${__("Check Collisions")}</button>
          </div>
          <div class="sahaab-cad-ribbon-group">
            <button class="sahaab-cad-btn" data-view="iso">${__("Iso")}</button>
            <button class="sahaab-cad-btn" data-view="top">${__("Top")}</button>
            <button class="sahaab-cad-btn" data-view="front">${__("Front")}</button>
            <button class="sahaab-cad-btn" data-view="right">${__("Right")}</button>
            <button class="sahaab-cad-btn" id="cad-proj-btn">${__("Persp")}</button>
            <span class="sahaab-cad-divider"></span>
            <button class="sahaab-cad-btn active" data-shade="shaded">${__("Shaded")}</button>
            <button class="sahaab-cad-btn" data-shade="wireframe">${__("Wire")}</button>
            <button class="sahaab-cad-btn" data-shade="xray">${__("X-Ray")}</button>
            <span class="sahaab-cad-divider"></span>
            <label style="margin:0;color:#475569;font-weight:600">${__("Explode")}:</label>
            <input type="range" id="cad-explode-slider" min="0" max="100" value="0" style="width:76px;accent-color:#c58b4e" />
          </div>
        </div>

        <div class="sahaab-cad-workspace">
          <!-- Left Dock: Parametric Builders, Parts Tree, Asset Library -->
          <div class="sahaab-cad-dock left">
            <div class="sahaab-cad-tabs" data-dock="left">
              <button class="sahaab-cad-tab active" data-tab="parametric">${__("Parametric")}</button>
              <button class="sahaab-cad-tab" data-tab="parts">${__("Parts")} (<span id="cad-parts-badge">0</span>)</button>
              <button class="sahaab-cad-tab" data-tab="library">${__("Assets")}</button>
            </div>
            <div class="sahaab-cad-pane active" data-pane="parametric">
              <div style="background:#f8f5ef;border:1px solid #e5dfd3;border-radius:10px;padding:9px 10px;margin-bottom:10px">
                <label style="display:block;font-size:11px;font-weight:700;color:#8c5327;text-transform:uppercase;letter-spacing:.05em;margin-bottom:5px">
                  ✦ ${__("Flow AI Prompt-to-3D")}
                </label>
                <div style="display:flex;gap:5px">
                  <input type="text" id="cad-ai-prompt" placeholder="${__("e.g. 3300mm U-shape walnut stair...")}" style="flex:1;min-width:0;font-size:11.5px;padding:5px 8px;border:1px solid #dfd9cd;border-radius:7px;background:#fff" />
                  <button type="button" class="sahaab-cad-btn primary" id="cad-ai-run" style="padding:5px 9px;font-size:11px;white-space:nowrap">${__("Build")}</button>
                </div>
              </div>
              <div class="sahaab-field">
                <label>${__("Architectural Preset")}</label>
                <select id="cad-preset-select">
                  ${Object.entries(SAHAAB_PRESET_SCHEMAS)
                    .map(([k, v]) => `<option value="${k}">${__(v.label)}</option>`)
                    .join("")}
                </select>
              </div>
              <div id="cad-parametric-fields"></div>
              <div id="cad-stair-eng-box"></div>
            </div>
            <div class="sahaab-cad-pane" data-pane="parts">
              <div class="sahaab-field">
                <input type="text" id="cad-parts-filter" placeholder="${__("Filter parts or layers...")}" />
              </div>
              <div id="cad-parts-list"></div>
            </div>
            <div class="sahaab-cad-pane" data-pane="library">
              <p style="font-size:11px;color:#64748b;margin-bottom:8px">
                ${__("Reusable studio AutoCAD & 3D assets. Drag any .DXF, .OBJ, .STL, .GLB, .STEP, or .DWG onto the canvas.")}
              </p>
              <button class="sahaab-cad-btn primary" style="width:100%;justify-content:center;margin-bottom:10px" id="cad-save-asset-btn">
                + ${__("Save Active Scene to Asset Library")}
              </button>
              <div id="cad-assets-list"></div>
            </div>
          </div>

          <!-- Center 3D WebGL Viewport -->
          <div class="sahaab-cad-viewport-wrap" id="sahaab-cad-viewport-wrap">
            <div class="sahaab-cad-canvas" id="sahaab-cad-canvas"></div>
            <div class="sahaab-cad-hud-top">
              <div class="sahaab-cad-pill" id="cad-hud-status">${__("Sahaab 3D CAD · Ready")}</div>
              <div class="sahaab-cad-pill" id="cad-hud-bbox">0 × 0 × 0 mm</div>
            </div>
            <div class="sahaab-cad-hud-bottom">
              <div class="sahaab-cad-pill" id="cad-hud-measure" style="display:none"></div>
              <div class="sahaab-cad-pill" style="margin-inline-start:auto">
                ${__("Orbit: Left Drag · Pan: Right Drag · Move: G · Rotate: R · Scale: S · Ruler: M")}
              </div>
            </div>
            <div class="sahaab-cad-dropzone">
              <div style="font-size:28px">📐</div>
              <div style="font-size:15px;font-weight:700">${__("Drop AutoCAD .DXF / .DWG / .STEP / .OBJ / .STL / .GLB here")}</div>
              <div style="font-size:12px;color:#cbd5e1">${__("2D DXF polylines extrude cleanly into editable 3D millwork solids")}</div>
            </div>
          </div>

          <!-- Right Dock: Part Inspector & Live Cutlist / ERP Takeoff -->
          <div class="sahaab-cad-dock right">
            <div class="sahaab-cad-tabs" data-dock="right">
              <button class="sahaab-cad-tab active" data-tab="cutlist">${__("Cutlist & BOM")}</button>
              <button class="sahaab-cad-tab" data-tab="inspector">${__("Part Inspector")}</button>
            </div>
            <div class="sahaab-cad-pane active" data-pane="cutlist">
              <div class="sahaab-kpi-grid" id="cad-kpi-grid"></div>
              <div class="sahaab-field" style="display:flex;align-items:center;gap:8px">
                <label style="margin:0;white-space:nowrap">${__("Quote Markup %")}</label>
                <input type="number" id="cad-markup-pct" value="45" min="0" max="300" step="5" style="width:76px" />
              </div>
              <div id="cad-erp-links"></div>
              <div style="margin-top:8px;overflow-x:auto">
                <table class="sahaab-cutlist-table">
                  <thead>
                    <tr>
                      <th>${__("Part")}</th>
                      <th>${__("L×W×T (mm)")}</th>
                      <th style="text-align:end">${__("Cost")}</th>
                    </tr>
                  </thead>
                  <tbody id="cad-cutlist-tbody"></tbody>
                </table>
              </div>
            </div>
            <div class="sahaab-cad-pane" data-pane="inspector">
              <div id="cad-inspector-body">
                <p style="font-size:12px;color:#64748b">${__("Click any part in the 3D viewport or Parts Tree to inspect materials, position, rotation, and scale.")}</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
    $(this.page.body).html(html);
    this.root = this.page.body[0].querySelector("#sahaab-cad-root");
  }

  populateProjectsDropdown() {
    const sel = this.root.querySelector("#cad-project-select");
    const opts = [`<option value="">+ ${__("New Interior Project on Save...")}</option>`];
    for (const p of this.bootstrap.projects || []) {
      const selected = p.name === this.currentProject ? "selected" : "";
      opts.push(`<option value="${frappe.utils.escape_html(p.name)}" ${selected}>${frappe.utils.escape_html(p.design_title || p.name)} (${frappe.utils.escape_html(p.name)})</option>`);
    }
    sel.innerHTML = opts.join("");
  }

  renderAssetLibrary() {
    const box = this.root.querySelector("#cad-assets-list");
    const assets = this.bootstrap.cad_assets || [];
    if (!assets.length) {
      box.innerHTML = `<div style="font-size:11px;color:#94a3b8;padding:8px 0">${__("No saved CAD assets yet.")}</div>`;
      return;
    }
    box.innerHTML = assets
      .map(
        (a) => `
      <div class="sahaab-part-item" data-asset="${frappe.utils.escape_html(a.name)}">
        <div>
          <div style="font-weight:600">${frappe.utils.escape_html(a.asset_name)}</div>
          <div style="font-size:10px;color:#64748b">${frappe.utils.escape_html(a.source_format || "DXF")} · ${Math.round(a.dim_x_mm || 0)}×${Math.round(a.dim_y_mm || 0)}×${Math.round(a.dim_z_mm || 0)} mm</div>
        </div>
        <a href="/desk/cad-model-asset/${encodeURIComponent(a.name)}" class="sahaab-cad-btn" style="padding:2px 6px;font-size:10px">${__("Open")}</a>
      </div>`
      )
      .join("");
  }

  bindControls() {
    // Dock tabs
    this.root.querySelectorAll(".sahaab-cad-tabs").forEach((tabBar) => {
      tabBar.addEventListener("click", (e) => {
        const btn = e.target.closest(".sahaab-cad-tab");
        if (!btn) return;
        const dock = tabBar.closest(".sahaab-cad-dock");
        dock.querySelectorAll(".sahaab-cad-tab").forEach((t) => t.classList.remove("active"));
        dock.querySelectorAll(".sahaab-cad-pane").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        dock.querySelector(`[data-pane="${btn.dataset.tab}"]`).classList.add("active");
      });
    });

    // Project selector
    this.root.querySelector("#cad-project-select").addEventListener("change", (e) => {
      this.currentProject = e.target.value;
    });

    // Parametric preset switch
    this.root.querySelector("#cad-preset-select").addEventListener("change", (e) => {
      this.currentPreset = e.target.value;
      this.currentSpec = { ...SAHAAB_PRESET_SCHEMAS[this.currentPreset].defaults };
      this.renderParametricForm();
      this.viewport.loadParametric(this.currentPreset, this.currentSpec);
      this.updateStatusPill(__("Preset: {0}", [__(SAHAAB_PRESET_SCHEMAS[this.currentPreset].label)]));
      this.validateStair();
    });

    // Transform modes
    this.root.querySelectorAll("[data-tmode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.root.querySelectorAll("[data-tmode]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.viewport.setTransformMode(btn.dataset.tmode);
      });
    });

    // Camera views
    this.root.querySelectorAll("[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => this.viewport.fitView(btn.dataset.view));
    });

    // Perspective / Ortho toggle
    const projBtn = this.root.querySelector("#cad-proj-btn");
    projBtn.addEventListener("click", () => {
      this.projection = this.projection === "persp" ? "ortho" : "persp";
      projBtn.textContent = this.projection === "ortho" ? __("Ortho") : __("Persp");
      projBtn.classList.toggle("active", this.projection === "ortho");
      this.viewport.setProjection(this.projection);
    });

    // Shading modes
    this.root.querySelectorAll("[data-shade]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.root.querySelectorAll("[data-shade]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.viewport.setShading(btn.dataset.shade);
      });
    });

    // Snap mm
    this.root.querySelector("#cad-snap-select").addEventListener("change", (e) => {
      this.viewport.setSnap(Number(e.target.value));
    });

    // Explode slider
    this.root.querySelector("#cad-explode-slider").addEventListener("input", (e) => {
      this.viewport.setExplode(Number(e.target.value) / 100);
    });

    // Ruler toggle
    const measureBtn = this.root.querySelector("#cad-measure-btn");
    measureBtn.addEventListener("click", () => {
      this.measureActive = !this.measureActive;
      measureBtn.classList.toggle("active", this.measureActive);
      this.viewport.setMeasureMode(this.measureActive);
      if (this.measureActive) {
        this.onMeasureUpdate({ status: "pick_first" });
      }
    });

    // Collision Check
    this.root.querySelector("#cad-collision-btn").addEventListener("click", () => {
      const overlaps = this.viewport.checkCollisions();
      if (!overlaps.length) {
        frappe.show_alert({ message: __("Zero geometry collisions detected — clean assembly!"), indicator: "green" });
      } else {
        const lines = overlaps.slice(0, 8).map((o) => `<li><b>${frappe.utils.escape_html(o.a)}</b> ↔ <b>${frappe.utils.escape_html(o.b)}</b> (${o.mm.join("×")} mm)</li>`);
        frappe.msgprint({
          title: __("Assembly Collision Check ({0} overlaps)", [overlaps.length]),
          indicator: "orange",
          message: `<ul style="padding-inline-start:18px;margin:0">${lines.join("")}</ul>`,
        });
      }
    });

    // Primitives & Undo/Redo
    this.root.querySelector("#cad-add-box").addEventListener("click", () => this.viewport.addPrimitive("box"));
    this.root.querySelector("#cad-add-cyl").addEventListener("click", () => this.viewport.addPrimitive("cylinder"));
    this.root.querySelector("#cad-undo").addEventListener("click", () => this.viewport.undo());
    this.root.querySelector("#cad-redo").addEventListener("click", () => this.viewport.redo());

    // Parts filter
    this.root.querySelector("#cad-parts-filter").addEventListener("input", () => this.renderPartsList());

    // Import AutoCAD / 3D dialog + drag & drop
    const fileInput = this.root.querySelector("#cad-file-input");
    this.root.querySelector("#cad-btn-import").addEventListener("click", () => this.openImportDialog(fileInput));
    fileInput.addEventListener("change", (e) => {
      const file = e.target.files && e.target.files[0];
      if (file) this.handleImportFile(file, this._pendingImportOpts || { unitScale: 1, extrudeMm: 40 });
      fileInput.value = "";
    });

    this.root.querySelector("#cad-btn-sample-dxf").addEventListener("click", () => {
      const blob = new File([generateSampleAutoCadDxf()], "villa-stair-floorplan.dxf", { type: "application/dxf" });
      this.handleImportFile(blob, { unitScale: 1, extrudeMm: 180 });
    });

    const vpWrap = this.root.querySelector("#sahaab-cad-viewport-wrap");
    vpWrap.addEventListener("dragover", (e) => { e.preventDefault(); vpWrap.classList.add("dragover"); });
    vpWrap.addEventListener("dragleave", () => vpWrap.classList.remove("dragover"));
    vpWrap.addEventListener("drop", (e) => {
      e.preventDefault();
      vpWrap.classList.remove("dragover");
      const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (file) this.handleImportFile(file, { unitScale: 1, extrudeMm: 40 });
    });

    // Export dropdown
    this.root.querySelector("#cad-export-select").addEventListener("change", async (e) => {
      const fmt = e.target.value;
      if (!fmt) return;
      e.target.value = "";
      try {
        await this.viewport.exportModel(fmt);
        frappe.show_alert({ message: __("Exported 3D model as .{0}", [fmt.toUpperCase()]), indicator: "green" });
      } catch (err) {
        frappe.msgprint({ title: __("Export Failed"), indicator: "red", message: String(err.message || err) });
      }
    });

    // Save Revision & Cutlist
    this.root.querySelector("#cad-save-rev").addEventListener("click", () => this.saveRevisionDialog());

    // 2D CNC Sheet Nesting & Nested .DXF Exporter
    this.root.querySelector("#cad-cnc-nest-btn").addEventListener("click", () => this.openCncNestingDialog());

    // Shareable Client 3D Review & E-Sign Portal Link
    this.root.querySelector("#cad-share-review-btn").addEventListener("click", () => this.openShareReviewDialog());

    // Flow AI Prompt-to-3D Bar
    const runAiPrompt = () => this.runPromptTo3D();
    this.root.querySelector("#cad-ai-run").addEventListener("click", runAiPrompt);
    this.root.querySelector("#cad-ai-prompt").addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); runAiPrompt(); }
    });

    // 1-Click Generate BOM & Quotation
    this.root.querySelector("#cad-gen-erp").addEventListener("click", () => this.generateERPBridge());

    // Save active scene to CAD Asset Library
    this.root.querySelector("#cad-save-asset-btn").addEventListener("click", () => this.saveToAssetLibrary());
  }

  bindKeyboard() {
    this._onKey = (e) => {
      if (!document.body.contains(this.root)) {
        window.removeEventListener("keydown", this._onKey);
        return;
      }
      if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === "z") { e.preventDefault(); this.viewport.undo(); }
      else if ((e.ctrlKey || e.metaKey) && k === "y") { e.preventDefault(); this.viewport.redo(); }
      else if (k === "g") this.root.querySelector('[data-tmode="translate"]').click();
      else if (k === "r") this.root.querySelector('[data-tmode="rotate"]').click();
      else if (k === "s") this.root.querySelector('[data-tmode="scale"]').click();
      else if (k === "m") this.root.querySelector("#cad-measure-btn").click();
      else if (k === "f") this.viewport.fitView("iso");
      else if (k === "delete" || k === "backspace") this.viewport.deleteSelected();
    };
    window.addEventListener("keydown", this._onKey);
  }

  openImportDialog(fileInput) {
    const d = new frappe.ui.Dialog({
      title: __("Import AutoCAD / 3D CAD Model"),
      fields: [
        {
          fieldtype: "HTML",
          options: `<p style="font-size:12px;color:#475569;margin-bottom:8px">
            ${__("Instant browser import: <b>.DXF</b> (AutoCAD 2D/3D), <b>.OBJ</b>, <b>.STL</b>, <b>.GLB / .GLTF</b>.<br>Precision B-Rep server import: <b>.DWG</b>, <b>.STEP / .STP</b>, <b>.IGES</b>, <b>.FCStd</b> (via Sahaab CadQuery/FreeCAD engine).")}
          </p>`,
        },
        {
          fieldname: "units",
          fieldtype: "Select",
          label: __("Source Drawing Units"),
          options: "mm (1x)\ncm (10x)\nm (1000x)\ninch (25.4x)",
          default: "mm (1x)",
        },
        {
          fieldname: "extrude_mm",
          fieldtype: "Float",
          label: __("2D AutoCAD .DXF Extrusion Height (mm)"),
          default: 40,
        },
      ],
      primary_action_label: __("Choose CAD File"),
      primary_action: (vals) => {
        const scaleMap = { "mm (1x)": 1, "cm (10x)": 10, "m (1000x)": 1000, "inch (25.4x)": 25.4 };
        this._pendingImportOpts = {
          unitScale: scaleMap[vals.units] || 1,
          extrudeMm: Number(vals.extrude_mm || 40),
        };
        d.hide();
        fileInput.click();
      },
    });
    d.show();
  }

  async handleImportFile(file, opts) {
    this.updateStatusPill(__("Importing {0}...", [file.name]));
    try {
      const res = await this.viewport.importFile(file, opts);
      this.updateStatusPill(__("Imported {0} ({1} parts)", [file.name, res.count]));
      frappe.show_alert({
        message: __("Imported {0} ({1} solid parts from {2})", [file.name, res.count, res.format]),
        indicator: "green",
      });
    } catch (err) {
      this.updateStatusPill(__("Import error"));
      frappe.msgprint({
        title: __("CAD Import Error"),
        indicator: "red",
        message: frappe.utils.escape_html(err.message || String(err)),
      });
    }
  }

  renderParametricForm() {
    const schema = SAHAAB_PRESET_SCHEMAS[this.currentPreset];
    const container = this.root.querySelector("#cad-parametric-fields");
    const mats = this.bootstrap.materials && this.bootstrap.materials.length
      ? this.bootstrap.materials
      : Object.values(window.SahaabCADStudio.DEFAULT_MATERIALS);

    container.innerHTML = schema.fields
      .map((f) => {
        const val = this.currentSpec[f.key];
        if (f.type === "range") {
          return `
            <div class="sahaab-field">
              <label><span>${__(f.label)}</span><b id="val-${f.key}">${val}</b></label>
              <input type="range" data-spec="${f.key}" min="${f.min}" max="${f.max}" step="${f.step}" value="${val}" />
            </div>`;
        }
        if (f.type === "select") {
          return `
            <div class="sahaab-field">
              <label>${__(f.label)}</label>
              <select data-spec="${f.key}">
                ${f.options.map(([ov, ol]) => `<option value="${ov}" ${ov === val ? "selected" : ""}>${__(ol)}</option>`).join("")}
              </select>
            </div>`;
        }
        if (f.type === "material") {
          return `
            <div class="sahaab-field">
              <label>${__(f.label)}</label>
              <select data-spec="${f.key}">
                ${mats.map((m) => `<option value="${frappe.utils.escape_html(m.material_code)}" ${m.material_code === val ? "selected" : ""}>${frappe.utils.escape_html(m.material_name || m.material_code)}</option>`).join("")}
              </select>
            </div>`;
        }
        return "";
      })
      .join("");

    container.querySelectorAll("[data-spec]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const k = inp.dataset.spec;
        this.currentSpec[k] = inp.type === "range" ? Number(inp.value) : inp.value;
        const badge = container.querySelector(`#val-${k}`);
        if (badge) badge.textContent = inp.value;
        this.viewport.loadParametric(this.currentPreset, this.currentSpec);
        this.validateStair();
      });
    });
  }

  async validateStair() {
    const box = this.root.querySelector("#cad-stair-eng-box");
    const schema = SAHAAB_PRESET_SCHEMAS[this.currentPreset];
    if (!schema || !schema.isStair) {
      box.innerHTML = "";
      return;
    }
    try {
      const r = await frappe.call({
        method: "sahaab.api.cad_studio.validate_stair_engineering",
        args: { spec_json: JSON.stringify(this.currentSpec) },
      });
      const v = r.message || {};
      const cls = !v.valid ? "error" : v.warnings && v.warnings.length ? "warn" : "";
      const notes = [...(v.errors || []), ...(v.warnings || [])]
        .map((n) => `<div style="margin-top:4px">• ${frappe.utils.escape_html(n)}</div>`)
        .join("");
      box.innerHTML = `
        <div class="sahaab-eng-card ${cls}">
          <div style="font-weight:700;margin-bottom:4px">
            ${v.valid ? "✅" : "⚠️"} ${__("Blondel Stair Engineering")}
          </div>
          <div>${__("Rise")}: <b>${v.rise_mm} mm</b> · ${__("Going")}: <b>${v.going_mm} mm</b></div>
          <div>2R + G: <b>${v.blondel_mm} mm</b> · ${__("Pitch")}: <b>${v.pitch_deg}°</b></div>
          ${notes}
        </div>`;
    } catch (e) {
      box.innerHTML = "";
    }
  }

  onSceneChange(state) {
    this.lastState = state;
    this.root.querySelector("#cad-parts-badge").textContent = String(state.parts.length);
    const m = state.metrics || {};
    this.root.querySelector("#cad-hud-bbox").textContent =
      `${m.bbox_length_mm || 0} × ${m.bbox_width_mm || 0} × ${m.bbox_height_mm || 0} mm · ${m.part_count || 0} ${__("parts")}`;

    this.renderPartsList();
    this.renderCutlist(state);
    if (state.selected) this.renderInspector(state.selected);
  }

  renderPartsList() {
    const listEl = this.root.querySelector("#cad-parts-list");
    const q = (this.root.querySelector("#cad-parts-filter").value || "").trim().toLowerCase();
    const selId = this.lastState.selected?.id;
    const parts = (this.lastState.parts || []).filter(
      (p) => !q || (p.name || "").toLowerCase().includes(q) || (p.role || "").toLowerCase().includes(q)
    );

    listEl.innerHTML = parts
      .map(
        (p) => `
      <div class="sahaab-part-item ${p.id === selId ? "selected" : ""}" data-part-id="${p.id}">
        <div style="min-width:0;flex:1">
          <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${frappe.utils.escape_html(p.name)}</div>
          <div style="font-size:10px;color:#64748b">${frappe.utils.escape_html(p.role)} · ${p.dims.l}×${p.dims.w}×${p.dims.h}</div>
        </div>
        <button class="sahaab-cad-btn" data-toggle-vis="${p.id}" style="padding:2px 6px;font-size:11px" title="${__("Toggle Visibility")}">
          ${p.visible ? "👁" : "🚫"}
        </button>
      </div>`
      )
      .join("");

    listEl.querySelectorAll("[data-part-id]").forEach((row) => {
      row.addEventListener("click", (e) => {
        const visBtn = e.target.closest("[data-toggle-vis]");
        if (visBtn) {
          e.stopPropagation();
          const pid = visBtn.dataset.toggleVis;
          this.viewport.selectById(pid);
          const part = (this.lastState.parts || []).find((x) => x.id === pid);
          if (part) this.viewport.updateSelected({ visible: !part.visible });
          return;
        }
        this.viewport.selectById(row.dataset.partId);
      });
    });
  }

  renderInspector(part) {
    const body = this.root.querySelector("#cad-inspector-body");
    if (!part) {
      body.innerHTML = `<p style="font-size:12px;color:#64748b">${__("No part selected.")}</p>`;
      return;
    }
    const mats = this.bootstrap.materials && this.bootstrap.materials.length
      ? this.bootstrap.materials
      : Object.values(window.SahaabCADStudio.DEFAULT_MATERIALS);

    body.innerHTML = `
      <div class="sahaab-field">
        <label>${__("Part Name")}</label>
        <input type="text" id="ins-name" value="${frappe.utils.escape_html(part.name)}" />
      </div>
      <div class="sahaab-field">
        <label>${__("Component Role")}</label>
        <input type="text" id="ins-role" value="${frappe.utils.escape_html(part.role)}" />
      </div>
      <div class="sahaab-field">
        <label>${__("Material & Finish Swatch")}</label>
        <div class="sahaab-swatch-grid">
          ${mats
            .slice(0, 10)
            .map(
              (m) => `
            <button type="button" class="sahaab-swatch ${m.material_code === part.material_code ? "active" : ""}" data-mat="${frappe.utils.escape_html(m.material_code)}">
              <span class="sahaab-swatch-dot" style="background:${frappe.utils.escape_html(m.hex_color || "#b08968")}"></span>
              <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${frappe.utils.escape_html(m.material_name || m.material_code)}</span>
            </button>`
            )
            .join("")}
        </div>
      </div>
      <div class="sahaab-field">
        <label>${__("Position (X / Y / Z mm)")}</label>
        <div class="sahaab-grid-3">
          <input type="number" id="ins-px" value="${part.pos.x}" step="10" />
          <input type="number" id="ins-py" value="${part.pos.y}" step="10" />
          <input type="number" id="ins-pz" value="${part.pos.z}" step="10" />
        </div>
      </div>
      <div class="sahaab-field">
        <label>${__("Rotation (X / Y / Z deg)")}</label>
        <div class="sahaab-grid-3">
          <input type="number" id="ins-rx" value="${part.rot.x}" step="5" />
          <input type="number" id="ins-ry" value="${part.rot.y}" step="5" />
          <input type="number" id="ins-rz" value="${part.rot.z}" step="5" />
        </div>
      </div>
      <div class="sahaab-field">
        <label>${__("Scale (X / Y / Z)")}</label>
        <div class="sahaab-grid-3">
          <input type="number" id="ins-sx" value="${part.scale.x}" step="0.05" min="0.05" />
          <input type="number" id="ins-sy" value="${part.scale.y}" step="0.05" min="0.05" />
          <input type="number" id="ins-sz" value="${part.scale.z}" step="0.05" min="0.05" />
        </div>
      </div>
      <div class="sahaab-grid-2" style="margin-top:12px">
        <button class="sahaab-cad-btn" id="ins-lock" style="justify-content:center">${part.locked ? "🔓 " + __("Unlock") : "🔒 " + __("Lock")}</button>
        <button class="sahaab-cad-btn" id="ins-dup" style="justify-content:center">⧉ ${__("Duplicate")}</button>
      </div>
      <button class="sahaab-cad-btn" id="ins-del" style="width:100%;justify-content:center;margin-top:6px;background:#fef2f2;color:#b91c1c;border-color:#fecaca">
        🗑 ${__("Delete Part")}
      </button>
    `;

    const applyTransform = () => {
      this.viewport.updateSelected({
        name: body.querySelector("#ins-name").value,
        role: body.querySelector("#ins-role").value,
        pos: {
          x: Number(body.querySelector("#ins-px").value),
          y: Number(body.querySelector("#ins-py").value),
          z: Number(body.querySelector("#ins-pz").value),
        },
        rot: {
          x: Number(body.querySelector("#ins-rx").value),
          y: Number(body.querySelector("#ins-ry").value),
          z: Number(body.querySelector("#ins-rz").value),
        },
        scale: {
          x: Math.max(0.05, Number(body.querySelector("#ins-sx").value)),
          y: Math.max(0.05, Number(body.querySelector("#ins-sy").value)),
          z: Math.max(0.05, Number(body.querySelector("#ins-sz").value)),
        },
      });
    };

    body.querySelectorAll("input").forEach((inp) => inp.addEventListener("change", applyTransform));
    body.querySelectorAll("[data-mat]").forEach((btn) => {
      btn.addEventListener("click", () => this.viewport.updateSelected({ material_code: btn.dataset.mat }));
    });
    body.querySelector("#ins-lock").addEventListener("click", () => this.viewport.updateSelected({ locked: !part.locked }));
    body.querySelector("#ins-dup").addEventListener("click", () => this.viewport.duplicateSelected());
    body.querySelector("#ins-del").addEventListener("click", () => this.viewport.deleteSelected());
  }

  renderCutlist(state) {
    const m = state.metrics || {};
    const kpiGrid = this.root.querySelector("#cad-kpi-grid");
    const cur = this.bootstrap.currency || frappe.defaults.get_default("currency") || "USD";
    kpiGrid.innerHTML = `
      <div class="sahaab-kpi-box">
        <div class="sahaab-kpi-label">${__("Timber / Board")}</div>
        <div class="sahaab-kpi-val">${m.board_area_sqm || 0} m²</div>
      </div>
      <div class="sahaab-kpi-box">
        <div class="sahaab-kpi-label">${__("Glass Area")}</div>
        <div class="sahaab-kpi-val">${m.glass_area_sqm || 0} m²</div>
      </div>
      <div class="sahaab-kpi-box">
        <div class="sahaab-kpi-label">${__("Steel / Metal")}</div>
        <div class="sahaab-kpi-val">${m.steel_length_m || 0} m</div>
      </div>
      <div class="sahaab-kpi-box">
        <div class="sahaab-kpi-label">${__("Est. Material Cost")}</div>
        <div class="sahaab-kpi-val">${format_currency(m.estimated_material_cost || 0, cur)}</div>
      </div>
    `;

    const tbody = this.root.querySelector("#cad-cutlist-tbody");
    tbody.innerHTML = (state.cutlist || [])
      .map(
        (r) => `
      <tr>
        <td><b>${frappe.utils.escape_html(r.part_name)}</b><div style="font-size:10px;color:#64748b">${frappe.utils.escape_html(r.material_profile)}</div></td>
        <td>${r.length_mm}×${r.width_mm}×${r.thickness_mm}</td>
        <td style="text-align:end">${format_currency(r.amount || 0, cur)}</td>
      </tr>`
      )
      .join("");
  }

  onMeasureUpdate(m) {
    const pill = this.root.querySelector("#cad-hud-measure");
    if (!m) {
      pill.style.display = "none";
      return;
    }
    pill.style.display = "inline-flex";
    if (m.status === "pick_first") pill.textContent = `📏 ${__("Click first 3D surface point...")}`;
    else if (m.status === "pick_second") pill.textContent = `📏 ${__("Click second 3D surface point...")}`;
    else if (m.status === "done") pill.textContent = `📏 ${m.mm} mm (ΔX:${m.dx} · ΔY:${m.dy} · ΔZ:${m.dz} mm)`;
  }

  updateStatusPill(txt) {
    const el = this.root.querySelector("#cad-hud-status");
    if (el) el.textContent = txt;
  }

  saveRevisionDialog() {
    const schema = SAHAAB_PRESET_SCHEMAS[this.currentPreset] || { label: "Custom Design", category: "Staircase" };
    const isNew = !this.currentProject;
    const fields = [
      {
        fieldname: "revision_label",
        fieldtype: "Data",
        label: __("Revision Label"),
        default: `Rev — ${schema.label}`,
      },
    ];
    if (isNew) {
      fields.unshift(
        {
          fieldname: "new_project_title",
          fieldtype: "Data",
          label: __("New Interior Design Project Title"),
          reqd: 1,
          default: schema.label,
        },
        {
          fieldname: "new_project_category",
          fieldtype: "Select",
          label: __("Design Category"),
          options: "Staircase\nBespoke Furniture\nKitchen & Cabinetry\nArchitectural Millwork\nWall Paneling & Doors\nFull Interior Fit-Out",
          default: schema.category,
        },
        {
          fieldname: "new_project_customer",
          fieldtype: "Link",
          options: "Customer",
          label: __("Client / Customer (optional)"),
        }
      );
    }

    const d = new frappe.ui.Dialog({
      title: __("Save Immutable 3D CAD Revision & Workshop Cutlist"),
      fields,
      primary_action_label: __("Save Revision"),
      primary_action: async (vals) => {
        d.hide();
        await this.persistRevision(vals);
      },
    });
    d.show();
  }

  async persistRevision(vals = {}) {
    const { rows, metrics } = this.viewport.getCutlistAndMetrics();
    const snapshot = this.viewport.getSnapshot();
    const thumb = this.viewport.captureThumbnail();

    const r = await frappe.call({
      method: "sahaab.api.cad_studio.save_design_revision",
      type: "POST",
      freeze: true,
      freeze_message: __("Saving 3D Revision & Workshop Cutlist..."),
      args: {
        design_project: this.currentProject || "",
        scene_json: JSON.stringify(snapshot),
        parametric_spec_json: JSON.stringify({ preset: this.currentPreset, spec: this.currentSpec }),
        cutlist_json: JSON.stringify(rows),
        metrics_json: JSON.stringify(metrics),
        revision_label: vals.revision_label || "",
        thumbnail_data: thumb,
        new_project_title: vals.new_project_title || "",
        new_project_category: vals.new_project_category || "Staircase",
        new_project_customer: vals.new_project_customer || "",
      },
    });

    const msg = r.message || {};
    this.currentProject = msg.design_project;
    this.lastRevision = msg.revision;
    this.lastCutlist = msg.cutlist;
    this.updateStatusPill(__("Saved {0}", [msg.revision]));
    frappe.show_alert({ message: msg.message || __("Revision saved!"), indicator: "green" });

    // Refresh project dropdown if newly created
    const boot = await frappe.call({ method: "sahaab.api.cad_studio.get_studio_bootstrap" });
    this.bootstrap = boot.message || this.bootstrap;
    this.populateProjectsDropdown();
    this.renderErpLinks({ revision: msg.revision, cutlist: msg.cutlist });
    return msg;
  }

  async generateERPBridge() {
    if (!this.lastRevision) {
      const schema = SAHAAB_PRESET_SCHEMAS[this.currentPreset] || { label: "3D Studio Design", category: "Staircase" };
      await this.persistRevision({
        revision_label: `Auto-Saved ${schema.label}`,
        new_project_title: schema.label,
        new_project_category: schema.category,
      });
    }
    const markup = Number(this.root.querySelector("#cad-markup-pct").value || 45);
    const r = await frappe.call({
      method: "sahaab.api.cad_studio.generate_erp_from_revision",
      type: "POST",
      freeze: true,
      freeze_message: __("Generating ERPNext BOM & Client Quotation from 3D CAD..."),
      args: {
        revision_name: this.lastRevision,
        create_bom: 1,
        create_quotation: 1,
        markup_pct: markup,
      },
    });
    const res = r.message || {};
    frappe.show_alert({ message: res.message || __("Generated BOM & Quotation!"), indicator: "green" });
    this.renderErpLinks({
      revision: this.lastRevision,
      cutlist: this.lastCutlist,
      bom: res.bom,
      quotation: res.quotation,
    });
  }

  renderErpLinks({ revision, cutlist, bom, quotation }) {
    const box = this.root.querySelector("#cad-erp-links");
    const links = [];
    if (revision) links.push(`<a href="/desk/sahaab-design-revision/${encodeURIComponent(revision)}">${__("Revision")}: ${frappe.utils.escape_html(revision)}</a>`);
    if (cutlist) links.push(`<a href="/desk/cutlist-takeoff-sheet/${encodeURIComponent(cutlist)}">${__("Cutlist")}: ${frappe.utils.escape_html(cutlist)}</a>`);
    if (bom) links.push(`<a href="/desk/bom/${encodeURIComponent(bom)}">${__("BOM")}: ${frappe.utils.escape_html(bom)}</a>`);
    if (quotation) links.push(`<a href="/desk/quotation/${encodeURIComponent(quotation)}">${__("Quotation")}: ${frappe.utils.escape_html(quotation)}</a>`);
    if (!links.length) return;
    box.innerHTML = `<div class="sahaab-erp-banner">⚡ ${__("Linked ERP Records")}:<br>${links.join(" · ")}</div>`;
  }

  saveToAssetLibrary() {
    const { metrics } = this.viewport.getCutlistAndMetrics();
    const d = new frappe.ui.Dialog({
      title: __("Save to Studio CAD Asset Library"),
      fields: [
        { fieldname: "asset_name", fieldtype: "Data", label: __("Asset Name"), reqd: 1, default: SAHAAB_PRESET_SCHEMAS[this.currentPreset]?.label || "Custom Asset" },
        {
          fieldname: "asset_role",
          fieldtype: "Select",
          label: __("Asset Role"),
          options: "Imported AutoCAD Drawing\nStaircase Component\nFurniture Model\nHardware & Fitting\nArchitectural Room Shell",
          default: "Staircase Component",
        },
      ],
      primary_action_label: __("Save Asset"),
      primary_action: async (vals) => {
        d.hide();
        const r = await frappe.call({
          method: "sahaab.api.cad_studio.save_cad_model_asset",
          type: "POST",
          args: {
            asset_name: vals.asset_name,
            asset_role: vals.asset_role,
            source_format: "GLB",
            source_units: "mm",
            dim_x_mm: metrics.bbox_length_mm || 0,
            dim_y_mm: metrics.bbox_height_mm || 0,
            dim_z_mm: metrics.bbox_width_mm || 0,
            preview_mesh_json: JSON.stringify(this.viewport.getSnapshot()),
          },
        });
        frappe.show_alert({ message: __("Saved CAD Asset {0}", [r.message?.name || ""]), indicator: "green" });
        const boot = await frappe.call({ method: "sahaab.api.cad_studio.get_studio_bootstrap" });
        this.bootstrap = boot.message || this.bootstrap;
        this.renderAssetLibrary();
      },
    });
    d.show();
  }

  async runPromptTo3D() {
    const inp = this.root.querySelector("#cad-ai-prompt");
    const btn = this.root.querySelector("#cad-ai-run");
    const prompt = (inp?.value || "").trim();
    if (!prompt) {
      frappe.show_alert({ message: __("Type a design brief like '3300mm U-shape walnut staircase'"), indicator: "orange" });
      return;
    }
    btn.disabled = true;
    this.updateStatusPill(__("Flow AI generating 3D geometry..."));
    try {
      const r = await frappe.call({
        method: "sahaab.api.prompt_cad.generate_cad_from_prompt",
        type: "POST",
        args: { prompt },
      });
      const res = r.message || {};
      if (res.preset && SAHAAB_PRESET_SCHEMAS[res.preset]) {
        this.currentPreset = res.preset;
        this.currentSpec = { ...SAHAAB_PRESET_SCHEMAS[res.preset].defaults, ...(res.spec || {}) };
        const pSel = this.root.querySelector("#cad-preset-select");
        if (pSel) pSel.value = res.preset;
        const mInp = this.root.querySelector("#cad-markup-pct");
        if (res.markup_pct && mInp) mInp.value = res.markup_pct;
        this.renderParametricForm();
        this.viewport.loadParametric(this.currentPreset, this.currentSpec);
        this.validateStair();
        this.updateStatusPill(__("AI Generated: {0}", [res.title || res.preset]));
        frappe.show_alert({ message: res.summary || __("3D model generated!"), indicator: "green" });
      }
    } finally {
      btn.disabled = false;
    }
  }

  async openShareReviewDialog() {
    if (!this.lastRevision) {
      const schema = SAHAAB_PRESET_SCHEMAS[this.currentPreset] || { label: "3D Studio Design", category: "Staircase" };
      await this.persistRevision({
        revision_label: `Client Review — ${schema.label}`,
        new_project_title: schema.label,
        new_project_category: schema.category,
      });
    }
    const r = await frappe.call({
      method: "sahaab.api.client_review.create_client_review_link",
      type: "POST",
      args: { revision_name: this.lastRevision },
    });
    const info = r.message || {};
    const reviewUrl = info.review_url || "";
    const d = new frappe.ui.Dialog({
      title: __("Shareable Client 3D Review & E-Sign Link"),
      fields: [
        {
          fieldtype: "HTML",
          options: `
            <p style="font-size:13px;color:#5b574f;margin:0 0 10px">
              ${__("Clients can orbit the live 3D model in any browser, inspect finishes, and digitally sign & approve without logging in.")}
            </p>
            <div style="display:flex;gap:8px;align-items:center;margin-bottom:12px">
              <input type="text" id="sh-rev-link-inp" readonly value="${frappe.utils.escape_html(reviewUrl)}" style="flex:1;padding:8px 10px;border:1px solid #dfd9cd;border-radius:8px;font-size:12.5px;background:#faf9f6" />
              <button type="button" class="btn btn-default btn-sm" id="sh-rev-copy-btn">${__("Copy")}</button>
              <a href="${frappe.utils.escape_html(reviewUrl)}" target="_blank" rel="noopener" class="btn btn-primary btn-sm">${__("Open ↗")}</a>
            </div>
          `,
        },
        {
          fieldname: "client_email",
          fieldtype: "Data",
          label: __("Email This 3D Review Link Directly to Client (optional)"),
          options: "Email",
          description: __("Sent automatically via your configured Resend studio email."),
        },
      ],
      primary_action_label: __("Send Email to Client"),
      primary_action: async (vals) => {
        if (!vals.client_email) {
          d.hide();
          return;
        }
        const sr = await frappe.call({
          method: "sahaab.api.client_review.create_client_review_link",
          type: "POST",
          args: { revision_name: this.lastRevision, send_email: 1, client_email: vals.client_email },
        });
        frappe.show_alert({
          message: sr.message?.emailed ? __("3D Review invitation emailed to {0}", [vals.client_email]) : __("Link ready (SMTP skipped)"),
          indicator: "green",
        });
        d.hide();
      },
    });
    d.show();
    d.$wrapper.find("#sh-rev-copy-btn").on("click", () => {
      navigator.clipboard?.writeText(reviewUrl);
      frappe.show_alert({ message: __("Client 3D Review link copied!"), indicator: "green" });
    });
  }

  openCncNestingDialog() {
    const { rows } = this.viewport.getCutlistAndMetrics();
    if (!rows || !rows.length) {
      frappe.msgprint(__("No cutlist parts available yet."));
      return;
    }
    let lastDxf = "";
    const d = new frappe.ui.Dialog({
      title: __("2D CNC Sheet Nesting Optimizer & Nested .DXF"),
      size: "extra-large",
      fields: [
        {
          fieldname: "sheet_preset",
          fieldtype: "Select",
          label: __("Stock Sheet Size (mm)"),
          options: "2440 x 1220 (Standard 8×4 ft)\n3050 x 1220 (10×4 ft)\n2800 x 2070 (Euro Board)\n3210 x 2250 (Jumbo Glass)",
          default: "2440 x 1220 (Standard 8×4 ft)",
        },
        { fieldtype: "Column Break" },
        { fieldname: "kerf_mm", fieldtype: "Float", label: __("CNC Bit / Saw Kerf (mm)"), default: 3.2 },
        { fieldtype: "Column Break" },
        { fieldname: "allow_rotation", fieldtype: "Check", label: __("Allow 90° Grain Rotation"), default: 1 },
        { fieldtype: "Section Break" },
        { fieldname: "nesting_html", fieldtype: "HTML" },
      ],
      primary_action_label: __("Run Nesting Optimizer"),
      primary_action: async (vals) => {
        const dims = (vals.sheet_preset || "2440 x 1220").split("(")[0].split("x").map((s) => Number(s.trim()));
        const r = await frappe.call({
          method: "sahaab.api.cnc_nesting.optimize_cnc_nesting",
          type: "POST",
          freeze: true,
          freeze_message: __("Optimizing 2D CNC sheet nesting..."),
          args: {
            cutlist_json: JSON.stringify(rows),
            sheet_length_mm: dims[0] || 2440,
            sheet_width_mm: dims[1] || 1220,
            kerf_mm: Number(vals.kerf_mm || 3.2),
            allow_rotation: vals.allow_rotation ? 1 : 0,
          },
        });
        const res = r.message || {};
        lastDxf = res.dxf_content || "";
        const sheetsHtml = (res.sheets || []).map((s) => `
          <div style="background:#ffffff;border:1px solid #e4dfd5;border-radius:12px;padding:12px;margin-bottom:12px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;font-size:12.5px">
              <strong>${__("Sheet #{0}", [s.sheet_index])} · ${frappe.utils.escape_html(s.material)} (${s.thickness_mm} mm)</strong>
              <span style="color:#2f6f4e;font-weight:600">${s.part_count} ${__("parts")} · ${s.utilization_pct}% ${__("used")} (${s.waste_pct}% ${__("waste")})</span>
            </div>
            ${s.svg}
          </div>
        `).join("");
        const oversizedNote = (res.oversized_parts || []).length
          ? `<div style="padding:10px 12px;background:#fffbeb;border:1px solid #fde68a;border-radius:10px;color:#92400e;font-size:12px;margin-bottom:12px">
              ⚠️ ${__("{0} oversized linear/long part(s) exceed selected sheet size (e.g. long stringers — cut from bar stock or choose a larger sheet).", [res.oversized_parts.length])}
            </div>`
          : "";
        d.fields_dict.nesting_html.$wrapper.html(`
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;background:#faf9f6;border:1px solid #e4dfd5;border-radius:12px;padding:12px 14px;margin-bottom:12px">
            <div style="font-size:13px">
              <b>${res.total_sheets || 0}</b> ${__("sheets")} · <b>${res.total_parts_nested || 0}</b> ${__("parts nested")} ·
              ${__("Avg Utilization")}: <b style="color:#2f6f4e">${res.overall_utilization_pct || 0}%</b>
            </div>
            ${lastDxf ? `<button type="button" class="btn btn-primary btn-sm" id="sh-dl-nested-dxf">⬇ ${__("Download Nested CNC .DXF")}</button>` : ""}
          </div>
          ${oversizedNote}
          ${sheetsHtml || `<div style="color:#64748b;font-size:13px">${__("No sheet-sized panels nested for this sheet dimension.")}</div>`}
        `);
        d.fields_dict.nesting_html.$wrapper.find("#sh-dl-nested-dxf").on("click", () => {
          const blob = new Blob([lastDxf], { type: "application/dxf" });
          const a = document.createElement("a");
          a.href = URL.createObjectURL(blob);
          a.download = `sahaab-cnc-nested-${Date.now()}.dxf`;
          a.click();
          URL.revokeObjectURL(a.href);
        });
      },
    });
    d.show();
    // Auto-run once immediately with standard 2440x1220 sheet
    setTimeout(() => d.get_primary_btn().trigger("click"), 120);
  }
}
