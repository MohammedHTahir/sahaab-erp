/**
 * Sahaab Browser 3D CAD Engine (Three.js + TransformControls + AutoCAD DXF/OBJ/STL/GLB + Parametric Builders)
 * Self-hosted ESBuild bundle compiled automatically by `bench build --app sahaab`.
 */
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { TransformControls } from "three/examples/jsm/controls/TransformControls.js";
import { OBJLoader } from "three/examples/jsm/loaders/OBJLoader.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { STLExporter } from "three/examples/jsm/exporters/STLExporter.js";
import { OBJExporter } from "three/examples/jsm/exporters/OBJExporter.js";

const DEFAULT_MATERIALS = {
  "MAT-OAK-40": { material_code: "MAT-OAK-40", material_name: "European White Oak (40mm)", category: "Timber & Veneer", unit_uom: "m2", unit_rate: 185, thickness_mm: 40, waste_factor_pct: 14, hex_color: "#c69f73", roughness: 0.62, metalness: 0.04, opacity: 1.0 },
  "MAT-WALNUT-32": { material_code: "MAT-WALNUT-32", material_name: "American Black Walnut (32mm)", category: "Timber & Veneer", unit_uom: "m2", unit_rate: 240, thickness_mm: 32, waste_factor_pct: 15, hex_color: "#6b442a", roughness: 0.56, metalness: 0.05, opacity: 1.0 },
  "MAT-MDF-18": { material_code: "MAT-MDF-18", material_name: "Matte Lacquered MDF (18mm)", category: "Sheet Board (MDF/Plywood)", unit_uom: "m2", unit_rate: 68, thickness_mm: 18, waste_factor_pct: 12, hex_color: "#e8e4dc", roughness: 0.45, metalness: 0.02, opacity: 1.0 },
  "MAT-STEEL-BLK": { material_code: "MAT-STEEL-BLK", material_name: "Powder-Coated Matte Black Steel", category: "Structural Steel", unit_uom: "m", unit_rate: 54, thickness_mm: 10, waste_factor_pct: 8, hex_color: "#262b33", roughness: 0.42, metalness: 0.78, opacity: 1.0 },
  "MAT-BRASS-BR": { material_code: "MAT-BRASS-BR", material_name: "Brushed Architectural Brass", category: "Structural Steel", unit_uom: "m", unit_rate: 95, thickness_mm: 6, waste_factor_pct: 8, hex_color: "#c9a25e", roughness: 0.28, metalness: 0.88, opacity: 1.0 },
  "MAT-GLASS-15": { material_code: "MAT-GLASS-15", material_name: "Tempered Laminated Glass (15mm)", category: "Tempered Glass", unit_uom: "m2", unit_rate: 165, thickness_mm: 15, waste_factor_pct: 10, hex_color: "#bfe3ec", roughness: 0.08, metalness: 0.12, opacity: 0.36 },
  "MAT-MARBLE-20": { material_code: "MAT-MARBLE-20", material_name: "Honed Carrara Marble (20mm)", category: "Natural Stone", unit_uom: "m2", unit_rate: 310, thickness_mm: 20, waste_factor_pct: 15, hex_color: "#f1efe9", roughness: 0.30, metalness: 0.05, opacity: 1.0 },
  "MAT-HW-SPIGOT": { material_code: "MAT-HW-SPIGOT", material_name: "Stainless Standoff & Hardware Kit", category: "Hardware & Fittings", unit_uom: "Nos", unit_rate: 28, thickness_mm: 12, waste_factor_pct: 5, hex_color: "#cbd5e1", roughness: 0.22, metalness: 0.92, opacity: 1.0 },
};

/* ==================== AUTOCAD ASCII DXF PARSER (2D + 3D + EXTRUDE) ==================== */
function parseDXF(text, { unitScale = 1.0, extrudeMm = 40.0 } = {}) {
  const rawLines = String(text || "").replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
  const pairs = [];
  for (let i = 0; i + 1 < rawLines.length; i += 2) {
    const code = parseInt(rawLines[i].trim(), 10);
    const val = rawLines[i + 1].trim();
    if (!Number.isNaN(code)) pairs.push([code, val]);
  }

  let inEntities = false;
  const entities = [];
  let cur = null;

  for (let i = 0; i < pairs.length; i++) {
    const [code, val] = pairs[i];
    if (code === 0 && val === "SECTION") {
      if (pairs[i + 1] && pairs[i + 1][0] === 2 && pairs[i + 1][1] === "ENTITIES") {
        inEntities = true;
        i += 1;
      }
      continue;
    }
    if (code === 0 && val === "ENDSEC") {
      if (cur) { entities.push(cur); cur = null; }
      inEntities = false;
      continue;
    }
    if (!inEntities) continue;

    if (code === 0) {
      if (cur) entities.push(cur);
      cur = { type: val, layer: "0", pts: [], closed: false, data: {} };
    } else if (cur) {
      if (code === 8) cur.layer = val || "0";
      else if (cur.type === "LWPOLYLINE") {
        if (code === 70) cur.closed = (parseInt(val, 10) & 1) === 1;
        else if (code === 10) cur.pts.push({ x: parseFloat(val) * unitScale, y: 0, z: 0 });
        else if (code === 20 && cur.pts.length) cur.pts[cur.pts.length - 1].y = parseFloat(val) * unitScale;
        else if (code === 38) cur.data.elev = parseFloat(val) * unitScale;
      } else {
        cur.data[code] = parseFloat(val);
      }
    }
  }
  if (cur) entities.push(cur);

  // Group into Three.js meshes by layer
  const byLayer = new Map();
  const ensureLayer = (name) => {
    if (!byLayer.has(name)) byLayer.set(name, { shapes: [], lineSegments: [], faces3d: [] });
    return byLayer.get(name);
  };

  for (const e of entities) {
    const bucket = ensureLayer(e.layer || "0");
    if (e.type === "LINE") {
      const x1 = (e.data[10] || 0) * unitScale, y1 = (e.data[20] || 0) * unitScale, z1 = (e.data[30] || 0) * unitScale;
      const x2 = (e.data[11] || 0) * unitScale, y2 = (e.data[21] || 0) * unitScale, z2 = (e.data[31] || 0) * unitScale;
      bucket.lineSegments.push([x1, z1, -y1, x2, z2, -y2]);
    } else if (e.type === "CIRCLE") {
      const cx = (e.data[10] || 0) * unitScale, cy = (e.data[20] || 0) * unitScale, r = (e.data[40] || 50) * unitScale;
      const shape = new THREE.Shape();
      shape.absarc(cx, cy, Math.max(1, r), 0, Math.PI * 2, false);
      bucket.shapes.push(shape);
    } else if (e.type === "LWPOLYLINE" && e.pts.length >= 2) {
      const first = e.pts[0], last = e.pts[e.pts.length - 1];
      const isClosed = e.closed || (e.pts.length >= 3 && Math.hypot(first.x - last.x, first.y - last.y) < 1e-2);
      if (isClosed && e.pts.length >= 3) {
        const shape = new THREE.Shape();
        shape.moveTo(e.pts[0].x, e.pts[0].y);
        for (let k = 1; k < e.pts.length; k++) shape.lineTo(e.pts[k].x, e.pts[k].y);
        shape.closePath();
        bucket.shapes.push(shape);
      } else {
        for (let k = 0; k + 1 < e.pts.length; k++) {
          const a = e.pts[k], b = e.pts[k + 1];
          bucket.lineSegments.push([a.x, 0, -a.y, b.x, 0, -b.y]);
        }
      }
    } else if (e.type === "3DFACE") {
      const v = [
        [(e.data[10] || 0) * unitScale, (e.data[30] || 0) * unitScale, -(e.data[20] || 0) * unitScale],
        [(e.data[11] || 0) * unitScale, (e.data[31] || 0) * unitScale, -(e.data[21] || 0) * unitScale],
        [(e.data[12] || 0) * unitScale, (e.data[32] || 0) * unitScale, -(e.data[22] || 0) * unitScale],
        [(e.data[13] || e.data[12] || 0) * unitScale, (e.data[33] || e.data[32] || 0) * unitScale, -(e.data[23] || e.data[22] || 0) * unitScale],
      ];
      bucket.faces3d.push([v[0], v[1], v[2]]);
      if (Math.hypot(v[3][0] - v[2][0], v[3][1] - v[2][1], v[3][2] - v[2][2]) > 1e-3) {
        bucket.faces3d.push([v[0], v[2], v[3]]);
      }
    }
  }

  const parts = [];
  let idx = 0;
  for (const [layer, bucket] of byLayer.entries()) {
    if (bucket.shapes.length) {
      for (let s = 0; s < bucket.shapes.length; s++) {
        const geom = new THREE.ExtrudeGeometry(bucket.shapes[s], {
          depth: Math.max(5, extrudeMm),
          bevelEnabled: false,
          curveSegments: 24,
        });
        // AutoCAD XY plan -> Three.js XZ floor with +Y extrusion
        geom.rotateX(-Math.PI / 2);
        geom.computeBoundingBox();
        parts.push({
          name: `DXF ${layer} Solid #${s + 1}`,
          role: "Imported AutoCAD Drawing",
          material_code: "MAT-MDF-18",
          geometry: geom,
        });
        idx += 1;
      }
    }
    if (bucket.faces3d.length) {
      const pos = [];
      for (const tri of bucket.faces3d) {
        pos.push(...tri[0], ...tri[1], ...tri[2]);
      }
      const geom = new THREE.BufferGeometry();
      geom.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      geom.computeVertexNormals();
      parts.push({
        name: `DXF ${layer} 3D Mesh`,
        role: "Imported AutoCAD Drawing",
        material_code: "MAT-OAK-40",
        geometry: geom,
      });
      idx += 1;
    }
    if (bucket.lineSegments.length && !bucket.shapes.length && !bucket.faces3d.length) {
      // Extrude line segments as thin architectural wall/profile ribs so they are selectable & measurable in 3D
      const wallThick = Math.max(10, Math.min(120, extrudeMm * 0.15));
      for (let k = 0; k < Math.min(bucket.lineSegments.length, 250); k++) {
        const [x1, y1, z1, x2, y2, z2] = bucket.lineSegments[k];
        const len = Math.hypot(x2 - x1, z2 - z1);
        if (len < 1) continue;
        const geom = new THREE.BoxGeometry(len, Math.max(10, extrudeMm), wallThick);
        const angle = Math.atan2(-(z2 - z1), x2 - x1);
        geom.rotateY(angle);
        geom.translate((x1 + x2) / 2, Math.max(10, extrudeMm) / 2 + (y1 + y2) / 2, (z1 + z2) / 2);
        parts.push({
          name: `DXF ${layer} Wall #${k + 1}`,
          role: "Imported AutoCAD Drawing",
          material_code: "MAT-MDF-18",
          geometry: geom,
        });
        idx += 1;
      }
    }
  }
  return { parts, entityCount: entities.length, layerCount: byLayer.size };
}

/* ==================== AUTOCAD DXF EXPORTER (2D PLAN + 3D FACES) ==================== */
function exportSceneToDXF(meshes) {
  const out = [
    "0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC",
    "0", "SECTION", "2", "ENTITIES",
  ];
  const vA = new THREE.Vector3(), vB = new THREE.Vector3(), vC = new THREE.Vector3();
  for (const mesh of meshes) {
    if (!mesh.visible || !mesh.geometry) continue;
    mesh.updateWorldMatrix(true, false);
    const geom = mesh.geometry;
    const pos = geom.attributes.position;
    if (!pos) continue;
    const idx = geom.index;
    const layer = String(mesh.userData.role || "SAHAAB").replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 30);
    const triCount = idx ? idx.count / 3 : pos.count / 3;
    const step = triCount > 1500 ? Math.ceil(triCount / 1500) : 1;
    for (let t = 0; t < triCount; t += step) {
      const i0 = idx ? idx.getX(t * 3) : t * 3;
      const i1 = idx ? idx.getX(t * 3 + 1) : t * 3 + 1;
      const i2 = idx ? idx.getX(t * 3 + 2) : t * 3 + 2;
      vA.fromBufferAttribute(pos, i0).applyMatrix4(mesh.matrixWorld);
      vB.fromBufferAttribute(pos, i1).applyMatrix4(mesh.matrixWorld);
      vC.fromBufferAttribute(pos, i2).applyMatrix4(mesh.matrixWorld);
      // Three.js (x, y_up, z) -> AutoCAD (X=x, Y=-z, Z=y)
      out.push(
        "0", "3DFACE", "8", layer,
        "10", vA.x.toFixed(2), "20", (-vA.z).toFixed(2), "30", vA.y.toFixed(2),
        "11", vB.x.toFixed(2), "21", (-vB.z).toFixed(2), "31", vB.y.toFixed(2),
        "12", vC.x.toFixed(2), "22", (-vC.z).toFixed(2), "32", vC.y.toFixed(2),
        "13", vC.x.toFixed(2), "23", (-vC.z).toFixed(2), "33", vC.y.toFixed(2)
      );
    }
  }
  out.push("0", "ENDSEC", "0", "EOF");
  return out.join("\n");
}

/* ==================== 7 PARAMETRIC INTERIOR DESIGN GENERATORS (MILLIMETRES) ==================== */
function makeBoxPart(name, role, matCode, L, H, W, cx, cy, cz, rx = 0, ry = 0, rz = 0, edge = "4 sides") {
  return {
    id: `p_${Math.random().toString(36).slice(2, 10)}`,
    kind: "box",
    name,
    role,
    material_code: matCode,
    dims: { l: Math.max(1, L), h: Math.max(1, H), w: Math.max(1, W) },
    pos: { x: cx, y: cy, z: cz },
    rot: { x: rx, y: ry, z: rz },
    edge_banding: edge,
  };
}

function makeCylPart(name, role, matCode, radius, height, cx, cy, cz) {
  return {
    id: `p_${Math.random().toString(36).slice(2, 10)}`,
    kind: "cylinder",
    name,
    role,
    material_code: matCode,
    dims: { l: radius * 2, h: height, w: radius * 2, radius },
    pos: { x: cx, y: cy, z: cz },
    rot: { x: 0, y: 0, z: 0 },
    edge_banding: "",
  };
}

function generateParametricParts(preset, spec = {}) {
  const parts = [];
  if (preset === "stair_straight") {
    const H = Number(spec.floor_height_mm || 3000);
    const Run = Number(spec.horizontal_run_mm || 4200);
    const W = Number(spec.width_mm || 1050);
    const risers = Math.max(4, Math.min(30, Number(spec.risers || 16)));
    const goings = risers - 1;
    const rise = H / risers;
    const going = Run / goings;
    const treadD = Number(spec.tread_depth_mm || Math.max(260, going + 25));
    const treadT = Number(spec.tread_thickness_mm || 40);
    const treadMat = spec.tread_material || "MAT-OAK-40";
    const steelMat = spec.steel_material || "MAT-STEEL-BLK";
    const glassMat = spec.glass_material || "MAT-GLASS-15";
    const supportSys = spec.support_system || "side_stringers";
    const glassSides = spec.glass_sides || "both";

    for (let i = 0; i < goings; i++) {
      const cx = i * going + treadD / 2;
      const cy = (i + 1) * rise - treadT / 2;
      parts.push(makeBoxPart(`Timber Tread ${String(i + 1).padStart(2, "0")}`, "Tread", treadMat, treadD, treadT, W, cx, cy, 0));
      if (supportSys === "individual_supports") {
        const supH = Math.max(80, rise * 0.78);
        parts.push(makeBoxPart(`Steel Support ${String(i + 1).padStart(2, "0")}`, "Steel Support", steelMat, 90, supH, 14, cx - treadD * 0.15, cy - treadT / 2 - supH / 2, 0, 0, 0, 0, ""));
      }
    }
    const diag = Math.hypot(Run, H);
    const angleDeg = (Math.atan2(H, Run) * 180) / Math.PI;
    if (supportSys === "side_stringers") {
      parts.push(makeBoxPart("Left Steel Stringer", "Stringer", steelMat, diag, 240, 14, Run / 2, H / 2 - 40, -W / 2 - 7, 0, 0, angleDeg, ""));
      parts.push(makeBoxPart("Right Steel Stringer", "Stringer", steelMat, diag, 240, 14, Run / 2, H / 2 - 40, W / 2 + 7, 0, 0, angleDeg, ""));
    } else if (supportSys === "central_spine") {
      parts.push(makeBoxPart("Central Steel Spine Beam", "Stringer", steelMat, diag, 200, 140, Run / 2, H / 2 - 110, 0, 0, 0, angleDeg, ""));
    }

    const glassH = 1000;
    const sides = glassSides === "both" ? [["Left", -W / 2 + 8], ["Right", W / 2 - 8]]
      : glassSides === "left" ? [["Left", -W / 2 + 8]]
      : glassSides === "right" ? [["Right", W / 2 - 8]] : [];
    for (const [label, zPos] of sides) {
      parts.push(makeBoxPart(`${label} Tempered Glass Balustrade`, "Glass Panel", glassMat, diag, glassH, 15, Run / 2, H / 2 + glassH / 2, zPos, 0, 0, angleDeg, "Polished"));
      parts.push(makeBoxPart(`${label} Architectural Handrail`, "Handrail", treadMat, diag + 60, 42, 48, Run / 2, H / 2 + glassH + 22, zPos, 0, 0, angleDeg, ""));
    }
    return parts;
  }

  if (preset === "stair_l_shape") {
    const H = Number(spec.floor_height_mm || 3100);
    const W = Number(spec.width_mm || 1050);
    const risers = Math.max(8, Math.min(28, Number(spec.risers || 16)));
    const rise = H / risers;
    const going = 280;
    const treadT = Number(spec.tread_thickness_mm || 40);
    const treadMat = spec.tread_material || "MAT-OAK-40";
    const steelMat = spec.steel_material || "MAT-STEEL-BLK";
    const glassMat = spec.glass_material || "MAT-GLASS-15";
    const n1 = Math.floor(risers / 2);
    const n2 = risers - n1 - 1;

    for (let i = 0; i < n1; i++) {
      parts.push(makeBoxPart(`Flight 1 Tread ${i + 1}`, "Tread", treadMat, 300, treadT, W, i * going + 150, (i + 1) * rise - treadT / 2, 0));
    }
    const landX = n1 * going + W / 2;
    const landY = (n1 + 1) * rise - treadT / 2;
    parts.push(makeBoxPart("Quarter-Turn Landing Platform", "Tread", treadMat, W, treadT + 20, W, landX, landY, 0));
    parts.push(makeBoxPart("Landing Steel Frame", "Stringer", steelMat, W - 40, 140, W - 40, landX, landY - 90, 0, 0, 0, 0, ""));

    for (let j = 0; j < n2; j++) {
      const z = W / 2 + j * going + 150;
      const y = (n1 + 2 + j) * rise - treadT / 2;
      parts.push(makeBoxPart(`Flight 2 Tread ${j + 1}`, "Tread", treadMat, W, treadT, 300, landX, y, z));
    }
    // Outer stringers & glass
    const run1 = n1 * going, h1 = n1 * rise;
    const diag1 = Math.hypot(run1, h1), ang1 = (Math.atan2(h1, run1) * 180) / Math.PI;
    parts.push(makeBoxPart("Flight 1 Spine Beam", "Stringer", steelMat, diag1, 180, 120, run1 / 2, h1 / 2 - 90, 0, 0, 0, ang1, ""));
    parts.push(makeBoxPart("Flight 1 Glass Guard", "Glass Panel", glassMat, diag1, 980, 15, run1 / 2, h1 / 2 + 490, -W / 2, 0, 0, ang1, "Polished"));
    const run2 = n2 * going, h2 = n2 * rise;
    const diag2 = Math.hypot(run2, h2), ang2 = (Math.atan2(h2, run2) * 180) / Math.PI;
    parts.push(makeBoxPart("Flight 2 Spine Beam", "Stringer", steelMat, 120, 180, diag2, landX, (n1 + 1) * rise + h2 / 2 - 90, W / 2 + run2 / 2, -ang2, 0, 0, ""));
    parts.push(makeBoxPart("Flight 2 Glass Guard", "Glass Panel", glassMat, 15, 980, diag2, landX + W / 2, (n1 + 1) * rise + h2 / 2 + 490, W / 2 + run2 / 2, -ang2, 0, 0, "Polished"));
    return parts;
  }

  if (preset === "stair_u_shape") {
    const H = Number(spec.floor_height_mm || 3200);
    const W = Number(spec.width_mm || 1000);
    const risers = Math.max(10, Math.min(28, Number(spec.risers || 16)));
    const rise = H / risers;
    const going = 275;
    const treadT = Number(spec.tread_thickness_mm || 40);
    const gap = 160;
    const n1 = Math.floor(risers / 2);
    const n2 = risers - n1 - 1;
    const treadMat = spec.tread_material || "MAT-OAK-40";
    const steelMat = spec.steel_material || "MAT-STEEL-BLK";
    const glassMat = spec.glass_material || "MAT-GLASS-15";

    for (let i = 0; i < n1; i++) {
      parts.push(makeBoxPart(`Lower Flight Tread ${i + 1}`, "Tread", treadMat, 295, treadT, W, i * going + 148, (i + 1) * rise - treadT / 2, -(W / 2 + gap / 2)));
    }
    const landX = n1 * going + W / 2;
    const landY = (n1 + 1) * rise - treadT / 2;
    parts.push(makeBoxPart("Half-Turn Mid Landing", "Tread", treadMat, W, treadT + 20, W * 2 + gap, landX, landY, 0));
    parts.push(makeBoxPart("Mid Landing Steel Subframe", "Stringer", steelMat, W - 40, 140, W * 2 + gap - 40, landX, landY - 90, 0, 0, 0, 0, ""));

    for (let j = 0; j < n2; j++) {
      const x = n1 * going - j * going - 148;
      const y = (n1 + 2 + j) * rise - treadT / 2;
      parts.push(makeBoxPart(`Upper Flight Tread ${j + 1}`, "Tread", treadMat, 295, treadT, W, x, y, W / 2 + gap / 2));
    }
    const run1 = n1 * going, h1 = n1 * rise, diag1 = Math.hypot(run1, h1), ang1 = (Math.atan2(h1, run1) * 180) / Math.PI;
    parts.push(makeBoxPart("Lower Spine Beam", "Stringer", steelMat, diag1, 180, 120, run1 / 2, h1 / 2 - 90, -(W / 2 + gap / 2), 0, 0, ang1, ""));
    parts.push(makeBoxPart("Upper Spine Beam", "Stringer", steelMat, diag1, 180, 120, run1 / 2, (n1 + 1) * rise + h1 / 2 - 90, W / 2 + gap / 2, 0, 0, -ang1, ""));
    parts.push(makeBoxPart("Inner Well Glass Balustrade", "Glass Panel", glassMat, diag1, 950, 15, run1 / 2, h1 / 2 + 480, -gap / 2, 0, 0, ang1, "Polished"));
    return parts;
  }

  if (preset === "stair_spiral") {
    const H = Number(spec.floor_height_mm || 3000);
    const radius = Number(spec.width_mm || 900);
    const risers = Math.max(8, Math.min(28, Number(spec.risers || 15)));
    const rise = H / risers;
    const treadT = Number(spec.tread_thickness_mm || 40);
    const totalAngle = Number(spec.total_angle_deg || 300);
    const treadMat = spec.tread_material || "MAT-OAK-40";
    const steelMat = spec.steel_material || "MAT-STEEL-BLK";
    const colR = 95;

    parts.push(makeCylPart("Central Structural Steel Column", "Stringer", steelMat, colR, H + 1000, 0, (H + 1000) / 2, 0));
    const stepDeg = totalAngle / risers;
    for (let i = 0; i < risers; i++) {
      const deg = i * stepDeg;
      const rad = (deg * Math.PI) / 180;
      const rMid = colR + (radius - colR) * 0.52;
      const cx = Math.cos(rad) * rMid;
      const cz = Math.sin(rad) * rMid;
      const cy = (i + 1) * rise - treadT / 2;
      parts.push(makeBoxPart(`Spiral Tread ${String(i + 1).padStart(2, "0")}`, "Tread", treadMat, radius - colR, treadT, 310, cx, cy, cz, 0, -deg, 0));
      const postX = Math.cos(rad) * (radius - 28);
      const postZ = Math.sin(rad) * (radius - 28);
      parts.push(makeCylPart(`Baluster Post ${i + 1}`, "Steel Support", steelMat, 14, 960, postX, cy + 490, postZ));
    }
    return parts;
  }

  if (preset === "dining_table") {
    const L = Number(spec.length_mm || 2800);
    const W = Number(spec.width_mm || 1100);
    const H = Number(spec.height_mm || 750);
    const topT = Number(spec.top_thickness_mm || 42);
    const topMat = spec.top_material || "MAT-WALNUT-32";
    const baseMat = spec.base_material || "MAT-STEEL-BLK";

    parts.push(makeBoxPart("Solid Tabletop Slab", "Table Component", topMat, L, topT, W, 0, H - topT / 2, 0));
    parts.push(makeBoxPart("Under-Top Structural Apron Beam", "Steel Support", baseMat, L - 520, 60, 80, 0, H - topT - 30, 0, 0, 0, 0, ""));
    const legH = H - topT;
    const insetX = L * 0.34;
    parts.push(makeBoxPart("Left Architectural Plinth Leg", "Table Component", baseMat, 110, legH, W * 0.68, -insetX, legH / 2, 0, 0, 0, 0, ""));
    parts.push(makeBoxPart("Right Architectural Plinth Leg", "Table Component", baseMat, 110, legH, W * 0.68, insetX, legH / 2, 0, 0, 0, 0, ""));
    parts.push(makeBoxPart("Brushed Brass Floor Accent Bar", "Hardware & Fittings", "MAT-BRASS-BR", L * 0.68, 22, 60, 0, 11, 0, 0, 0, 0, ""));
    return parts;
  }

  if (preset === "cabinet_wardrobe") {
    const L = Number(spec.length_mm || 2400);
    const H = Number(spec.height_mm || 2400);
    const D = Number(spec.depth_mm || 600);
    const bays = Math.max(2, Math.min(6, Number(spec.bays || 4)));
    const shelves = Math.max(2, Math.min(8, Number(spec.shelves || 4)));
    const t = 18;
    const plinthH = 100;
    const bodyMat = spec.body_material || "MAT-MDF-18";
    const doorMat = spec.door_material || "MAT-OAK-40";
    const hwMat = "MAT-BRASS-BR";

    parts.push(makeBoxPart("Recessed Toe-Kick Plinth", "Cabinet Module", bodyMat, L - 40, plinthH, D - 60, 0, plinthH / 2, -20));
    parts.push(makeBoxPart("Bottom Carcass Deck", "Cabinet Module", bodyMat, L, t, D, 0, plinthH + t / 2, 0));
    parts.push(makeBoxPart("Top Carcass Crown", "Cabinet Module", bodyMat, L, t, D, 0, H - t / 2, 0));
    parts.push(makeBoxPart("Full-Height Back Panel", "Cabinet Module", bodyMat, L - 2 * t, H - plinthH - 2 * t, 12, 0, plinthH + (H - plinthH) / 2, -D / 2 + 6));

    const bayW = (L - t * (bays + 1)) / bays;
    for (let i = 0; i <= bays; i++) {
      const x = -L / 2 + t / 2 + i * (bayW + t);
      parts.push(makeBoxPart(i === 0 ? "Left End Gable" : i === bays ? "Right End Gable" : `Internal Divider ${i}`, "Cabinet Module", bodyMat, t, H - plinthH - 2 * t, D, x, plinthH + (H - plinthH) / 2, 0));
    }
    for (let b = 0; b < bays; b++) {
      const bx = -L / 2 + t + b * (bayW + t) + bayW / 2;
      for (let s = 1; s <= shelves; s++) {
        const sy = plinthH + ((H - plinthH) / (shelves + 1)) * s;
        parts.push(makeBoxPart(`Bay ${b + 1} Shelf ${s}`, "Cabinet Module", bodyMat, bayW - 4, t, D - 40, bx, sy, -10));
      }
      // Door leaf + brass pull handle
      parts.push(makeBoxPart(`Cabinet Door Leaf ${b + 1}`, "Cabinet Module", doorMat, bayW + t - 4, H - plinthH - 6, 20, bx, plinthH + (H - plinthH) / 2, D / 2 + 12));
      const handleX = bx + (b % 2 === 0 ? bayW * 0.36 : -bayW * 0.36);
      parts.push(makeBoxPart(`Brass Pull Handle ${b + 1}`, "Hardware & Fittings", hwMat, 14, 240, 26, handleX, plinthH + (H - plinthH) * 0.45, D / 2 + 34, 0, 0, 0, ""));
    }
    return parts;
  }

  if (preset === "wall_slats") {
    const L = Number(spec.length_mm || 3200);
    const H = Number(spec.height_mm || 2700);
    const slatW = Number(spec.slat_width_mm || 38);
    const slatD = Number(spec.slat_depth_mm || 28);
    const gap = Number(spec.slat_gap_mm || 22);
    const slatMat = spec.slat_material || "MAT-OAK-40";
    const backMat = "MAT-STEEL-BLK";

    parts.push(makeBoxPart("Acoustic Felt Backing Panel", "Architectural Element", backMat, L, H, 12, 0, H / 2, -6));
    const pitch = Math.max(20, slatW + gap);
    const count = Math.min(80, Math.floor(L / pitch));
    const startX = -((count - 1) * pitch) / 2;
    for (let i = 0; i < count; i++) {
      parts.push(makeBoxPart(`Vertical Timber Slat ${String(i + 1).padStart(2, "0")}`, "Architectural Element", slatMat, slatW, H, slatD, startX + i * pitch, H / 2, slatD / 2));
    }
    return parts;
  }

  return parts;
}

/* ==================== MAIN STUDIO CONTROLLER FACTORY ==================== */
function createViewport(container, { materials = [], onSelect, onChange, onMeasure } = {}) {
  const matMap = { ...DEFAULT_MATERIALS };
  for (const m of materials) {
    if (m && m.material_code) matMap[m.material_code] = m;
  }

  const width = Math.max(200, container.clientWidth || 900);
  const height = Math.max(200, container.clientHeight || 460);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#f2efe9");

  const perspCam = new THREE.PerspectiveCamera(42, width / height, 5, 250000);
  perspCam.position.set(4200, 3200, 4800);

  const aspect = width / height;
  const orthoFrustum = 4500;
  const orthoCam = new THREE.OrthographicCamera(
    (-orthoFrustum * aspect) / 2, (orthoFrustum * aspect) / 2,
    orthoFrustum / 2, -orthoFrustum / 2,
    -50000, 150000
  );
  orthoCam.position.copy(perspCam.position);

  let activeCam = perspCam;

  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(width, height);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  container.innerHTML = "";
  container.appendChild(renderer.domElement);

  // Studio Architectural Lighting
  scene.add(new THREE.HemisphereLight(0xfffdf8, 0x8a8275, 1.4));
  const sun = new THREE.DirectionalLight(0xfff9f0, 1.8);
  sun.position.set(4500, 7500, 4000);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.near = 500;
  sun.shadow.camera.far = 25000;
  const d = 5500;
  sun.shadow.camera.left = -d; sun.shadow.camera.right = d;
  sun.shadow.camera.top = d; sun.shadow.camera.bottom = -d;
  scene.add(sun);

  const fill = new THREE.DirectionalLight(0xe6eef2, 0.52);
  fill.position.set(-4000, 3000, -3500);
  scene.add(fill);

  // Architectural Grid (10m x 10m, 200mm cells) + Axes
  const grid = new THREE.GridHelper(12000, 60, 0xc4bbb0, 0xe3ddd2);
  scene.add(grid);
  const axes = new THREE.AxesHelper(900);
  scene.add(axes);

  const assemblyRoot = new THREE.Group();
  assemblyRoot.name = "SahaabAssembly";
  scene.add(assemblyRoot);

  const measureGroup = new THREE.Group();
  scene.add(measureGroup);

  let orbit = new OrbitControls(activeCam, renderer.domElement);
  orbit.enableDamping = true;
  orbit.dampingFactor = 0.08;

  let transform = new TransformControls(activeCam, renderer.domElement);
  transform.setSpace("world");
  transform.addEventListener("dragging-changed", (ev) => {
    orbit.enabled = !ev.value;
    if (!ev.value) {
      pushUndo();
      emitChange();
    }
  });
  transform.addEventListener("objectChange", () => {
    if (selectedMesh) syncMeshMeta(selectedMesh);
    emitChange();
  });
  scene.add(transform.getHelper ? transform.getHelper() : transform);

  const meshes = [];
  let selectedMesh = null;
  let shadingMode = "shaded";
  let explodeFactor = 0;
  let snapMm = 10;
  let measureMode = false;
  let measureStart = null;
  const undoStack = [];
  const redoStack = [];
  const baseCenters = new Map();

  function buildMaterial(matCode, isSelected = false) {
    const info = matMap[matCode] || DEFAULT_MATERIALS["MAT-OAK-40"];
    const opacity = shadingMode === "xray" ? 0.28 : Number(info.opacity ?? 1.0);
    return new THREE.MeshStandardMaterial({
      color: new THREE.Color(info.hex_color || "#b08968"),
      roughness: Number(info.roughness ?? 0.55),
      metalness: Number(info.metalness ?? 0.08),
      transparent: opacity < 0.99,
      opacity,
      wireframe: shadingMode === "wireframe",
      side: THREE.DoubleSide,
      emissive: new THREE.Color(isSelected ? 0xb47b44 : 0x000000),
      emissiveIntensity: isSelected ? 0.28 : 0.0,
    });
  }

  function refreshMaterials() {
    for (const m of meshes) {
      const mat = buildMaterial(m.userData.material_code, m === selectedMesh);
      if (m.material) m.material.dispose();
      m.material = mat;
    }
  }

  function syncMeshMeta(m) {
    m.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(m);
    const sz = box.getSize(new THREE.Vector3());
    m.userData.dims = {
      l: Math.round(sz.x),
      h: Math.round(sz.y),
      w: Math.round(sz.z),
    };
  }

  function snapshotState() {
    return meshes.map((m) => ({
      id: m.userData.id,
      kind: m.userData.kind || "box",
      name: m.userData.name,
      role: m.userData.role,
      material_code: m.userData.material_code,
      visible: m.visible,
      locked: !!m.userData.locked,
      edge_banding: m.userData.edge_banding || "",
      baseDims: m.userData.baseDims || m.userData.dims,
      pos: { x: m.position.x, y: m.position.y, z: m.position.z },
      rot: {
        x: THREE.MathUtils.radToDeg(m.rotation.x),
        y: THREE.MathUtils.radToDeg(m.rotation.y),
        z: THREE.MathUtils.radToDeg(m.rotation.z),
      },
      scale: { x: m.scale.x, y: m.scale.y, z: m.scale.z },
    }));
  }

  function pushUndo() {
    undoStack.push(JSON.stringify(snapshotState()));
    if (undoStack.length > 40) undoStack.shift();
    redoStack.length = 0;
  }

  function clearParts() {
    transform.detach();
    selectedMesh = null;
    while (assemblyRoot.children.length) {
      const obj = assemblyRoot.children[0];
      assemblyRoot.remove(obj);
      if (obj.geometry) obj.geometry.dispose();
      if (obj.material) obj.material.dispose();
    }
    meshes.length = 0;
    baseCenters.clear();
  }

  function addPartMesh(part, customGeom = null) {
    let geom = customGeom;
    if (!geom) {
      if (part.kind === "cylinder") {
        const r = Number((part.dims && part.dims.radius) || (part.dims && part.dims.l / 2) || 50);
        const h = Number((part.dims && part.dims.h) || 1000);
        geom = new THREE.CylinderGeometry(r, r, h, 28);
      } else {
        const l = Number((part.dims && part.dims.l) || 500);
        const h = Number((part.dims && part.dims.h) || 40);
        const w = Number((part.dims && part.dims.w) || 300);
        geom = new THREE.BoxGeometry(l, h, w);
      }
    }
    const mesh = new THREE.Mesh(geom, buildMaterial(part.material_code || "MAT-OAK-40", false));
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    if (part.pos) mesh.position.set(Number(part.pos.x || 0), Number(part.pos.y || 0), Number(part.pos.z || 0));
    if (part.rot) {
      mesh.rotation.set(
        THREE.MathUtils.degToRad(Number(part.rot.x || 0)),
        THREE.MathUtils.degToRad(Number(part.rot.y || 0)),
        THREE.MathUtils.degToRad(Number(part.rot.z || 0))
      );
    }
    if (part.scale) mesh.scale.set(Number(part.scale.x || 1), Number(part.scale.y || 1), Number(part.scale.z || 1));
    mesh.visible = part.visible !== false;
    mesh.userData = {
      id: part.id || `p_${Math.random().toString(36).slice(2, 10)}`,
      kind: customGeom ? "mesh" : (part.kind || "box"),
      name: part.name || "CAD Part",
      role: part.role || "Component",
      material_code: part.material_code || "MAT-OAK-40",
      locked: !!part.locked,
      edge_banding: part.edge_banding || "",
      baseDims: part.dims ? { ...part.dims } : null,
    };
    syncMeshMeta(mesh);
    assemblyRoot.add(mesh);
    meshes.push(mesh);
    baseCenters.set(mesh.userData.id, mesh.position.clone());
    return mesh;
  }

  function loadParametric(preset, spec) {
    clearParts();
    const list = generateParametricParts(preset, spec);
    list.forEach((p) => addPartMesh(p));
    explodeFactor = 0;
    pushUndo();
    fitView();
    if (meshes.length) selectById(meshes[0].userData.id);
    emitChange();
  }

  function loadSceneSnapshot(list) {
    clearParts();
    (Array.isArray(list) ? list : []).forEach((p) => {
      addPartMesh({
        ...p,
        dims: p.baseDims || p.dims || { l: 500, h: 40, w: 300 },
      });
    });
    fitView();
    emitChange();
  }

  function selectById(id) {
    const found = meshes.find((m) => m.userData.id === id) || null;
    selectedMesh = found;
    if (found && !found.userData.locked) {
      transform.attach(found);
    } else {
      transform.detach();
    }
    refreshMaterials();
    if (onSelect) onSelect(found ? getPartInfo(found) : null);
  }

  function getPartInfo(m) {
    syncMeshMeta(m);
    return {
      id: m.userData.id,
      name: m.userData.name,
      role: m.userData.role,
      material_code: m.userData.material_code,
      visible: m.visible,
      locked: !!m.userData.locked,
      dims: m.userData.dims,
      pos: { x: Math.round(m.position.x), y: Math.round(m.position.y), z: Math.round(m.position.z) },
      rot: {
        x: Math.round(THREE.MathUtils.radToDeg(m.rotation.x)),
        y: Math.round(THREE.MathUtils.radToDeg(m.rotation.y)),
        z: Math.round(THREE.MathUtils.radToDeg(m.rotation.z)),
      },
      scale: { x: Number(m.scale.x.toFixed(3)), y: Number(m.scale.y.toFixed(3)), z: Number(m.scale.z.toFixed(3)) },
    };
  }

  function computeCutlistAndMetrics() {
    const rootBox = new THREE.Box3();
    let boardSqm = 0, glassSqm = 0, steelM = 0, totalCost = 0;
    const rows = [];

    for (const m of meshes) {
      if (!m.visible) continue;
      syncMeshMeta(m);
      const box = new THREE.Box3().setFromObject(m);
      rootBox.union(box);
      const dims = [m.userData.dims.l, m.userData.dims.w, m.userData.dims.h].sort((a, b) => b - a);
      const L = dims[0], W = dims[1], T = dims[2];
      const mat = matMap[m.userData.material_code] || DEFAULT_MATERIALS["MAT-OAK-40"];
      const area = Number(((L * W) / 1_000_000).toFixed(4));
      const lin = Number((L / 1000).toFixed(3));
      const rate = Number(mat.unit_rate || 100);
      const waste = 1 + Number(mat.waste_factor_pct || 12) / 100;

      let amt = 0;
      if (mat.unit_uom === "m2") {
        amt = area * waste * rate;
        if (mat.category === "Tempered Glass") glassSqm += area;
        else boardSqm += area;
      } else if (mat.unit_uom === "m") {
        amt = lin * waste * rate;
        steelM += lin;
      } else {
        amt = 1 * rate;
      }
      totalCost += amt;
      rows.push({
        part_name: m.userData.name,
        component_role: m.userData.role,
        material_profile: m.userData.material_code,
        length_mm: L,
        width_mm: W,
        thickness_mm: T,
        qty: 1,
        area_sqm: area,
        linear_m: lin,
        edge_banding: m.userData.edge_banding || "",
        unit_rate: rate,
        amount: Number(amt.toFixed(2)),
      });
    }

    const sz = rootBox.isEmpty() ? new THREE.Vector3() : rootBox.getSize(new THREE.Vector3());
    return {
      rows,
      metrics: {
        part_count: rows.length,
        bbox_length_mm: Math.round(sz.x),
        bbox_width_mm: Math.round(sz.z),
        bbox_height_mm: Math.round(sz.y),
        board_area_sqm: Number(boardSqm.toFixed(2)),
        glass_area_sqm: Number(glassSqm.toFixed(2)),
        steel_length_m: Number(steelM.toFixed(2)),
        estimated_material_cost: Number(totalCost.toFixed(2)),
      },
    };
  }

  function checkCollisions() {
    const boxes = meshes.filter((m) => m.visible).map((m) => ({
      name: m.userData.name,
      box: new THREE.Box3().setFromObject(m),
    }));
    const overlaps = [];
    for (let i = 0; i < boxes.length; i++) {
      for (let j = i + 1; j < boxes.length; j++) {
        const a = boxes[i].box, b = boxes[j].box;
        const ox = Math.min(a.max.x, b.max.x) - Math.max(a.min.x, b.min.x);
        const oy = Math.min(a.max.y, b.max.y) - Math.max(a.min.y, b.min.y);
        const oz = Math.min(a.max.z, b.max.z) - Math.max(a.min.z, b.min.z);
        if (ox > 3 && oy > 3 && oz > 3) {
          overlaps.push({ a: boxes[i].name, b: boxes[j].name, mm: [Math.round(ox), Math.round(oy), Math.round(oz)] });
        }
      }
    }
    return overlaps;
  }

  function fitView(presetView = "iso") {
    const box = new THREE.Box3().setFromObject(assemblyRoot);
    const center = box.isEmpty() ? new THREE.Vector3(0, 800, 0) : box.getCenter(new THREE.Vector3());
    const size = box.isEmpty() ? new THREE.Vector3(3000, 2000, 2000) : box.getSize(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z, 1200);
    const dist = maxDim * 1.65;

    if (presetView === "top") activeCam.position.set(center.x, center.y + dist, center.z + 1);
    else if (presetView === "front") activeCam.position.set(center.x, center.y, center.z + dist);
    else if (presetView === "right") activeCam.position.set(center.x + dist, center.y, center.z);
    else if (presetView === "left") activeCam.position.set(center.x - dist, center.y, center.z);
    else activeCam.position.set(center.x + dist * 0.78, center.y + dist * 0.58, center.z + dist * 0.88);

    if (activeCam === orthoCam) {
      const a = renderer.domElement.clientWidth / Math.max(1, renderer.domElement.clientHeight);
      const frust = maxDim * 1.5;
      orthoCam.left = (-frust * a) / 2;
      orthoCam.right = (frust * a) / 2;
      orthoCam.top = frust / 2;
      orthoCam.bottom = -frust / 2;
      orthoCam.updateProjectionMatrix();
    }
    orbit.target.copy(center);
    orbit.update();
  }

  function setProjection(kind) {
    const target = orbit.target.clone();
    const pos = activeCam.position.clone();
    activeCam = kind === "ortho" ? orthoCam : perspCam;
    activeCam.position.copy(pos);
    orbit.object = activeCam;
    orbit.target.copy(target);
    orbit.update();
    transform.camera = activeCam;
    fitView();
  }

  function setExplode(factor) {
    explodeFactor = Math.max(0, Math.min(1, Number(factor || 0)));
    const box = new THREE.Box3();
    for (const p of baseCenters.values()) box.expandByPoint(p);
    const center = box.isEmpty() ? new THREE.Vector3() : box.getCenter(new THREE.Vector3());
    for (const m of meshes) {
      const base = baseCenters.get(m.userData.id);
      if (!base) continue;
      const dir = base.clone().sub(center);
      m.position.copy(base).addScaledVector(dir, explodeFactor * 0.75);
    }
  }

  function clearMeasure() {
    measureStart = null;
    while (measureGroup.children.length) {
      const c = measureGroup.children[0];
      measureGroup.remove(c);
      if (c.geometry) c.geometry.dispose();
      if (c.material) c.material.dispose();
    }
    if (onMeasure) onMeasure(null);
  }

  function emitChange() {
    if (!onChange) return;
    const { rows, metrics } = computeCutlistAndMetrics();
    onChange({
      parts: meshes.map(getPartInfo),
      selected: selectedMesh ? getPartInfo(selectedMesh) : null,
      cutlist: rows,
      metrics,
    });
  }

  // Raycasting for Part Selection & 3D Measurement
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let downXY = null;
  renderer.domElement.addEventListener("pointerdown", (e) => { downXY = [e.clientX, e.clientY]; });
  renderer.domElement.addEventListener("pointerup", (e) => {
    if (!downXY || Math.hypot(e.clientX - downXY[0], e.clientY - downXY[1]) > 5) return;
    const rect = renderer.domElement.getBoundingClientRect();
    pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    raycaster.setFromCamera(pointer, activeCam);
    const hits = raycaster.intersectObjects(meshes.filter((m) => m.visible), false);
    if (!hits.length) return;
    const hit = hits[0];
    if (measureMode) {
      if (!measureStart) {
        clearMeasure();
        measureStart = hit.point.clone();
        const dot = new THREE.Mesh(new THREE.SphereGeometry(24, 16, 16), new THREE.MeshBasicMaterial({ color: 0xe11d48 }));
        dot.position.copy(measureStart);
        measureGroup.add(dot);
        if (onMeasure) onMeasure({ status: "pick_second" });
      } else {
        const end = hit.point.clone();
        const dot = new THREE.Mesh(new THREE.SphereGeometry(24, 16, 16), new THREE.MeshBasicMaterial({ color: 0xe11d48 }));
        dot.position.copy(end);
        measureGroup.add(dot);
        const lineGeom = new THREE.BufferGeometry().setFromPoints([measureStart, end]);
        measureGroup.add(new THREE.Line(lineGeom, new THREE.LineBasicMaterial({ color: 0xe11d48, linewidth: 2 })));
        const dist = measureStart.distanceTo(end);
        const dx = Math.abs(end.x - measureStart.x), dy = Math.abs(end.y - measureStart.y), dz = Math.abs(end.z - measureStart.z);
        if (onMeasure) onMeasure({ status: "done", mm: Math.round(dist), dx: Math.round(dx), dy: Math.round(dy), dz: Math.round(dz) });
        measureStart = null;
      }
      return;
    }
    selectById(hit.object.userData.id);
  });

  // Resize & Render Loop
  const onResize = () => {
    const w = Math.max(200, container.clientWidth);
    const h = Math.max(200, container.clientHeight);
    perspCam.aspect = w / h;
    perspCam.updateProjectionMatrix();
    renderer.setSize(w, h);
  };
  window.addEventListener("resize", onResize);
  const resizeObserver = typeof ResizeObserver !== "undefined" ? new ResizeObserver(onResize) : null;
  if (resizeObserver) resizeObserver.observe(container);

  let raf = 0;
  const tick = () => {
    raf = requestAnimationFrame(tick);
    orbit.update();
    renderer.render(scene, activeCam);
  };
  tick();

  // Instant Browser Importers (.DXF, .OBJ, .STL, .GLB, .GLTF) + Server Mesh Importer (.STEP/.DWG/.IGES/.FCStd)
  async function importFile(file, { unitScale = 1.0, extrudeMm = 40.0 } = {}) {
    const name = file.name || "model";
    const ext = name.split(".").pop().toLowerCase();
    const added = [];

    if (ext === "dxf") {
      const txt = await file.text();
      const parsed = parseDXF(txt, { unitScale, extrudeMm });
      if (!parsed.parts.length) throw new Error("No supported DXF geometry (LINE/LWPOLYLINE/CIRCLE/3DFACE) found.");
      for (const p of parsed.parts) {
        added.push(addPartMesh(p, p.geometry));
      }
      pushUndo();
      fitView();
      if (added[0]) selectById(added[0].userData.id);
      emitChange();
      return { format: "DXF", count: added.length, layers: parsed.layerCount, entities: parsed.entityCount };
    }

    if (ext === "stl") {
      const buf = await file.arrayBuffer();
      const geom = new STLLoader().parse(buf);
      geom.scale(unitScale, unitScale, unitScale);
      geom.computeVertexNormals();
      geom.center();
      geom.computeBoundingBox();
      const h = geom.boundingBox ? (geom.boundingBox.max.y - geom.boundingBox.min.y) : 100;
      const m = addPartMesh({ name: name.replace(/\.stl$/i, ""), role: "Imported AutoCAD Drawing", material_code: "MAT-MDF-18", pos: { x: 0, y: h / 2, z: 0 } }, geom);
      added.push(m);
      pushUndo(); fitView(); selectById(m.userData.id); emitChange();
      return { format: "STL", count: 1 };
    }

    if (ext === "obj") {
      const txt = await file.text();
      const group = new OBJLoader().parse(txt);
      let idx = 0;
      group.traverse((obj) => {
        if (obj.isMesh && obj.geometry) {
          const g = obj.geometry.clone();
          g.scale(unitScale, unitScale, unitScale);
          g.computeVertexNormals();
          idx += 1;
          added.push(addPartMesh({ name: obj.name || `${name.replace(/\.obj$/i, "")} #${idx}`, role: "Imported AutoCAD Drawing", material_code: "MAT-OAK-40" }, g));
        }
      });
      if (!added.length) throw new Error("No 3D meshes found inside OBJ file.");
      pushUndo(); fitView(); selectById(added[0].userData.id); emitChange();
      return { format: "OBJ", count: added.length };
    }

    if (ext === "glb" || ext === "gltf") {
      const buf = await file.arrayBuffer();
      const gltf = await new Promise((resolve, reject) => new GLTFLoader().parse(buf, "", resolve, reject));
      let idx = 0;
      gltf.scene.updateMatrixWorld(true);
      gltf.scene.traverse((obj) => {
        if (obj.isMesh && obj.geometry) {
          const g = obj.geometry.clone();
          g.applyMatrix4(obj.matrixWorld);
          g.scale(unitScale, unitScale, unitScale);
          idx += 1;
          added.push(addPartMesh({ name: obj.name || `${name.replace(/\.(glb|gltf)$/i, "")} #${idx}`, role: "Imported AutoCAD Drawing", material_code: "MAT-OAK-40" }, g));
        }
      });
      if (!added.length) throw new Error("No 3D meshes found inside GLTF/GLB file.");
      pushUndo(); fitView(); selectById(added[0].userData.id); emitChange();
      return { format: ext.toUpperCase(), count: added.length };
    }

    if (["step", "stp", "iges", "igs", "dwg", "fcstd"].includes(ext)) {
      const buf = await file.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = "";
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      const b64 = btoa(bin);
      const resp = await frappe.call({
        method: "sahaab.api.cad_studio.proxy_cad_engine_import",
        type: "POST",
        args: { file_name: name, file_b64: b64 },
      });
      const data = resp.message || {};
      const meshParts = data.parts || [];
      for (let i = 0; i < meshParts.length; i++) {
        const mp = meshParts[i];
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", new THREE.Float32BufferAttribute((mp.vertices || []).flat(), 3));
        if (mp.triangles && mp.triangles.length) g.setIndex(mp.triangles.flat());
        g.scale(unitScale, unitScale, unitScale);
        g.computeVertexNormals();
        added.push(addPartMesh({ name: mp.name || `${name} Solid ${i + 1}`, role: "Imported AutoCAD Drawing", material_code: "MAT-STEEL-BLK" }, g));
      }
      if (!added.length) throw new Error("CAD Engine returned zero solids for this file.");
      pushUndo(); fitView(); selectById(added[0].userData.id); emitChange();
      return { format: ext.toUpperCase(), count: added.length };
    }

    throw new Error(`Unsupported CAD extension .${ext}. Supported: .DXF, .DWG, .STEP, .IGES, .FCStd, .OBJ, .STL, .GLB, .GLTF`);
  }

  async function exportModel(format = "glb") {
    const triggerDownload = (blob, filename) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = filename;
      document.body.appendChild(a); a.click();
      document.body.removeChild(a); URL.revokeObjectURL(url);
    };
    if (format === "dxf") {
      const dxf = exportSceneToDXF(meshes);
      triggerDownload(new Blob([dxf], { type: "application/dxf" }), "sahaab-design.dxf");
      return;
    }
    if (format === "stl") {
      const out = new STLExporter().parse(assemblyRoot, { binary: true });
      triggerDownload(new Blob([out], { type: "application/octet-stream" }), "sahaab-design.stl");
      return;
    }
    if (format === "obj") {
      const out = new OBJExporter().parse(assemblyRoot);
      triggerDownload(new Blob([out], { type: "text/plain" }), "sahaab-design.obj");
      return;
    }
    const glb = await new Promise((resolve, reject) =>
      new GLTFExporter().parse(assemblyRoot, resolve, reject, { binary: true })
    );
    triggerDownload(new Blob([glb], { type: "model/gltf-binary" }), "sahaab-design.glb");
  }

  return {
    loadParametric,
    loadSceneSnapshot,
    importFile,
    exportModel,
    selectById,
    fitView,
    setProjection,
    setShading(mode) { shadingMode = mode; refreshMaterials(); },
    setTransformMode(mode) { transform.setMode(mode); },
    setSnap(mm) {
      snapMm = Number(mm || 0);
      transform.setTranslationSnap(snapMm > 0 ? snapMm : null);
      transform.setRotationSnap(snapMm > 0 ? THREE.MathUtils.degToRad(15) : null);
    },
    setExplode,
    setMeasureMode(on) { measureMode = Boolean(on); if (!measureMode) clearMeasure(); },
    clearMeasure,
    checkCollisions,
    updateSelected(patch) {
      if (!selectedMesh) return;
      if (patch.name !== undefined) selectedMesh.userData.name = String(patch.name);
      if (patch.role !== undefined) selectedMesh.userData.role = String(patch.role);
      if (patch.material_code !== undefined) { selectedMesh.userData.material_code = String(patch.material_code); refreshMaterials(); }
      if (patch.visible !== undefined) selectedMesh.visible = Boolean(patch.visible);
      if (patch.locked !== undefined) {
        selectedMesh.userData.locked = Boolean(patch.locked);
        if (selectedMesh.userData.locked) transform.detach(); else transform.attach(selectedMesh);
      }
      if (patch.pos) selectedMesh.position.set(Number(patch.pos.x), Number(patch.pos.y), Number(patch.pos.z));
      if (patch.rot) {
        selectedMesh.rotation.set(
          THREE.MathUtils.degToRad(Number(patch.rot.x)),
          THREE.MathUtils.degToRad(Number(patch.rot.y)),
          THREE.MathUtils.degToRad(Number(patch.rot.z))
        );
      }
      if (patch.scale) selectedMesh.scale.set(Number(patch.scale.x || 1), Number(patch.scale.y || 1), Number(patch.scale.z || 1));
      baseCenters.set(selectedMesh.userData.id, selectedMesh.position.clone());
      pushUndo();
      emitChange();
    },
    duplicateSelected() {
      if (!selectedMesh) return;
      const g = selectedMesh.geometry.clone();
      const copy = addPartMesh({
        name: `${selectedMesh.userData.name} Copy`,
        role: selectedMesh.userData.role,
        material_code: selectedMesh.userData.material_code,
        pos: { x: selectedMesh.position.x + 150, y: selectedMesh.position.y, z: selectedMesh.position.z + 150 },
        rot: {
          x: THREE.MathUtils.radToDeg(selectedMesh.rotation.x),
          y: THREE.MathUtils.radToDeg(selectedMesh.rotation.y),
          z: THREE.MathUtils.radToDeg(selectedMesh.rotation.z),
        },
        scale: { x: selectedMesh.scale.x, y: selectedMesh.scale.y, z: selectedMesh.scale.z },
      }, g);
      pushUndo();
      selectById(copy.userData.id);
      emitChange();
    },
    addPrimitive(kind = "box") {
      const m = addPartMesh(
        kind === "cylinder"
          ? makeCylPart("Custom Column / Post", "Architectural Element", "MAT-STEEL-BLK", 60, 1200, 0, 600, 0)
          : makeBoxPart("Custom Millwork Panel", "Cabinet Module", "MAT-OAK-40", 900, 40, 450, 0, 400, 0)
      );
      pushUndo();
      selectById(m.userData.id);
      emitChange();
    },
    deleteSelected() {
      if (!selectedMesh) return;
      const idx = meshes.indexOf(selectedMesh);
      transform.detach();
      assemblyRoot.remove(selectedMesh);
      if (selectedMesh.geometry) selectedMesh.geometry.dispose();
      if (selectedMesh.material) selectedMesh.material.dispose();
      if (idx >= 0) meshes.splice(idx, 1);
      selectedMesh = null;
      pushUndo();
      emitChange();
    },
    undo() {
      if (undoStack.length <= 1) return;
      redoStack.push(undoStack.pop());
      loadSceneSnapshot(JSON.parse(undoStack[undoStack.length - 1]));
    },
    redo() {
      if (!redoStack.length) return;
      const next = redoStack.pop();
      undoStack.push(next);
      loadSceneSnapshot(JSON.parse(next));
    },
    getSnapshot: snapshotState,
    getCutlistAndMetrics: computeCutlistAndMetrics,
    captureThumbnail() {
      transform.visible = false;
      renderer.render(scene, activeCam);
      const url = renderer.domElement.toDataURL("image/jpeg", 0.72);
      transform.visible = true;
      return url;
    },
    dispose() {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
      if (resizeObserver) resizeObserver.disconnect();
      clearParts();
      renderer.dispose();
    },
  };
}

window.SahaabCADStudio = {
  createViewport,
  parseDXF,
  generateParametricParts,
  DEFAULT_MATERIALS,
};
