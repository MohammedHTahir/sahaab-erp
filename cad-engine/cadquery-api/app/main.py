"""Sahaab CAD worker: deterministic millimetre-based preview assemblies and CAD inspection.
This is geometry generation, not structural engineering or code compliance.
"""
from __future__ import annotations
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
import math
import cadquery as cq
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Body
from fastapi.middleware.cors import CORSMiddleware
import os
from fastapi.responses import Response
from pydantic import BaseModel, Field

app = FastAPI(title="Sahaab CAD Service", version="1.0.0")
origins=[x.strip() for x in os.getenv("CAD_ALLOWED_ORIGINS", "http://localhost:3000").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["GET","POST"], allow_headers=["Content-Type","Authorization"])

class StairRequest(BaseModel):
    family: Literal["Individual steel supports", "Side-supported"]
    floor_to_floor_height: float = Field(gt=0)
    horizontal_run: float = Field(gt=0)
    width: float = Field(gt=0)
    risers: int = Field(ge=2, le=100)
    goings: int = Field(ge=1, le=100)
    tread_depth: float = Field(gt=0)
    tread_thickness: float = Field(gt=0)
    support_width: float = Field(default=80, gt=0)
    support_thickness: float = Field(default=12, gt=0)
    glass_position: Literal["Both sides", "Left side", "Right side", "No glass"] = "No glass"
    glass_height: float = Field(default=1000, gt=0)
    glass_thickness: float = Field(default=17.52, gt=0)
    include_landing: bool = False

@app.get('/health')
def health():
    return {"status":"ok","engine":"CadQuery/OpenCascade","units":"mm","version":"1.0.0"}

@app.post('/v1/staircase/step')
def generate_step(req: StairRequest):
    rise=req.floor_to_floor_height/req.risers
    going=req.horizontal_run/req.goings
    if not 100 <= rise <= 250:
        raise HTTPException(422, f"Riser height {rise:.2f} mm is outside the configured preliminary geometry range (100-250 mm).")
    if going <= 0: raise HTTPException(422,"Calculated going must be positive")
    assembly=cq.Assembly(name="Sahaab-Staircase")
    timber=cq.Color(0.48,0.31,0.20); steel=cq.Color(0.22,0.27,0.26); glass=cq.Color(0.72,0.84,0.84,0.38)
    # Each going receives a separate timber tread; riser and going counts remain independent.
    for i in range(req.goings):
        x=i*going; z=(i+1)*rise
        tread=cq.Workplane("XY").box(req.tread_depth,req.width,req.tread_thickness).translate((x+req.tread_depth/2,0,z-req.tread_thickness/2))
        assembly.add(tread,name=f"Timber-Tread-{i+1:02d}",color=timber)
        if req.family=="Individual steel supports":
            # Generic support envelope only. Use approved catalogue geometry for real fabrication.
            h=max(70,rise*.72)
            support=cq.Workplane("XY").box(req.support_width,req.support_thickness,h).translate((x+req.tread_depth*.35,0,z-req.tread_thickness-h/2))
            assembly.add(support,name=f"Steel-Support-{i+1:02d}",color=steel)
    if req.family=="Side-supported":
        length=math.hypot(req.horizontal_run,req.floor_to_floor_height)
        angle=math.degrees(math.atan2(req.floor_to_floor_height,req.horizontal_run))
        for side,y in (("Left",-req.width/2+req.support_thickness/2),("Right",req.width/2-req.support_thickness/2)):
            beam=cq.Workplane("XY").box(length,req.support_thickness,req.support_width).rotate((0,0,0),(0,1,0),-angle).translate((req.horizontal_run/2,y,req.floor_to_floor_height/2))
            assembly.add(beam,name=f"{side}-Side-Stringer-Envelope",color=steel)
    # Glass is represented as sloped continuous side panels at configured height.
    if req.glass_position!="No glass":
        length=math.hypot(req.horizontal_run,req.floor_to_floor_height)
        angle=math.degrees(math.atan2(req.floor_to_floor_height,req.horizontal_run))
        sides=[]
        if req.glass_position in ("Both sides","Left side"): sides.append(("Left",-req.width/2+req.glass_thickness/2))
        if req.glass_position in ("Both sides","Right side"): sides.append(("Right",req.width/2-req.glass_thickness/2))
        for name,y in sides:
            panel=cq.Workplane("XY").box(length,req.glass_thickness,req.glass_height).rotate((0,0,0),(0,1,0),-angle).translate((req.horizontal_run/2,y,req.floor_to_floor_height/2+req.glass_height/2))
            assembly.add(panel,name=f"{name}-Glass-Panel-Envelope",color=glass)
    with TemporaryDirectory() as td:
        out=Path(td)/"sahaab-staircase.step"
        assembly.save(str(out),exportType="STEP")
        payload=out.read_bytes()
    return Response(content=payload,media_type="application/step",headers={"Content-Disposition":'attachment; filename="sahaab-staircase.step"'})

class ComponentPlacement(BaseModel):
    file_name: str
    name: str = "Imported component"
    x: float = 0
    y: float = 0
    z: float = 0
    rx: float = 0
    ry: float = 0
    rz: float = 0
    scale: float = Field(default=1, gt=0, le=100)
    applied_connection: dict | None = None

class AssemblyManifest(BaseModel):
    staircase: StairRequest
    components: list[ComponentPlacement] = Field(default_factory=list, max_length=30)

@app.post('/v1/assembly/compose')
async def compose_assembly(manifest: str = Form(...), files: list[UploadFile] = File(...)):
    """Compose the native staircase envelope model with imported STEP/IGES components.
    Placement values are millimetres and Euler rotations are degrees. Imported source geometry
    is preserved as solids, but source-unit conversion must be confirmed by the operator.
    """
    try:
        spec = AssemblyManifest.model_validate_json(manifest)
    except Exception as exc:
        raise HTTPException(422, f"Invalid assembly manifest: {str(exc)[:200]}")
    if len(spec.components) != len(files):
        raise HTTPException(422, "Each component placement must match one uploaded CAD file.")
    req = spec.staircase
    rise = req.floor_to_floor_height / req.risers
    going = req.horizontal_run / req.goings
    if not 100 <= rise <= 250:
        raise HTTPException(422, f"Riser height {rise:.2f} mm is outside the configured preliminary geometry range (100-250 mm).")
    assembly = cq.Assembly(name="Sahaab-Hybrid-Staircase-Assembly")
    timber=cq.Color(0.48,0.31,0.20); steel=cq.Color(0.22,0.27,0.26); glass=cq.Color(0.72,0.84,0.84,0.38)
    for i in range(req.goings):
        x=i*going; z=(i+1)*rise
        tread=cq.Workplane("XY").box(req.tread_depth,req.width,req.tread_thickness).translate((x+req.tread_depth/2,0,z-req.tread_thickness/2))
        assembly.add(tread,name=f"Generated-Timber-Tread-{i+1:02d}",color=timber)
        if req.family=="Individual steel supports":
            h=max(70,rise*.72)
            support=cq.Workplane("XY").box(req.support_width,req.support_thickness,h).translate((x+req.tread_depth*.35,0,z-req.tread_thickness-h/2))
            assembly.add(support,name=f"Generated-Support-Envelope-{i+1:02d}",color=steel)
    if req.family=="Side-supported":
        length=math.hypot(req.horizontal_run,req.floor_to_floor_height); angle=math.degrees(math.atan2(req.floor_to_floor_height,req.horizontal_run))
        for side,y in (("Left",-req.width/2+req.support_thickness/2),("Right",req.width/2-req.support_thickness/2)):
            beam=cq.Workplane("XY").box(length,req.support_thickness,req.support_width).rotate((0,0,0),(0,1,0),-angle).translate((req.horizontal_run/2,y,req.floor_to_floor_height/2))
            assembly.add(beam,name=f"Generated-{side}-Stringer-Envelope",color=steel)
    if req.glass_position!="No glass":
        length=math.hypot(req.horizontal_run,req.floor_to_floor_height); angle=math.degrees(math.atan2(req.floor_to_floor_height,req.horizontal_run))
        sides=[]
        if req.glass_position in ("Both sides","Left side"): sides.append(("Left",-req.width/2+req.glass_thickness/2))
        if req.glass_position in ("Both sides","Right side"): sides.append(("Right",req.width/2-req.glass_thickness/2))
        for side,y in sides:
            panel=cq.Workplane("XY").box(length,req.glass_thickness,req.glass_height).rotate((0,0,0),(0,1,0),-angle).translate((req.horizontal_run/2,y,req.floor_to_floor_height/2+req.glass_height/2))
            assembly.add(panel,name=f"Generated-{side}-Glass-Envelope",color=glass)
    # The generated stair geometry remains explicitly an envelope model until catalog-native profiles are configured.
    with TemporaryDirectory() as td:
        # Pair uploads by manifest order, not filename: different vendors often name
        # unrelated components "part.step", and repeated instances may share a filename.
        for idx, (placement, uploaded) in enumerate(zip(spec.components, files)):
            if uploaded is None:
                raise HTTPException(422, f"Missing uploaded component: {placement.file_name}")
            suffix=Path(uploaded.filename or placement.file_name).suffix.lower()
            if suffix not in (".step", ".stp", ".iges", ".igs"):
                raise HTTPException(415, f"{uploaded.filename}: only STEP/STP and IGES/IGS can be placed as solid geometry.")
            raw=await uploaded.read()
            if not raw:
                raise HTTPException(400, f"{uploaded.filename}: empty CAD file.")
            source=Path(td)/f"component-{idx}{suffix}"; source.write_bytes(raw)
            try:
                imported=cq.importers.importStep(str(source)) if suffix in (".step", ".stp") else cq.importers.importIGES(str(source))
                shape=imported.val()
                if abs(placement.scale-1)>1e-9:
                    shape=shape.scale(placement.scale)
                shape=shape.rotate((0,0,0),(1,0,0),placement.rx).rotate((0,0,0),(0,1,0),placement.ry).rotate((0,0,0),(0,0,1),placement.rz)
                shape=shape.translate((placement.x,placement.y,placement.z))
                assembly.add(shape,name=f"Imported-{idx+1:02d}-{placement.name}",color=cq.Color(0.48,0.53,0.55))
            except Exception as exc:
                raise HTTPException(422, f"Could not place {uploaded.filename}: {str(exc)[:200]}")
        out=Path(td)/"sahaab-hybrid-assembly.step"
        assembly.save(str(out),exportType="STEP")
        payload=out.read_bytes()
    return Response(content=payload,media_type="application/step",headers={"Content-Disposition":'attachment; filename="sahaab-hybrid-assembly.step"'})

@app.post('/v1/assets/mesh')
async def mesh_asset(file: UploadFile=File(...), linear_deflection: float = Form(0.5), angular_deflection: float = Form(0.15)):
    """Tessellate imported STEP/IGES solids for interactive browser preview; source CAD is not modified."""
    suffix=Path(file.filename or "asset.step").suffix.lower()
    if suffix not in (".step", ".stp", ".iges", ".igs"):
        raise HTTPException(415,"Mesh preview currently supports STEP/STP and IGES/IGS only.")
    if not (0.05 <= linear_deflection <= 5 and 0.01 <= angular_deflection <= 0.5):
        raise HTTPException(422,"Tessellation tolerances are outside the permitted preview range.")
    raw=await file.read()
    if not raw: raise HTTPException(400,"Uploaded CAD file is empty.")
    with TemporaryDirectory() as td:
        path=Path(td)/("source"+suffix); path.write_bytes(raw)
        try:
            imported=cq.importers.importStep(str(path)) if suffix in (".step", ".stp") else cq.importers.importIGES(str(path))
            shape=imported.val(); solids=shape.Solids() or [shape]
            parts=[]; total_triangles=0
            for index, solid in enumerate(solids[:100]):
                vertices, faces=solid.tessellate(linear_deflection, angular_deflection)
                if not vertices or not faces: continue
                total_triangles += len(faces)
                if total_triangles > 250000:
                    raise HTTPException(413,"Model is too detailed for browser preview. Import a simplified display representation.")
                bb=solid.BoundingBox()
                parts.append({"name":f"Solid {index+1}","vertices":[[round(v.x,5),round(v.y,5),round(v.z,5)] for v in vertices],"triangles":[list(face) for face in faces],"bounding_box":{"x":round(bb.xlen,4),"y":round(bb.ylen,4),"z":round(bb.zlen,4)}})
            if not parts: raise HTTPException(422,"No tessellatable solid bodies were found in this CAD file.")
            return {"file_name":file.filename,"format":suffix[1:].upper(),"units_note":"Mesh coordinates retain source CAD units. Confirm source units before interpreting dimensions.","solid_count":len(parts),"triangle_count":total_triangles,"linear_deflection":linear_deflection,"angular_deflection":angular_deflection,"parts":parts}
        except HTTPException: raise
        except Exception as exc:
            raise HTTPException(422,f"Could not tessellate CAD file: {str(exc)[:240]}")

@app.post('/v1/assets/inspect')
async def inspect_asset(file: UploadFile=File(...)):
    """Read STEP/STP or IGES/IGS and return model bounding box in source units (normally mm)."""
    suffix=Path(file.filename or "asset.step").suffix.lower()
    if suffix not in (".step",".stp",".iges",".igs"):
        raise HTTPException(415,"Inspection currently supports STEP/STP and IGES/IGS only.")
    raw=await file.read()
    if not raw: raise HTTPException(400,"Uploaded CAD file is empty.")
    with TemporaryDirectory() as td:
        path=Path(td)/("source"+suffix); path.write_bytes(raw)
        try:
            shape=cq.importers.importStep(str(path)) if suffix in (".step",".stp") else cq.importers.importIGES(str(path))
            solid=shape.val(); bb=solid.BoundingBox()
            return {"file_name":file.filename,"format":suffix[1:].upper(),"units_note":"Bounding box reported in source model units; verify imported CAD units before placement.","bounding_box":{"x":round(bb.xlen,4),"y":round(bb.ylen,4),"z":round(bb.zlen,4)},"volume":round(solid.Volume(),4),"faces":len(solid.Faces()),"edges":len(solid.Edges()),"solids":len(solid.Solids()),"geometry_status":"parsed","placement_note":"Bounding box and volume are reported in source model units. Confirm units and coordinate origin before assembly placement."}
        except Exception as exc:
            raise HTTPException(422,f"Could not parse CAD file: {str(exc)[:240]}")

class AnalysisManifest(BaseModel):
    staircase: StairRequest
    components: list[ComponentPlacement] = Field(default_factory=list, max_length=30)


def _staircase_envelopes(req: StairRequest):
    """Return named, simplified solids in the shared Sahaab millimetre coordinate system."""
    rise = req.floor_to_floor_height / req.risers
    going = req.horizontal_run / req.goings
    if not 100 <= rise <= 250:
        raise HTTPException(422, f"Riser height {rise:.2f} mm is outside the configured preliminary geometry range (100-250 mm).")
    solids = []
    for i in range(req.goings):
        x = i * going
        z = (i + 1) * rise
        tread = cq.Workplane("XY").box(req.tread_depth, req.width, req.tread_thickness).translate((x + req.tread_depth / 2, 0, z - req.tread_thickness / 2)).val()
        solids.append((f"Timber tread {i+1:02d}", tread, "Timber tread", 1))
        if req.family == "Individual steel supports":
            h = max(70, rise * .72)
            support = cq.Workplane("XY").box(req.support_width, req.support_thickness, h).translate((x + req.tread_depth * .35, 0, z - req.tread_thickness - h / 2)).val()
            solids.append((f"Steel support envelope {i+1:02d}", support, "Steel support envelope", 1))
    if req.family == "Side-supported":
        length = math.hypot(req.horizontal_run, req.floor_to_floor_height)
        angle = math.degrees(math.atan2(req.floor_to_floor_height, req.horizontal_run))
        for side, y in (("Left", -req.width / 2 + req.support_thickness / 2), ("Right", req.width / 2 - req.support_thickness / 2)):
            beam = cq.Workplane("XY").box(length, req.support_thickness, req.support_width).rotate((0,0,0),(0,1,0),-angle).translate((req.horizontal_run/2,y,req.floor_to_floor_height/2)).val()
            solids.append((f"{side} stringer envelope", beam, "Stringer envelope", 1))
    return solids


def _placed_imported_shape(path: Path, suffix: str, placement: ComponentPlacement):
    imported = cq.importers.importStep(str(path)) if suffix in (".step", ".stp") else cq.importers.importIGES(str(path))
    shape = imported.val()
    if abs(placement.scale - 1) > 1e-9:
        shape = shape.scale(placement.scale)
    shape = shape.rotate((0,0,0),(1,0,0),placement.rx).rotate((0,0,0),(0,1,0),placement.ry).rotate((0,0,0),(0,0,1),placement.rz)
    return shape.translate((placement.x, placement.y, placement.z))


@app.post('/v1/assembly/analyze')
async def analyze_assembly(manifest: str = Form(...), files: list[UploadFile] = File(...)):
    """Return a preliminary geometric interference report and component BOM.
    Intersections are flags for review, not proof of a bad fit; intentional contacts,
    clearances, fasteners and engineering suitability are not inferred.
    """
    try:
        spec = AnalysisManifest.model_validate_json(manifest)
    except Exception as exc:
        raise HTTPException(422, f"Invalid assembly manifest: {str(exc)[:200]}")
    if len(spec.components) != len(files):
        raise HTTPException(422, "Each component placement must match one uploaded CAD file.")
    if not files:
        raise HTTPException(422, "Select at least one imported CAD component to analyze.")
    native = _staircase_envelopes(spec.staircase)
    imported_shapes = []
    bom = [{"item": name, "category": category, "quantity": qty, "source": "generated envelope"} for name, _, category, qty in native]
    with TemporaryDirectory() as td:
        for idx, (placement, upload) in enumerate(zip(spec.components, files)):
            suffix = Path(upload.filename or placement.file_name).suffix.lower()
            if suffix not in (".step", ".stp", ".iges", ".igs"):
                raise HTTPException(415, f"{upload.filename}: analysis supports STEP/STP and IGES/IGS only.")
            raw = await upload.read()
            if not raw:
                raise HTTPException(400, f"{upload.filename}: empty CAD file.")
            source = Path(td) / f"analysis-{idx}{suffix}"
            source.write_bytes(raw)
            try:
                shape = _placed_imported_shape(source, suffix, placement)
                bb = shape.BoundingBox()
                imported_shapes.append((placement.name, shape, bb))
                bom.append({"item": placement.name, "category": "Imported CAD component", "quantity": 1, "source": upload.filename, "bounding_box_mm_assumed": {"x": round(bb.xlen, 3), "y": round(bb.ylen, 3), "z": round(bb.zlen, 3)}})
            except Exception as exc:
                raise HTTPException(422, f"Could not analyze {upload.filename}: {str(exc)[:200]}")
        findings = []
        # Compare imported components against native envelopes and one another.
        for name, shape, bb in imported_shapes:
            for native_name, native_shape, category, _ in native:
                nb = native_shape.BoundingBox()
                aabb_overlap = not (bb.xmax < nb.xmin or bb.xmin > nb.xmax or bb.ymax < nb.ymin or bb.ymin > nb.ymax or bb.zmax < nb.zmin or bb.zmin > nb.zmax)
                if aabb_overlap:
                    try:
                        volume = abs(shape.intersect(native_shape).Volume())
                    except Exception:
                        volume = 0
                    if volume > 1.0:
                        findings.append({"severity":"review", "type":"solid_intersection", "component":name, "other":native_name, "intersection_volume_mm3":round(volume,3), "message":"Imported solid intersects a generated envelope. Confirm whether this is an intended connection or a clash."})
            for other_name, other_shape, ob in imported_shapes:
                if other_name <= name:
                    continue
                aabb_overlap = not (bb.xmax < ob.xmin or bb.xmin > ob.xmax or bb.ymax < ob.ymin or bb.ymin > ob.ymax or bb.zmax < ob.zmin or bb.zmin > ob.zmax)
                if aabb_overlap:
                    try:
                        volume = abs(shape.intersect(other_shape).Volume())
                    except Exception:
                        volume = 0
                    if volume > 1.0:
                        findings.append({"severity":"review", "type":"component_intersection", "component":name, "other":other_name, "intersection_volume_mm3":round(volume,3), "message":"Imported components intersect. Check assembly positioning and intended contact."})
    return {
        "analysis_type":"preliminary solid-intersection screening",
        "units":"mm (source CAD units are assumed to be mm after operator confirmation)",
        "component_count":len(bom),
        "findings_count":len(findings),
        "findings":findings,
        "bill_of_materials":bom,
        "limitations":[
            "Generated staircase members are simplified envelope solids, not fabrication-ready profiles.",
            "Intersection screening does not detect all clearance, fit, fastener, tolerance or assembly-sequence issues.",
            "An intersection may be an intentional connection and must be reviewed by a qualified designer.",
            "This report is not structural analysis, code compliance or manufacturing approval."
        ]
    }


# Milestone 8: configurable native component geometry. These are geometric templates,
# not engineered or certified staircase details. All dimensions are millimetres.
from zipfile import ZipFile, ZIP_DEFLATED
import io, csv, json

class ComponentGeometryRequest(BaseModel):
    component_type: Literal["tread_support_bracket", "side_stringer_plate", "glass_panel_set"]
    name: str = Field(default="Sahaab component", min_length=1, max_length=80)
    # Shared dimensions
    width: float = Field(default=100, gt=0, le=3000)
    height: float = Field(default=160, gt=0, le=3000)
    thickness: float = Field(default=10, gt=0, le=100)
    # Plate hole pattern
    hole_diameter: float = Field(default=11, gt=0, le=50)
    hole_edge_offset: float = Field(default=25, gt=0, le=500)
    hole_spacing: float = Field(default=70, gt=0, le=1000)
    holes_per_row: int = Field(default=2, ge=1, le=12)
    rows: int = Field(default=2, ge=1, le=8)
    # Bracket / tread interface
    return_length: float = Field(default=120, gt=0, le=1000)
    # Glass segmentation
    panel_count: int = Field(default=4, ge=1, le=30)
    panel_length: float = Field(default=900, gt=0, le=3000)
    panel_height: float = Field(default=1000, gt=0, le=2000)
    glass_thickness: float = Field(default=17.52, gt=0, le=50)
    gap: float = Field(default=8, ge=0, le=100)
    clamp_width: float = Field(default=45, gt=0, le=200)
    clamp_depth: float = Field(default=35, gt=0, le=200)

def _plate_with_holes(width: float, height: float, thickness: float, diameter: float, edge: float, spacing: float, per_row: int, rows: int):
    # Plate lies in XY; holes are through thickness along Z.
    if edge * 2 + diameter > min(width, height):
        raise HTTPException(422, "Hole edge offset leaves insufficient plate material.")
    if per_row > 1 and edge*2 + diameter + (per_row-1)*spacing > width:
        raise HTTPException(422, "Hole spacing pattern exceeds plate width.")
    if rows > 1 and edge*2 + diameter + (rows-1)*spacing > height:
        raise HTTPException(422, "Hole spacing pattern exceeds plate height.")
    plate = cq.Workplane("XY").box(width, height, thickness)
    xs=[-((per_row-1)*spacing)/2 + i*spacing for i in range(per_row)]
    ys=[-((rows-1)*spacing)/2 + j*spacing for j in range(rows)]
    pts=[(x,y) for x in xs for y in ys]
    return plate.faces(">Z").workplane().pushPoints(pts).hole(diameter), len(pts)

@app.post('/v1/components/generate')
def generate_component_package(req: ComponentGeometryRequest):
    """Generate configurable native STEP part(s), assembly and BOM package.
    Templates are generic geometry and require company-specific engineering approval.
    """
    parts=[]; bom=[]; colors=[]
    if req.component_type == "tread_support_bracket":
        base, nbase = _plate_with_holes(req.width, req.return_length, req.thickness, req.hole_diameter, req.hole_edge_offset, req.hole_spacing, req.holes_per_row, req.rows)
        # Upright plate is a separate part; rotate to vertical and join at rear edge.
        upright, nupright = _plate_with_holes(req.width, req.height, req.thickness, req.hole_diameter, req.hole_edge_offset, req.hole_spacing, req.holes_per_row, req.rows)
        upright=upright.rotate((0,0,0),(1,0,0),90).translate((0, req.return_length/2-req.thickness/2, req.height/2+req.thickness/2))
        base=base.translate((0,0,req.thickness/2))
        parts=[("base_plate",base,"Steel plate"),("upright_plate",upright,"Steel plate")]
        bom=[{"item":"Base plate","quantity":1,"material":"Specify steel grade","holes":nbase},{"item":"Upright plate","quantity":1,"material":"Specify steel grade","holes":nupright}]
    elif req.component_type == "side_stringer_plate":
        plate, count = _plate_with_holes(req.width, req.height, req.thickness, req.hole_diameter, req.hole_edge_offset, req.hole_spacing, req.holes_per_row, req.rows)
        parts=[("stringer_plate",plate,"Steel plate")]
        bom=[{"item":"Stringer plate","quantity":1,"material":"Specify steel grade","holes":count}]
    else:
        if req.panel_count * req.panel_length + (req.panel_count-1)*req.gap > 30000:
            raise HTTPException(422,"Glass panel set exceeds the 30,000 mm template limit.")
        for i in range(req.panel_count):
            panel=cq.Workplane("XY").box(req.panel_length,req.glass_thickness,req.panel_height).translate((i*(req.panel_length+req.gap)+req.panel_length/2,0,req.panel_height/2))
            parts.append((f"glass_panel_{i+1:02d}",panel,"Glass panel"))
            bom.append({"item":f"Glass panel {i+1:02d}","quantity":1,"material":"Specify glass build-up and specification","thickness_mm":req.glass_thickness})
            # Generic clamp blocks at two ends; real drilling/edge distances must come from glass supplier detail.
            for end, x in (("start", i*(req.panel_length+req.gap)+req.clamp_width/2),("end", (i+1)*(req.panel_length+req.gap)-req.clamp_width/2)):
                clamp=cq.Workplane("XY").box(req.clamp_width,req.clamp_depth,req.clamp_width).translate((x,req.glass_thickness/2+req.clamp_depth/2,req.panel_height*0.35))
                parts.append((f"panel_{i+1:02d}_clamp_{end}",clamp,"Glass fixing envelope"))
                bom.append({"item":f"Panel {i+1:02d} {end} clamp","quantity":1,"material":"Specify fixing material"})
    assembly=cq.Assembly(name=f"Sahaab-{req.component_type}")
    for part_name, shape, category in parts:
        assembly.add(shape,name=part_name,color=cq.Color(0.28,0.32,0.33) if "Glass" not in category else cq.Color(0.72,0.84,0.84,0.4))
    with TemporaryDirectory() as td:
        root=Path(td); assembly_path=root/"assembly.step"; assembly.save(str(assembly_path),exportType="STEP")
        for part_name, shape, category in parts:
            cq.exporters.export(shape,str(root/f"{part_name}.step"),exportType="STEP")
        # Stable local coordinate datums and named mating interfaces make templates reusable.
        interfaces = []
        if req.component_type == "tread_support_bracket":
            interfaces = [
                {"name":"tread_mount_face","kind":"planar","origin_mm":[0,0,req.thickness],"normal":[0,0,1],"purpose":"Reference face only; confirm actual tread connection detail"},
                {"name":"support_fixing_pattern","kind":"hole_pattern","origin_mm":[0,0,0],"axis":[0,0,1],"hole_diameter_mm":req.hole_diameter,"rows":req.rows,"holes_per_row":req.holes_per_row,"spacing_mm":req.hole_spacing}
            ]
        elif req.component_type == "side_stringer_plate":
            interfaces = [{"name":"stringer_reference_face","kind":"planar","origin_mm":[0,0,req.thickness/2],"normal":[0,0,1]}, {"name":"stringer_fixing_pattern","kind":"hole_pattern","origin_mm":[0,0,0],"axis":[0,0,1],"hole_diameter_mm":req.hole_diameter,"rows":req.rows,"holes_per_row":req.holes_per_row,"spacing_mm":req.hole_spacing}]
        else:
            interfaces = [{"name":"panel_bottom_edge","kind":"edge_reference","origin_mm":[0,0,0],"purpose":"Panel placement datum; clamp suitability not inferred"}]
        # DXF is a 2D nominal profile aid. It is not a bend/fabrication drawing.
        try:
            import ezdxf
            dxf = ezdxf.new("R2010")
            msp = dxf.modelspace()
            if req.component_type in ("tread_support_bracket", "side_stringer_plate"):
                w = req.width; h = req.return_length if req.component_type == "tread_support_bracket" else req.height
                msp.add_lwpolyline([(0,0),(w,0),(w,h),(0,h)], close=True, dxfattribs={"layer":"PROFILE"})
                for ix in range(req.holes_per_row):
                    for iy in range(req.rows):
                        x = w/2 - ((req.holes_per_row-1)*req.hole_spacing)/2 + ix*req.hole_spacing
                        y = h/2 - ((req.rows-1)*req.hole_spacing)/2 + iy*req.hole_spacing
                        msp.add_circle((x,y), req.hole_diameter/2, dxfattribs={"layer":"HOLES"})
            else:
                for i in range(req.panel_count):
                    x=i*(req.panel_length+req.gap)
                    msp.add_lwpolyline([(x,0),(x+req.panel_length,0),(x+req.panel_length,req.panel_height),(x,req.panel_height)], close=True, dxfattribs={"layer":"GLASS_OUTLINE"})
            dxf_path=root/"nominal_profile.dxf"
            dxf.saveas(dxf_path)
            dxf_status="generated"
        except Exception as exc:
            dxf_status=f"not_generated: {str(exc)[:160]}"
        (root/"component_manifest.json").write_text(json.dumps({"name":req.name,"component_type":req.component_type,"units":"mm","coordinate_system":{"origin":"part bounding-box centre for plate templates; lower-left panel datum for glass set","axes":"X=width/length, Y=height/return, Z=thickness/depth"},"dimensions":req.model_dump(),"datums_and_interfaces":interfaces,"part_count":len(parts),"dxf_status":dxf_status,"limitations":["Generic configurable geometry only; not a certified design.","Interfaces are named geometric datums, not verified mating constraints.","DXF contains nominal 2D outlines and holes only; no bend allowances, dimensions, weld symbols or fabrication notes.","No weld details, material grades, fastener specifications or structural checks are inferred.","Glass panel edgework, holes, tempering/lamination and fixing suitability require supplier-approved engineering details."]},indent=2))
        with (root/"bom.csv").open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=sorted({k for row in bom for k in row.keys()})); writer.writeheader(); writer.writerows(bom)
        archive=io.BytesIO()
        with ZipFile(archive,"w",ZIP_DEFLATED) as z:
            for fpath in root.iterdir(): z.write(fpath,fpath.name)
    archive.seek(0)
    return Response(content=archive.getvalue(),media_type="application/zip",headers={"Content-Disposition":'attachment; filename="sahaab-component-package.zip"'})


# Milestone 9: company-owned component template metadata, datums and mating interface checks.
class MatingInterface(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["planar", "axis", "hole_pattern", "edge_reference"]
    origin_mm: list[float] = Field(min_length=3, max_length=3)
    normal: list[float] | None = None
    axis: list[float] | None = None
    tolerance_mm: float = Field(default=0.5, ge=0, le=10)

class CompanyTemplateDefinition(BaseModel):
    template_key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    display_name: str = Field(min_length=1, max_length=120)
    component_type: Literal["tread_support_bracket", "side_stringer_plate", "glass_panel_set"]
    revision: int = Field(ge=1)
    units: Literal["mm"] = "mm"
    catalog_product_id: str | None = None
    datums: list[MatingInterface] = Field(default_factory=list, max_length=30)
    parameters: dict = Field(default_factory=dict)
    approval_status: Literal["draft", "under_review", "approved", "retired"] = "draft"

@app.post('/v1/templates/validate')
def validate_company_template(template: CompanyTemplateDefinition):
    """Validate template metadata shape; does not write to the tenant database."""
    names=[d.name for d in template.datums]
    if len(names) != len(set(names)):
        raise HTTPException(422, "Datum/interface names must be unique within a template revision.")
    for datum in template.datums:
        vector=datum.normal or datum.axis
        if vector is not None and len(vector)==3 and math.sqrt(sum(v*v for v in vector)) < 1e-9:
            raise HTTPException(422, f"Datum {datum.name} has a zero direction vector.")
    return {"valid":True,"template_key":template.template_key,"revision":template.revision,"units":"mm","datum_count":len(template.datums),"approval_status":template.approval_status,"note":"Metadata validated only. No geometric mating, structural suitability or engineering approval is implied."}

@app.post('/v1/interfaces/check')
def check_interface_pair(payload: dict):
    """Basic datum proximity/orientation check for two explicitly supplied interfaces."""
    try:
        a=MatingInterface.model_validate(payload.get("a",{})); b=MatingInterface.model_validate(payload.get("b",{}))
    except Exception as exc:
        raise HTTPException(422, f"Invalid interface pair: {str(exc)[:180]}")
    distance=math.sqrt(sum((a.origin_mm[i]-b.origin_mm[i])**2 for i in range(3)))
    va=a.normal or a.axis; vb=b.normal or b.axis
    alignment=None
    if va and vb:
        na=math.sqrt(sum(v*v for v in va)); nb=math.sqrt(sum(v*v for v in vb))
        alignment=abs(sum(va[i]*vb[i] for i in range(3))/(na*nb)) if na and nb else None
    tolerance=max(a.tolerance_mm,b.tolerance_mm)
    return {"origin_distance_mm":round(distance,4),"within_origin_tolerance":distance<=tolerance,"absolute_direction_alignment":round(alignment,5) if alignment is not None else None,"direction_parallel":(alignment>=0.999 if alignment is not None else None),"tolerance_mm":tolerance,"limitations":["Checks datum origin proximity and optional parallel direction only.","Does not solve rotations, offsets, clearances, fastener engagement or full mating constraints.","Must be reviewed by a CAD designer; not an engineering approval."]}

# Milestone 10: deterministic, translation-based assembly constraint solver.
class AssemblyDatum(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    origin_mm: list[float] = Field(min_length=3, max_length=3)
    axis: list[float] | None = None
    normal: list[float] | None = None

class ConstraintComponent(BaseModel):
    component_id: str = Field(min_length=1, max_length=80)
    name: str = Field(default="Component", max_length=120)
    position_mm: list[float] = Field(default_factory=lambda: [0,0,0], min_length=3, max_length=3)
    rotation_deg: list[float] = Field(default_factory=lambda: [0,0,0], min_length=3, max_length=3)
    datums: list[AssemblyDatum] = Field(default_factory=list, max_length=50)
    fixed: bool = False

class AssemblyConstraint(BaseModel):
    constraint_id: str = Field(min_length=1, max_length=80)
    kind: Literal["coincident", "offset", "axis_parallel", "normal_opposed"]
    component_a: str
    datum_a: str
    component_b: str
    datum_b: str
    offset_mm: float = 0
    tolerance_mm: float = Field(default=0.5, ge=0, le=10)

class AssemblySolveRequest(BaseModel):
    units: Literal["mm"] = "mm"
    components: list[ConstraintComponent] = Field(min_length=1, max_length=100)
    constraints: list[AssemblyConstraint] = Field(default_factory=list, max_length=300)


def _rotate_xyz(point, degrees):
    x,y,z=point; rx,ry,rz=[math.radians(v) for v in degrees]
    # Extrinsic X, then Y, then Z rotations, matching the documented placement convention.
    y,z=y*math.cos(rx)-z*math.sin(rx), y*math.sin(rx)+z*math.cos(rx)
    x,z=x*math.cos(ry)+z*math.sin(ry), -x*math.sin(ry)+z*math.cos(ry)
    x,y=x*math.cos(rz)-y*math.sin(rz), x*math.sin(rz)+y*math.cos(rz)
    return [x,y,z]

def _unit(v):
    if v is None: return None
    n=math.sqrt(sum(x*x for x in v))
    return [x/n for x in v] if n>1e-12 else None

def _world_datum(component, datum):
    p=_rotate_xyz(datum.origin_mm, component["rotation_deg"])
    return [p[i]+component["position_mm"][i] for i in range(3)]

@app.post('/v1/assembly/solve')
def solve_assembly_constraints(req: AssemblySolveRequest):
    """Solve simple datum constraints by translating non-fixed components.
    Rotations are retained; angular constraints are diagnosed, never silently solved.
    """
    components={c.component_id:c.model_dump() for c in req.components}
    if len(components)!=len(req.components):
        raise HTTPException(422,"Component IDs must be unique.")
    for c in components.values():
        names=[d["name"] for d in c["datums"]]
        if len(names)!=len(set(names)): raise HTTPException(422,f"Duplicate datum names on {c['component_id']}.")
    seen=set(); reports=[]
    for constraint in req.constraints:
        if constraint.constraint_id in seen: raise HTTPException(422,"Constraint IDs must be unique.")
        seen.add(constraint.constraint_id)
        a=components.get(constraint.component_a); b=components.get(constraint.component_b)
        if not a or not b: raise HTTPException(422,f"Constraint {constraint.constraint_id} references an unknown component.")
        da=next((d for d in a["datums"] if d["name"]==constraint.datum_a),None)
        db=next((d for d in b["datums"] if d["name"]==constraint.datum_b),None)
        if not da or not db: raise HTTPException(422,f"Constraint {constraint.constraint_id} references an unknown datum.")
        pa=_world_datum(a,da); pb=_world_datum(b,db)
        direction_a=_unit(da.get("axis") or da.get("normal")); direction_b=_unit(db.get("axis") or db.get("normal"))
        if constraint.kind in ("coincident","offset"):
            if b["fixed"] and not a["fixed"]:
                delta=[pb[i]-pa[i] for i in range(3)]
                if constraint.kind=="offset" and direction_b:
                    delta=[delta[i]+direction_b[i]*constraint.offset_mm for i in range(3)]
                a["position_mm"]=[a["position_mm"][i]+delta[i] for i in range(3)]
            elif a["fixed"] and not b["fixed"]:
                delta=[pa[i]-pb[i] for i in range(3)]
                if constraint.kind=="offset" and direction_b:
                    delta=[delta[i]-direction_b[i]*constraint.offset_mm for i in range(3)]
                b["position_mm"]=[b["position_mm"][i]+delta[i] for i in range(3)]
            elif not a["fixed"] and not b["fixed"]:
                delta=[pa[i]-pb[i] for i in range(3)]
                if constraint.kind=="offset" and direction_b:
                    delta=[delta[i]-direction_b[i]*constraint.offset_mm for i in range(3)]
                b["position_mm"]=[b["position_mm"][i]+delta[i] for i in range(3)]
        pa=_world_datum(a,da); pb=_world_datum(b,db)
        delta=[pb[i]-pa[i] for i in range(3)]
        distance=math.sqrt(sum(x*x for x in delta))
        direction_alignment=None
        if direction_a and direction_b:
            direction_alignment=sum(direction_a[i]*direction_b[i] for i in range(3))
            if constraint.kind in ("axis_parallel","normal_opposed"):
                direction_alignment=abs(direction_alignment) if constraint.kind=="axis_parallel" else -direction_alignment
        positional_ok=True
        if constraint.kind=="coincident": positional_ok=distance<=constraint.tolerance_mm
        elif constraint.kind=="offset":
            expected=abs(constraint.offset_mm)
            positional_ok=abs(distance-expected)<=constraint.tolerance_mm
        angular_ok=True
        if constraint.kind in ("axis_parallel","normal_opposed"):
            angular_ok=direction_alignment is not None and direction_alignment>=0.999
        reports.append({"constraint_id":constraint.constraint_id,"kind":constraint.kind,"component_a":constraint.component_a,"component_b":constraint.component_b,"datum_distance_mm":round(distance,4),"direction_alignment":round(direction_alignment,6) if direction_alignment is not None else None,"position_satisfied":positional_ok,"orientation_satisfied":angular_ok,"satisfied":positional_ok and angular_ok,"tolerance_mm":constraint.tolerance_mm})
    return {"units":"mm","solver":"translation-only-datum-solver-v1","components":[{"component_id":c["component_id"],"name":c["name"],"position_mm":[round(x,5) for x in c["position_mm"]],"rotation_deg":c["rotation_deg"],"fixed":c["fixed"]} for c in components.values()],"constraints":reports,"all_satisfied":all(r["satisfied"] for r in reports),"limitations":["Only translations are solved; component rotations are not automatically adjusted.","Constraints are processed sequentially; complex cyclic constraint networks require a full nonlinear solver.","Axis/normal constraints are checked but not solved.","No fastener engagement, contact mechanics, clearance, structural capacity or code compliance is evaluated.","Results are geometric placement suggestions and require CAD review before manufacturing."]}


# Milestone 11: deterministic staircase component placement schedule.
class StairLayoutRequest(StairRequest):
    support_component_name: str = "Company support component"
    tread_component_name: str = "Company tread component"
    stringer_component_name: str = "Company stringer component"
    glass_component_name: str = "Company glass panel"
    glass_panel_gap: float = Field(default=20, ge=0, le=100)
    support_inset_from_tread_edge: float = Field(default=45, ge=0, le=300)
    include_left_and_right_supports: bool = False

@app.post('/v1/staircase/layout')
def generate_staircase_layout(req: StairLayoutRequest):
    """Return a deterministic placement proposal in mm for a staircase assembly.
    This schedules component instances; it does not infer catalog geometry or certify fit.
    Local component datum convention: origin at component insertion datum, axes X=run,
    Y=stair width, Z=vertical. Component-specific datum transforms must be supplied
    from approved company CAD templates before using these transforms for manufacture.
    """
    rise=req.floor_to_floor_height/req.risers
    going=req.horizontal_run/req.goings
    if not 100 <= rise <= 250:
        raise HTTPException(422, f"Riser height {rise:.2f} mm is outside the configured preliminary geometry range (100-250 mm).")
    if req.tread_depth < going * 0.5:
        raise HTTPException(422, "Tread depth is less than half the calculated going; review the input dimensions.")
    instances=[]; index=0
    def add(kind, name, x, y, z, rotation_y=0, metadata=None):
        nonlocal index
        index+=1
        instances.append({"instance_id":f"I-{index:03d}","component_role":kind,"component_name":name,
            "quantity":1,"transform":{"translation_mm":[round(x,3),round(y,3),round(z,3)],
            "rotation_deg":[0,round(rotation_y,3),0]},"metadata":metadata or {}})
    # One separate tread instance per going.
    for i in range(req.goings):
        x=i*going
        z=(i+1)*rise-req.tread_thickness/2
        add("tread",req.tread_component_name,x+req.tread_depth/2,0,z,metadata={"step_index":i+1,"nominal_dimensions_mm":[req.tread_depth,req.width,req.tread_thickness]})
        if req.family=="Individual steel supports":
            offsets=[0]
            if req.include_left_and_right_supports: offsets=[-req.width/2+req.support_inset_from_tread_edge,req.width/2-req.support_inset_from_tread_edge]
            for j,y in enumerate(offsets):
                add("individual_support",req.support_component_name,x+req.tread_depth*0.35,y,z-rise*0.36,metadata={"step_index":i+1,"support_index":j+1,"catalog_geometry_required":True})
    if req.family=="Side-supported":
        angle=math.degrees(math.atan2(req.floor_to_floor_height,req.horizontal_run))
        length=math.hypot(req.horizontal_run,req.floor_to_floor_height)
        for side,y in (("left",-req.width/2),("right",req.width/2)):
            add("side_stringer",req.stringer_component_name,req.horizontal_run/2,y,req.floor_to_floor_height/2,-angle,metadata={"side":side,"nominal_length_mm":round(length,3),"catalog_geometry_required":True})
    glass_sides=[]
    if req.glass_position in ("Both sides","Left side"): glass_sides.append(("left",-req.width/2))
    if req.glass_position in ("Both sides","Right side"): glass_sides.append(("right",req.width/2))
    glass_panel_width = None
    if glass_sides:
        # Each panel spans one stair pitch along the slope, less the specified
        # clear gap. Never substitute a fabricated 1 mm width when the geometry
        # cannot accommodate the requested gap.
        stair_pitch = math.hypot(going, rise)
        glass_panel_width = stair_pitch - req.glass_panel_gap
        if glass_panel_width <= 0:
            raise HTTPException(422, f"Glass panel gap ({req.glass_panel_gap:.1f} mm) must be smaller than the stair pitch ({stair_pitch:.1f} mm).")
        angle=math.degrees(math.atan2(req.floor_to_floor_height,req.horizontal_run))
        for side,y in glass_sides:
            for i in range(req.goings):
                x=(i+0.5)*going
                z=(i+0.5)*rise+req.glass_height/2
                add("glass_panel",req.glass_component_name,x,y,z,-angle,metadata={"side":side,"panel_index":i+1,"nominal_panel_width_mm":round(glass_panel_width,3),"glass_thickness_mm":req.glass_thickness,"glass_height_mm":req.glass_height,"clear_gap_mm":req.glass_panel_gap,"dimension_status":"nominal_requires_supplier_and_datum_review","supplier_detail_required":True})
    bom={}
    for item in instances:
        key=(item["component_role"],item["component_name"])
        bom.setdefault(key,0); bom[key]+=1
    return {"units":"mm","layout_version":"staircase-placement-proposal-v1",
        "staircase":{"family":req.family,"floor_to_floor_height":req.floor_to_floor_height,"horizontal_run":req.horizontal_run,"width":req.width,"risers":req.risers,"goings":req.goings,"calculated_riser_mm":round(rise,3),"calculated_going_mm":round(going,3)},
        "instances":instances,"instance_count":len(instances),
        "bill_of_materials":[{"component_role":k[0],"component_name":k[1],"quantity":v} for k,v in bom.items()],
        "placement_validation":{"status":"nominal_proposal_requires_review","glass_panel_width_mm":round(glass_panel_width,3) if glass_panel_width is not None else None,"glass_panel_gap_mm":req.glass_panel_gap if glass_sides else None,"checks":[{"name":"positive_component_dimensions","passed":True},{"name":"glass_panel_width_positive","passed":glass_panel_width is None or glass_panel_width>0},{"name":"catalog_geometry_and_insertion_datums","passed":False,"reason":"Approved company CAD geometry and insertion datums are not inferred by this layout endpoint."},{"name":"engineering_and_code_review","passed":False,"reason":"Structural, glass-safety and local-code review are outside this placement proposal."}]},
        "limitations":["This is a deterministic placement proposal, not an automatically mated CAD assembly.","Catalog component geometry and insertion datums are not inferred; map each role to approved company CAD templates.","Support and glass positions are nominal layout references; actual brackets, holes, clamps, edge distances and fixings require approved component-specific datums.","Glass panel widths are nominal stair-pitch dimensions less the configured clear gap; supplier sizing, edge treatment, support spacing and fixing details must be confirmed.","No collision, clearance, structural capacity, glass safety, building-code or manufacturing-tolerance approval is provided.","Review the generated coordinates in CAD and obtain qualified engineering approval before manufacture."]}

# Milestone 12: packaged hybrid assembly build from actual imported CAD solids.
class HybridAssemblyComponent(BaseModel):
    file_name: str
    name: str = "Imported catalog component"
    component_role: str = "catalog_component"
    x: float = 0
    y: float = 0
    z: float = 0
    rx: float = 0
    ry: float = 0
    rz: float = 0
    scale: float = Field(default=1, gt=0, le=100)
    source_unit_to_mm: float = Field(default=1, gt=0, le=1000)
    applied_connection: dict | None = None

class HybridAssemblyBuildManifest(BaseModel):
    staircase: StairRequest
    include_native_envelopes: bool = True
    components: list[HybridAssemblyComponent] = Field(default_factory=list, max_length=50)
    project_name: str = "Sahaab staircase"
    configuration_revision: str | None = None

@app.post('/v1/assembly/build-package')
async def build_hybrid_assembly_package(manifest: str = Form(...), files: list[UploadFile] = File(default=[])):
    """Build a ZIP with a STEP assembly, component-level STEP files, BOM CSV and manifest.

    Imported STEP/IGES geometry is retained as solids and transformed with an explicit
    source_unit_to_mm factor. Native staircase members remain simplified envelopes.
    This is a geometry packaging tool, not an engineering or fabrication approval.
    """
    import csv, io, json, zipfile
    try:
        spec = HybridAssemblyBuildManifest.model_validate_json(manifest)
    except Exception as exc:
        raise HTTPException(422, f"Invalid build manifest: {str(exc)[:200]}")
    if len(spec.components) != len(files):
        raise HTTPException(422, "Each imported component must match exactly one uploaded STEP/IGES file.")
    if not spec.include_native_envelopes and not spec.components:
        raise HTTPException(422, "Select native staircase envelopes or at least one imported CAD component.")
    req = spec.staircase
    rise = req.floor_to_floor_height / req.risers
    if not 100 <= rise <= 250:
        raise HTTPException(422, f"Riser height {rise:.2f} mm is outside the configured preliminary geometry range (100-250 mm).")
    assembly = cq.Assembly(name="Sahaab-Hybrid-Assembly")
    bom_rows = []
    package_manifest = {
        "product": "Sahaab Hybrid CAD Assembly", "units": "mm",
        "project_name": spec.project_name,
        "configuration_revision": spec.configuration_revision,
        "staircase": spec.staircase.model_dump(),
        "native_geometry_kind": "simplified_envelope" if spec.include_native_envelopes else "not_included",
        "imported_components": [],
        "limitations": [
            "Native tread/support/stringer geometry is simplified envelope geometry, not approved manufacturing geometry.",
            "Imported source geometry is retained but relies on the operator-confirmed source_unit_to_mm value and supplied placement transform.",
            "No automatic datum mating, fastener engagement, tolerance stack, structural analysis or code compliance is performed.",
            "Review the STEP assembly in a CAD application and obtain qualified engineering approval before manufacture."
        ]
    }
    component_exports = []
    with TemporaryDirectory() as td:
        temp = Path(td)
        if spec.include_native_envelopes:
            for idx, (name, shape, category, quantity) in enumerate(_staircase_envelopes(req), start=1):
                safe = f"native_{idx:03d}_{category.lower().replace(' ', '_')}.step"
                part_path = temp / safe
                cq.exporters.export(shape, str(part_path), exportType="STEP")
                assembly.add(shape, name=name)
                component_exports.append((safe, part_path.read_bytes()))
                bb = shape.BoundingBox()
                bom_rows.append({"item": name, "category": category, "quantity": quantity, "source": "native simplified envelope", "x_mm": round(bb.xlen, 3), "y_mm": round(bb.ylen, 3), "z_mm": round(bb.zlen, 3)})
        for idx, (component, upload) in enumerate(zip(spec.components, files), start=1):
            suffix = Path(upload.filename or component.file_name).suffix.lower()
            if suffix not in (".step", ".stp", ".iges", ".igs"):
                raise HTTPException(415, f"{upload.filename}: assembly build supports STEP/STP and IGES/IGS only.")
            raw = await upload.read()
            if not raw:
                raise HTTPException(400, f"{upload.filename}: empty CAD file.")
            source = temp / f"source_{idx:03d}{suffix}"
            source.write_bytes(raw)
            try:
                imported = cq.importers.importStep(str(source)) if suffix in (".step", ".stp") else cq.importers.importIGES(str(source))
                shape = imported.val()
                # Scale source coordinates into millimetres before the user transform.
                if abs(component.source_unit_to_mm - 1) > 1e-9:
                    shape = shape.scale(component.source_unit_to_mm)
                if abs(component.scale - 1) > 1e-9:
                    shape = shape.scale(component.scale)
                shape = shape.rotate((0,0,0),(1,0,0),component.rx).rotate((0,0,0),(0,1,0),component.ry).rotate((0,0,0),(0,0,1),component.rz)
                shape = shape.translate((component.x, component.y, component.z))
                bb = shape.BoundingBox()
                safe = f"imported_{idx:03d}_{Path(component.file_name).stem[:36]}.step"
                part_path = temp / safe
                cq.exporters.export(shape, str(part_path), exportType="STEP")
                assembly.add(shape, name=component.name)
                component_exports.append((safe, part_path.read_bytes()))
                bom_rows.append({"item": component.name, "category": component.component_role, "quantity": 1, "source": upload.filename, "x_mm": round(bb.xlen, 3), "y_mm": round(bb.ylen, 3), "z_mm": round(bb.zlen, 3)})
                package_manifest["imported_components"].append({
                    "name": component.name, "role": component.component_role, "source_file": upload.filename,
                    "source_unit_to_mm": component.source_unit_to_mm, "scale": component.scale,
                    "translation_mm": [component.x, component.y, component.z],
                    "rotation_deg_xyz": [component.rx, component.ry, component.rz],
                    "applied_connection": component.applied_connection,
                    "bounding_box_mm": {"x": round(bb.xlen,3), "y": round(bb.ylen,3), "z": round(bb.zlen,3)}
                })
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(422, f"Could not import/build {upload.filename}: {str(exc)[:220]}")
        assembly_path = temp / "sahaab_hybrid_assembly.step"
        assembly.save(str(assembly_path), exportType="STEP")
        csv_buffer = io.StringIO()
        writer = csv.DictWriter(csv_buffer, fieldnames=["item", "category", "quantity", "source", "x_mm", "y_mm", "z_mm"])
        writer.writeheader(); writer.writerows(bom_rows)
        package_manifest["component_count"] = len(bom_rows)
        package_manifest["bill_of_materials"] = bom_rows
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(assembly_path, "assembly/sahaab_hybrid_assembly.step")
            for name, payload in component_exports:
                archive.writestr(f"components/{name}", payload)
            archive.writestr("bom.csv", csv_buffer.getvalue())
            archive.writestr("assembly_manifest.json", json.dumps(package_manifest, indent=2))
        payload = zip_buffer.getvalue()
    return Response(content=payload, media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="sahaab-hybrid-cad-package.zip"'})

# Milestone 13: full rigid-body datum mating (six degrees of freedom).
class MateDatum(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    origin_mm: list[float] = Field(min_length=3, max_length=3)
    x_axis: list[float] = Field(min_length=3, max_length=3)
    normal: list[float] = Field(min_length=3, max_length=3)

class MateComponent(BaseModel):
    component_id: str = Field(min_length=1, max_length=80)
    name: str = "Component"
    position_mm: list[float] = Field(default_factory=lambda: [0,0,0], min_length=3, max_length=3)
    rotation_deg_xyz: list[float] = Field(default_factory=lambda: [0,0,0], min_length=3, max_length=3)
    datums: list[MateDatum] = Field(default_factory=list, max_length=50)
    fixed: bool = False

class MateConstraint(BaseModel):
    constraint_id: str = Field(min_length=1, max_length=80)
    component_a: str
    datum_a: str
    component_b: str
    datum_b: str
    kind: Literal["flush", "opposed", "offset"] = "opposed"
    offset_mm: float = 0
    tolerance_mm: float = Field(default=0.25, ge=0, le=10)

class MateSolveRequest(BaseModel):
    units: Literal["mm"] = "mm"
    components: list[MateComponent] = Field(min_length=1, max_length=100)
    constraints: list[MateConstraint] = Field(min_length=1, max_length=300)


def _m_ident(): return [[1.0,0.0,0.0],[0.0,1.0,0.0],[0.0,0.0,1.0]]
def _m_mul(a,b): return [[sum(a[i][k]*b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
def _m_t(a): return [[a[j][i] for j in range(3)] for i in range(3)]
def _m_vec(a,v): return [sum(a[i][j]*v[j] for j in range(3)) for i in range(3)]
def _v_add(a,b): return [a[i]+b[i] for i in range(3)]
def _v_sub(a,b): return [a[i]-b[i] for i in range(3)]
def _v_scale(a,s): return [x*s for x in a]
def _v_dot(a,b): return sum(a[i]*b[i] for i in range(3))
def _v_cross(a,b): return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def _v_unit(a):
    n=math.sqrt(_v_dot(a,a))
    if n < 1e-9: raise HTTPException(422,"Datum frame axes must be non-zero vectors.")
    return _v_scale(a,1/n)
def _rot_xyz_matrix(degrees):
    x,y,z=[math.radians(v) for v in degrees]
    rx=[[1,0,0],[0,math.cos(x),-math.sin(x)],[0,math.sin(x),math.cos(x)]]
    ry=[[math.cos(y),0,math.sin(y)],[0,1,0],[-math.sin(y),0,math.cos(y)]]
    rz=[[math.cos(z),-math.sin(z),0],[math.sin(z),math.cos(z),0],[0,0,1]]
    return _m_mul(rz,_m_mul(ry,rx))
def _matrix_to_euler_xyz(r):
    sy=max(-1.0,min(1.0,-r[2][0])); y=math.asin(sy)
    if abs(math.cos(y))>1e-7:
        x=math.atan2(r[2][1],r[2][2]); z=math.atan2(r[1][0],r[0][0])
    else:
        x=math.atan2(-r[1][2],r[1][1]); z=0.0
    return [math.degrees(x),math.degrees(y),math.degrees(z)]
def _datum_frame(datum):
    x=_v_unit(datum.x_axis); z=_v_unit(datum.normal)
    # Orthogonalise x against z to avoid accumulating imperfect template vectors.
    x=_v_unit(_v_sub(x,_v_scale(z,_v_dot(x,z))))
    y=_v_unit(_v_cross(z,x))
    return [[x[0],y[0],z[0]],[x[1],y[1],z[1]],[x[2],y[2],z[2]]]
def _world_datum_frame(component,datum):
    rotation=_rot_xyz_matrix(component["rotation_deg_xyz"])
    local=_datum_frame(datum)
    world_rotation=_m_mul(rotation,local)
    world_origin=_v_add(component["position_mm"],_m_vec(rotation,datum.origin_mm))
    return world_origin,world_rotation

def _apply_datum_mate(moving, moving_datum, anchor, anchor_datum, kind, offset):
    source_origin,source_frame=_world_datum_frame(moving,moving_datum)
    target_origin,target_frame=_world_datum_frame(anchor,anchor_datum)
    target_x=[target_frame[i][0] for i in range(3)]
    target_z=[target_frame[i][2] for i in range(3)]
    if kind=="opposed": target_z=_v_scale(target_z,-1)
    target_y=_v_unit(_v_cross(target_z,target_x))
    target_x=_v_unit(_v_cross(target_y,target_z))
    target_frame=[[target_x[0],target_y[0],target_z[0]],[target_x[1],target_y[1],target_z[1]],[target_x[2],target_y[2],target_z[2]]]
    current_rotation=_rot_xyz_matrix(moving["rotation_deg_xyz"])
    delta=_m_mul(target_frame,_m_t(source_frame))
    new_rotation=_m_mul(delta,current_rotation)
    desired_origin=_v_add(target_origin,_v_scale([target_frame[i][2] for i in range(3)],offset))
    new_position=_v_sub(desired_origin,_m_vec(new_rotation,moving_datum.origin_mm))
    moving["rotation_deg_xyz"]=_matrix_to_euler_xyz(new_rotation)
    moving["position_mm"]=new_position
    final_origin,final_frame=_world_datum_frame(moving,moving_datum)
    residual=math.sqrt(_v_dot(_v_sub(final_origin,desired_origin),_v_sub(final_origin,desired_origin)))
    normal_dot=_v_dot([final_frame[i][2] for i in range(3)],[target_frame[i][2] for i in range(3)])
    return residual,normal_dot

@app.post('/v1/assembly/solve-mates')
def solve_rigid_body_mates(req: MateSolveRequest):
    """Solve sequential datum mates by rigid transforms (3 translations + 3 rotations).

    One component in each mate pair must be fixed or treated as the anchor. If neither
    is fixed, component A is the anchor and B moves. This is a deterministic tree-like
    solver, not a general nonlinear/cyclic mechanical constraint solver.
    """
    comps={c.component_id:c.model_dump() for c in req.components}
    if len(comps)!=len(req.components): raise HTTPException(422,"Component IDs must be unique.")
    datum_maps={}
    for cid,c in comps.items():
        names=[d["name"] for d in c["datums"]]
        if len(names)!=len(set(names)): raise HTTPException(422,f"Duplicate datum names on {cid}.")
        datum_maps[cid]={d["name"]:MateDatum.model_validate(d) for d in c["datums"]}
    seen=set(); reports=[]
    for con in req.constraints:
        if con.constraint_id in seen: raise HTTPException(422,"Constraint IDs must be unique.")
        seen.add(con.constraint_id)
        a=comps.get(con.component_a); b=comps.get(con.component_b)
        if a is None or b is None: raise HTTPException(422,f"Unknown component in {con.constraint_id}.")
        da=datum_maps[con.component_a].get(con.datum_a); db=datum_maps[con.component_b].get(con.datum_b)
        if da is None or db is None: raise HTTPException(422,f"Unknown datum in {con.constraint_id}.")
        if a["fixed"] and b["fixed"]:
            # Fixed pairs are measured, never moved.
            pa,fa=_world_datum_frame(a,da); pb,fb=_world_datum_frame(b,db)
            distance=math.sqrt(_v_dot(_v_sub(pb,pa),_v_sub(pb,pa)))
            dot=_v_dot([fa[i][2] for i in range(3)],[fb[i][2] for i in range(3)])
            expected_dot=1 if con.kind=="flush" else -1
            reports.append({"constraint_id":con.constraint_id,"satisfied":distance<=con.tolerance_mm and abs(dot-expected_dot)<=0.002,"origin_error_mm":round(distance,5),"normal_dot":round(dot,6),"moved_component":None,"fixed_pair":True})
            continue
        if b["fixed"]:
            moving,md,anchor,ad=a,da,b,db
        else:
            moving,md,anchor,ad=b,db,a,da
        residual,normal_dot=_apply_datum_mate(moving,md,anchor,ad,con.kind,con.offset_mm)
        expected_dot=1 if con.kind=="flush" else -1
        angular_error=abs(normal_dot-expected_dot)
        reports.append({"constraint_id":con.constraint_id,"kind":con.kind,"moved_component":moving["component_id"],"origin_error_mm":round(residual,5),"normal_dot":round(normal_dot,6),"position_satisfied":residual<=con.tolerance_mm,"orientation_satisfied":angular_error<=0.002,"satisfied":residual<=con.tolerance_mm and angular_error<=0.002,"tolerance_mm":con.tolerance_mm})
    return {"units":"mm","solver":"rigid-datum-mating-v1","degrees_of_freedom_solved":6,"components":[{"component_id":c["component_id"],"name":c["name"],"position_mm":[round(v,6) for v in c["position_mm"]],"rotation_deg_xyz":[round(v,6) for v in c["rotation_deg_xyz"]],"fixed":c["fixed"]} for c in comps.values()],"constraints":reports,"all_satisfied":all(r["satisfied"] for r in reports),"limitations":["Sequential rigid-body datum alignment; not a general nonlinear solver for cyclic or over-constrained mechanisms.","Datum coordinate frames must be authored correctly in each approved component template.","A geometric mate does not prove fastener engagement, contact strength, tolerance stack, structural capacity or code compliance.","Review results in a CAD application and obtain qualified engineering approval before manufacture."]}

@app.post('/v1/assembly/validate-geometry')
async def validate_assembly_geometry(manifest: str = Form(...), files: list[UploadFile] = File(...)):
    """Compare imported solid B-reps pairwise using exact OpenCascade common-volume and distance.

    Reports volumetric intersections and minimum separation for uploaded solids only.
    It does not classify intentional contact or infer engineering clearances.
    """
    import json
    try: entries=json.loads(manifest)
    except Exception as exc: raise HTTPException(422,f"Invalid geometry manifest: {str(exc)[:160]}")
    if not isinstance(entries,list) or len(entries)!=len(files) or not entries:
        raise HTTPException(422,"Manifest must be a non-empty list with one transform entry per uploaded CAD file.")
    shapes=[]
    with TemporaryDirectory() as td:
        for idx,(entry,upload) in enumerate(zip(entries,files)):
            suffix=Path(upload.filename or "").suffix.lower()
            if suffix not in (".step",".stp",".iges",".igs"): raise HTTPException(415,"Only STEP/STP and IGES/IGS are supported.")
            source=Path(td)/f"shape-{idx}{suffix}"; source.write_bytes(await upload.read())
            try:
                imported=cq.importers.importStep(str(source)) if suffix in (".step",".stp") else cq.importers.importIGES(str(source))
                shape=imported.val()
                factor=float(entry.get("source_unit_to_mm",1))*float(entry.get("scale",1))
                if not 0<factor<=100000: raise ValueError("Invalid unit/scale factor")
                if abs(factor-1)>1e-9: shape=shape.scale(factor)
                rot=entry.get("rotation_deg_xyz",[0,0,0]); pos=entry.get("translation_mm",[0,0,0])
                if len(rot)!=3 or len(pos)!=3: raise ValueError("Transform arrays must contain three values")
                shape=shape.rotate((0,0,0),(1,0,0),float(rot[0])).rotate((0,0,0),(0,1,0),float(rot[1])).rotate((0,0,0),(0,0,1),float(rot[2])).translate(tuple(float(v) for v in pos))
                shapes.append((str(entry.get("name") or upload.filename),shape))
            except Exception as exc: raise HTTPException(422,f"Could not load {upload.filename}: {str(exc)[:180]}")
        findings=[]
        for i in range(len(shapes)):
            for j in range(i+1,len(shapes)):
                name_a,a=shapes[i]; name_b,b=shapes[j]
                ba=a.BoundingBox(); bb=b.BoundingBox()
                broad=not (ba.xmax<bb.xmin or ba.xmin>bb.xmax or ba.ymax<bb.ymin or ba.ymin>bb.ymax or ba.zmax<bb.zmin or ba.zmin>bb.zmax)
                if not broad:
                    distance=a.distance(b); common_volume=0.0
                else:
                    common=a.intersect(b)
                    common_volume=max(0.0,float(common.Volume()))
                    distance=0.0 if common_volume>1e-8 else float(a.distance(b))
                findings.append({"component_a":name_a,"component_b":name_b,"aabb_candidates_overlap":broad,"intersection_volume_mm3":round(common_volume,6),"minimum_distance_mm":round(distance,6),"volumetric_interference":common_volume>1e-6,"interpretation":"Review: overlap may be intentional; zero volume does not establish a safe clearance." if common_volume>1e-6 else "No volumetric intersection detected; verify required clearance and mating details."})
    return {"units":"mm","method":"OpenCascade B-rep common volume and minimum distance","pair_count":len(findings),"findings":findings,"limitations":["Only uploaded imported solids are compared; native envelope solids are not included in this endpoint.","Intentional contact, fastener holes, fit classes and tolerance stack are not inferred.","A zero intersection volume does not establish sufficient clearance or a correct connection.","This is geometric screening, not structural analysis, glass safety assessment or manufacturing approval."]}


@app.post('/v1/assembly/validate-connection')
async def validate_applied_connection(manifest: str = Form(...), files: list[UploadFile] = File(...)):
    """B-rep screening for one applied connection. Never grants manufacturing release."""
    import json
    try: spec=json.loads(manifest)
    except Exception as exc: raise HTTPException(422,f"Invalid connection validation manifest: {str(exc)[:160]}")
    if len(files)!=2 or not isinstance(spec,dict): raise HTTPException(422,"Exactly two STEP/IGES component files and one manifest are required.")
    entries=spec.get("components",[])
    if len(entries)!=2: raise HTTPException(422,"Manifest must describe target and source components.")
    shapes=[]; topology=[]
    with TemporaryDirectory() as td:
        for idx,(entry,upload) in enumerate(zip(entries,files)):
            suffix=Path(upload.filename or "").suffix.lower()
            if suffix not in (".step",".stp",".iges",".igs"): raise HTTPException(415,"Connection validation supports STEP/STP and IGES/IGS only.")
            raw=await upload.read()
            if len(raw)>50*1024*1024: raise HTTPException(413,"Each CAD file must be 50 MB or smaller.")
            source=Path(td)/f"connection-{idx}{suffix}";source.write_bytes(raw)
            try:
                imported=cq.importers.importStep(str(source)) if suffix in (".step",".stp") else cq.importers.importIGES(str(source))
                shape=imported.val()
                factor=float(entry.get("source_unit_to_mm",1))*float(entry.get("scale",1))
                if not 0<factor<=100000: raise ValueError("Invalid source unit or scale factor")
                if abs(factor-1)>1e-9: shape=shape.scale(factor)
                rot=entry.get("rotation_deg_xyz",[0,0,0]);pos=entry.get("translation_mm",[0,0,0])
                if len(rot)!=3 or len(pos)!=3: raise ValueError("Invalid transform arrays")
                shape=shape.rotate((0,0,0),(1,0,0),float(rot[0])).rotate((0,0,0),(0,1,0),float(rot[1])).rotate((0,0,0),(0,0,1),float(rot[2])).translate(tuple(float(v) for v in pos))
                valid=bool(shape.isValid());volume=float(shape.Volume())
                if not valid or volume<=1e-9: raise ValueError("Imported component is invalid or has no solid volume")
                shapes.append(shape);topology.append({"name":str(entry.get("name") or upload.filename),"valid":valid,"solid_count":len(shape.Solids()),"volume_mm3":round(volume,6)})
            except Exception as exc: raise HTTPException(422,f"Could not validate {upload.filename}: {str(exc)[:180]}")
        target,source=shapes
        common=target.intersect(source);intersection=max(0.0,float(common.Volume()))
        gap=0.0 if intersection>1e-8 else float(target.distance(source))
        expected=max(0.0,float(spec.get("expected_clearance_mm",0)))
        tolerance=max(0.001,float(spec.get("distance_tolerance_mm",0.25)))
        if intersection>1e-6: status="interference"
        elif gap<=tolerance: status="contact_or_near_contact"
        else: status="separated"
        return {"schema":"sahaab.connection-validation.v1","status":status,"units":"mm","components":topology,"intersection_volume_mm3":round(intersection,6),"minimum_distance_mm":round(gap,6),"expected_clearance_mm":expected,"distance_tolerance_mm":tolerance,"clearance_delta_mm":round(gap-expected,6),"clearance_within_tolerance":abs(gap-expected)<=tolerance,"mounting_face_contact_inferred":False,"hole_alignment_rechecked":False,"manufacturing_release_allowed":False,"engineering_review_required":True,"limitations":["B-rep intersection and distance are geometric screening only.","No confirmed hole-axis remapping, fastener engagement, mounting-face contact classification or tolerance-stack analysis is performed here.","Expected clearance is a user-supplied nominal comparison, not a design recommendation.","This result does not assess structural capacity, welds, anchors, glass safety, materials, local codes or manufacturing readiness."]}


@app.post('/v1/assembly/validate-connection-features')
async def validate_connection_features(payload: dict = Body(...)):
    """Recheck confirmed hole centres/diameters and mounting-face normals after instance transforms."""
    import numpy as np
    target=payload.get('target') or {}; source=payload.get('source') or {}
    pairs=payload.get('hole_correspondence') or []
    center_tol=float(payload.get('center_tolerance_mm',0.25)); diameter_tol=float(payload.get('diameter_tolerance_mm',0.15))
    if not (0 <= center_tol <= 10 and 0 <= diameter_tol <= 5):
        raise HTTPException(422,'Feature tolerances must be between 0–10 mm for centres and 0–5 mm for diameters.')
    def transformed(feature_set):
        holes=feature_set.get('holes') or []; t=feature_set.get('transform') or {}
        if not holes or len(holes)>8: raise ValueError('Each interface must contain 1–8 confirmed holes.')
        rot=np.radians(np.asarray(t.get('rotation_deg_xyz',[0,0,0]),dtype=float)); pos=np.asarray(t.get('translation_mm',[0,0,0]),dtype=float)
        if rot.shape!=(3,) or pos.shape!=(3,) or not np.isfinite(rot).all() or not np.isfinite(pos).all(): raise ValueError('Invalid instance transform.')
        x,y,z=rot; cx,sx=np.cos(x),np.sin(x); cy,sy=np.cos(y),np.sin(y); cz,sz=np.cos(z),np.sin(z)
        rx=np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]]); ry=np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]]); rz=np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]])
        matrix=rz@ry@rx; factor=float(t.get('source_unit_to_mm',1))*float(t.get('scale',1))
        if not np.isfinite(factor) or not 0<factor<=100000: raise ValueError('Invalid source-unit or scale factor.')
        centres=[]; diameters=[]
        for h in holes:
            point=np.asarray(h.get('center_mm'),dtype=float); dia=float(h.get('diameter_mm'))
            if point.shape!=(3,) or not np.isfinite(point).all() or not np.isfinite(dia) or dia<=0: raise ValueError('Each confirmed hole needs a finite centre and positive diameter.')
            centres.append(matrix@(point*factor)+pos); diameters.append(dia*factor)
        face=feature_set.get('mounting_face'); normal=None
        if face and face.get('normal') is not None:
            n=np.asarray(face['normal'],dtype=float)
            if n.shape==(3,) and np.isfinite(n).all() and np.linalg.norm(n)>1e-9: normal=matrix@(n/np.linalg.norm(n)); normal=normal/np.linalg.norm(normal)
        return np.asarray(centres),np.asarray(diameters),normal
    try:
        tc,td,tn=transformed(target); sc,sd,sn=transformed(source)
        if len(pairs)<1 or len(pairs)>8: raise ValueError('A one-to-one confirmed hole correspondence is required.')
        findings=[]; used_t=set(); used_s=set()
        for pair in pairs:
            i=int(pair['target_hole_index']); j=int(pair['source_hole_index'])
            if i<0 or j<0 or i>=len(tc) or j>=len(sc) or i in used_t or j in used_s: raise ValueError('Hole correspondence contains an invalid or duplicate index.')
            used_t.add(i); used_s.add(j)
            offset=float(np.linalg.norm(tc[i]-sc[j])); deviation=abs(float(td[i]-sd[j]))
            # Positive diametral difference is clearance; negative means the nominal fastener/hole comparison is undersized.
            findings.append({'target_hole_index':i,'source_hole_index':j,'centre_offset_mm':round(offset,6),'diameter_deviation_mm':round(deviation,6),'nominal_diametral_difference_mm':round(float(td[i]-sd[j]),6),'centre_within_tolerance':offset<=center_tol,'diameter_within_tolerance':deviation<=diameter_tol})
        offsets=np.asarray([f['centre_offset_mm'] for f in findings]); deviations=np.asarray([f['diameter_deviation_mm'] for f in findings])
        face_result=None
        if tn is not None and sn is not None:
            dot=float(np.dot(tn,sn)); angle=float(np.degrees(np.arccos(np.clip(dot,-1,1))))
            face_result={'normal_dot_product':round(dot,7),'angle_degrees':round(angle,5),'opposed_within_5_degrees':angle>=175,'interpretation':'Opposed normals are consistent with face-to-face orientation; actual face contact and flatness are not proven.'}
        passed=bool(np.all(offsets<=center_tol) and np.all(deviations<=diameter_tol) and (face_result is None or face_result['opposed_within_5_degrees']))
        return {'schema':'sahaab.connection-feature-validation.v1','status':'feature_checks_within_tolerance' if passed else 'feature_review_required','units':'mm','hole_count_checked':len(findings),'hole_centres':{'rms_residual_mm':round(float(np.sqrt(np.mean(offsets**2))),6),'maximum_residual_mm':round(float(np.max(offsets)),6),'tolerance_mm':center_tol},'hole_diameters':{'maximum_deviation_mm':round(float(np.max(deviations)),6),'tolerance_mm':diameter_tol,'nominal_diametral_differences_mm':[f['nominal_diametral_difference_mm'] for f in findings]},'per_hole':findings,'mounting_faces':face_result or {'interpretation':'No paired confirmed mounting-face normals supplied.'},'manufacturing_release_allowed':False,'engineering_review_required':True,'limitations':['Only user-confirmed hole centres, diameters and optional mounting-face normals are compared.','No fastener model, thread engagement, bolt access, countersink compatibility, edge distance, face flatness, contact pressure or tolerance stack is evaluated.','A nominal diametral difference is not a fastener fit-class determination.','This is not structural analysis, code compliance or manufacturing approval.']}
    except (KeyError,TypeError,ValueError) as exc:
        raise HTTPException(422,f'Invalid confirmed connection features: {str(exc)[:180]}')


# Milestone 14: catalog-role driven staircase assembly automation.
class StairRoleCadMapping(BaseModel):
    component_name: str = Field(min_length=1, max_length=120)
    file_name: str = Field(min_length=1, max_length=255)
    catalog_product_id: str | None = None
    catalog_sku: str | None = Field(default=None, max_length=120)
    catalog_product_version: int | None = Field(default=None, ge=1)
    source_unit_to_mm: float = Field(default=1, gt=0, le=1000)
    scale: float = Field(default=1, gt=0, le=100)
    # Position of the approved insertion datum in local coordinates, normalized to millimetres.
    insertion_datum_origin_mm: list[float] = Field(default_factory=lambda: [0,0,0], min_length=3, max_length=3)
    # Optional fixed rotation from source model axes to the component's approved insertion-datum axes.
    insertion_datum_rotation_deg_xyz: list[float] = Field(default_factory=lambda: [0,0,0], min_length=3, max_length=3)

class AutomatedStairAssemblyManifest(BaseModel):
    staircase: StairRequest
    project_name: str = "Sahaab staircase"
    configuration_revision: str | None = None
    # Keys must match roles emitted by /v1/staircase/layout.
    role_mappings: dict[str, StairRoleCadMapping] = Field(min_length=1, max_length=8)

@app.post('/v1/staircase/automate-assembly')
async def automate_staircase_assembly(manifest: str = Form(...), files: list[UploadFile] = File(...), placement_overrides: str = Form('{}')):
    """Create a staircase assembly by cloning company CAD parts at deterministic layout datums.

    One uploaded STEP/IGES source is required for each role mapping, in the same order as
    manifest.role_mappings insertion order. Every repeated instance of a role reuses that
    source solid. The source's insertion datum is aligned to the layout transform. This is
    deterministic datum placement, not inference of mating features or engineering approval.
    """
    import csv, io, json, zipfile
    try:
        spec = AutomatedStairAssemblyManifest.model_validate_json(manifest)
    except Exception as exc:
        raise HTTPException(422, f"Invalid automated assembly manifest: {str(exc)[:220]}")
    try:
        overrides = json.loads(placement_overrides or '{}')
        if not isinstance(overrides, dict): raise ValueError('Expected an object keyed by component instance ID.')
        for instance_id, edit in overrides.items():
            if not isinstance(instance_id, str) or not isinstance(edit, dict): raise ValueError('Invalid placement override entry.')
            values=[float(edit.get(k,0)) for k in ('x','y','z','rx','ry','rz')]
            if not all(math.isfinite(v) and abs(v) <= 100000 for v in values): raise ValueError('Placement override values must be finite and within ±100000.')
    except Exception as exc:
        raise HTTPException(422, f"Invalid placement overrides: {str(exc)[:180]}")
    role_items=list(spec.role_mappings.items())
    if len(role_items) != len(files):
        raise HTTPException(422, "Upload exactly one STEP/IGES file for each role mapping, in the same order as role_mappings.")
    req=spec.staircase
    rise=req.floor_to_floor_height/req.risers
    if not 100 <= rise <= 250:
        raise HTTPException(422, f"Riser height {rise:.2f} mm is outside the configured preliminary geometry range (100-250 mm).")
    # Reuse the canonical layout generator so the placement schedule and assembly share one source of truth.
    layout=generate_staircase_layout(StairLayoutRequest(**req.model_dump()))
    required_roles={item['component_role'] for item in layout['instances']}
    supplied_roles={role for role,_ in role_items}
    missing=sorted(required_roles-supplied_roles)
    if missing:
        raise HTTPException(422, "Missing approved CAD role mappings for: " + ", ".join(missing))
    extra=sorted(supplied_roles-required_roles)
    if extra:
        raise HTTPException(422, "Unused role mappings for this configuration: " + ", ".join(extra))

    def rotate_vec(v, angles):
        x,y,z=[float(q) for q in v]; ax,ay,az=[math.radians(float(q)) for q in angles]
        # Match the shape rotation order below: X, then Y, then Z.
        y,z=y*math.cos(ax)-z*math.sin(ax), y*math.sin(ax)+z*math.cos(ax)
        x,z=x*math.cos(ay)+z*math.sin(ay), -x*math.sin(ay)+z*math.cos(ay)
        x,y=x*math.cos(az)-y*math.sin(az), x*math.sin(az)+y*math.cos(az)
        return [x,y,z]

    with TemporaryDirectory() as td:
        temp=Path(td); imported_by_role={}; source_meta={}
        for (role,mapping),upload in zip(role_items,files):
            suffix=Path(upload.filename or mapping.file_name).suffix.lower()
            if suffix not in ('.step','.stp','.iges','.igs'):
                raise HTTPException(415, f"{upload.filename}: only STEP/STP and IGES/IGS are supported for automated assembly.")
            raw=await upload.read()
            if not raw: raise HTTPException(400, f"{upload.filename}: empty CAD file.")
            source=temp/f"role_{role}{suffix}"; source.write_bytes(raw)
            try:
                imported=cq.importers.importStep(str(source)) if suffix in ('.step','.stp') else cq.importers.importIGES(str(source))
                shape=imported.val()
                if abs(mapping.source_unit_to_mm-1)>1e-9: shape=shape.scale(mapping.source_unit_to_mm)
                if abs(mapping.scale-1)>1e-9: shape=shape.scale(mapping.scale)
                imported_by_role[role]=shape
                source_meta[role]={"source_file":upload.filename,"component_name":mapping.component_name,"catalog_product_id":mapping.catalog_product_id,"catalog_sku":mapping.catalog_sku,"catalog_product_version":mapping.catalog_product_version,"source_unit_to_mm":mapping.source_unit_to_mm,"scale":mapping.scale,"insertion_datum_origin_mm":mapping.insertion_datum_origin_mm,"insertion_datum_rotation_deg_xyz":mapping.insertion_datum_rotation_deg_xyz}
            except Exception as exc:
                raise HTTPException(422, f"Could not import {upload.filename} for role {role}: {str(exc)[:200]}")

        assembly=cq.Assembly(name="Sahaab-Automated-Staircase")
        part_exports=[]; bom={}; manifest_instances=[]
        for idx,instance in enumerate(layout['instances'],start=1):
            role=instance['component_role']; mapping=spec.role_mappings[role]
            shape=imported_by_role[role]
            # Apply source model -> approved insertion datum orientation, then layout orientation.
            source_rot=mapping.insertion_datum_rotation_deg_xyz
            shape=shape.rotate((0,0,0),(1,0,0),source_rot[0]).rotate((0,0,0),(0,1,0),source_rot[1]).rotate((0,0,0),(0,0,1),source_rot[2])
            target_rot=instance['transform']['rotation_deg']
            shape=shape.rotate((0,0,0),(1,0,0),target_rot[0]).rotate((0,0,0),(0,1,0),target_rot[1]).rotate((0,0,0),(0,0,1),target_rot[2])
            local_datum=rotate_vec(mapping.insertion_datum_origin_mm, source_rot)
            local_datum=rotate_vec(local_datum, target_rot)
            target=instance['transform']['translation_mm']
            shape=shape.translate((target[0]-local_datum[0],target[1]-local_datum[1],target[2]-local_datum[2]))
            edit=overrides.get(instance['instance_id'], {})
            if edit:
                # Match the viewer's component-pivot convention: rotate around the placed solid's bbox centre, then translate.
                pivot_box=shape.BoundingBox(); pivot=((pivot_box.xmin+pivot_box.xmax)/2,(pivot_box.ymin+pivot_box.ymax)/2,(pivot_box.zmin+pivot_box.zmax)/2)
                shape=shape.translate((-pivot[0],-pivot[1],-pivot[2]))
                shape=shape.rotate((0,0,0),(1,0,0),float(edit.get('rx',0))).rotate((0,0,0),(0,1,0),float(edit.get('ry',0))).rotate((0,0,0),(0,0,1),float(edit.get('rz',0)))
                shape=shape.translate((pivot[0]+float(edit.get('x',0)),pivot[1]+float(edit.get('y',0)),pivot[2]+float(edit.get('z',0))))
            bb=shape.BoundingBox()
            safe=f"{idx:03d}_{role}.step"; part_path=temp/safe
            cq.exporters.export(shape,str(part_path),exportType='STEP')
            assembly.add(shape,name=f"{idx:03d}_{mapping.component_name}")
            part_exports.append((safe,part_path.read_bytes()))
            bom.setdefault((mapping.component_name,role),0); bom[(mapping.component_name,role)]+=1
            manifest_instances.append({"instance_id":instance['instance_id'],"role":role,"component_name":mapping.component_name,"source_file":mapping.file_name,"translation_mm":target,"rotation_deg_xyz":target_rot,"placement_override":edit or None,"insertion_datum_origin_mm":mapping.insertion_datum_origin_mm,"catalog_product_id":mapping.catalog_product_id,"catalog_sku":mapping.catalog_sku,"catalog_product_version":mapping.catalog_product_version,"bounding_box_mm":{"x":round(bb.xlen,3),"y":round(bb.ylen,3),"z":round(bb.zlen,3)}})
        assembly_path=temp/'sahaab_automated_staircase.step'
        assembly.save(str(assembly_path),exportType='STEP')
        rows=[{"component":name,"role":role,"quantity":qty,"source":"company CAD library"} for (name,role),qty in bom.items()]
        buf=io.StringIO(); writer=csv.DictWriter(buf,fieldnames=["component","role","quantity","source"]);writer.writeheader();writer.writerows(rows)
        package={"product":"Sahaab automated staircase CAD package","units":"mm","project_name":spec.project_name,"configuration_revision":spec.configuration_revision,"staircase":req.model_dump(),"layout_version":layout['layout_version'],"role_sources":source_meta,"instances":manifest_instances,"placement_overrides":overrides,"bill_of_materials":rows,"limitations":["User placement overrides are applied to native B-rep solids around each placed component bounding-box centre before STEP export.","Assembly positions otherwise follow the deterministic nominal layout schedule and supplied company insertion datum definitions.","This service does not infer hole patterns, mates, fastener engagement, welds, tolerance stacks or intended contact surfaces.","A successful geometric export is not proof of structural capacity, glass safety, code compliance or manufacturability.","Review the assembly and drawings with a qualified engineer before fabrication or installation."]}
        zipbuf=io.BytesIO()
        with zipfile.ZipFile(zipbuf,'w',compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(assembly_path,'assembly/sahaab_automated_staircase.step')
            for name,payload in part_exports: archive.writestr(f'components/{name}',payload)
            archive.writestr('bom.csv',buf.getvalue())
            archive.writestr('assembly_manifest.json',json.dumps(package,indent=2))
        payload=zipbuf.getvalue()
    return Response(content=payload,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="sahaab-automated-staircase-cad.zip"'})


@app.post('/v1/staircase/mesh-automated-placement')
async def mesh_automated_placement(manifest: str = Form(...), files: list[UploadFile] = File(...), linear_deflection: float = Form(0.8), angular_deflection: float = Form(0.2)):
    """Return tessellated world-space meshes for mapped company CAD solids at canonical layout placements.

    The response is a browser display representation, not editable B-rep CAD or engineering approval.
    """
    import json
    if not (0.1 <= linear_deflection <= 3 and 0.02 <= angular_deflection <= 0.5):
        raise HTTPException(422, "Tessellation tolerances are outside the permitted preview range.")
    try:
        spec = AutomatedStairAssemblyManifest.model_validate_json(manifest)
    except Exception as exc:
        raise HTTPException(422, f"Invalid mesh manifest: {str(exc)[:220]}")
    role_items = list(spec.role_mappings.items())
    if len(role_items) != len(files):
        raise HTTPException(422, "Upload exactly one STEP/IGES file for each role mapping, in the same order as role_mappings.")
    req = spec.staircase
    rise = req.floor_to_floor_height / req.risers
    if not 100 <= rise <= 250:
        raise HTTPException(422, f"Riser height {rise:.2f} mm is outside the configured preliminary geometry range (100-250 mm).")
    layout = generate_staircase_layout(StairLayoutRequest(**req.model_dump()))
    required_roles = {item['component_role'] for item in layout['instances']}
    supplied_roles = {role for role, _ in role_items}
    missing = sorted(required_roles - supplied_roles)
    if missing:
        raise HTTPException(422, "Missing CAD role mappings for: " + ", ".join(missing))
    extra = sorted(supplied_roles - required_roles)
    if extra:
        raise HTTPException(422, "Unused CAD role mappings for this configuration: " + ", ".join(extra))
    def rotate_vec(v, angles):
        x, y, z = [float(q) for q in v]
        ax, ay, az = [math.radians(float(q)) for q in angles]
        y, z = y*math.cos(ax)-z*math.sin(ax), y*math.sin(ax)+z*math.cos(ax)
        x, z = x*math.cos(ay)+z*math.sin(ay), -x*math.sin(ay)+z*math.cos(ay)
        x, y = x*math.cos(az)-y*math.sin(az), x*math.sin(az)+y*math.cos(az)
        return [x, y, z]
    with TemporaryDirectory() as td:
        temp=Path(td); role_shapes={}
        for (role,mapping),upload in zip(role_items,files):
            suffix=Path(upload.filename or mapping.file_name).suffix.lower()
            if suffix not in ('.step','.stp','.iges','.igs'):
                raise HTTPException(415, f"{upload.filename}: only STEP/STP and IGES/IGS are supported.")
            raw=await upload.read()
            if not raw: raise HTTPException(400,f"{upload.filename}: empty CAD file.")
            source=temp/f"mesh_{role}{suffix}"; source.write_bytes(raw)
            try:
                imported=cq.importers.importStep(str(source)) if suffix in ('.step','.stp') else cq.importers.importIGES(str(source))
                shape=imported.val(); factor=mapping.source_unit_to_mm*mapping.scale
                if not 0 < factor <= 100000: raise ValueError("Invalid source unit or scale factor")
                if abs(factor-1)>1e-9: shape=shape.scale(factor)
                role_shapes[role]=shape
            except Exception as exc:
                raise HTTPException(422,f"Could not import {upload.filename} for {role}: {str(exc)[:180]}")
        parts=[]; total_triangles=0; max_triangles=350000
        for instance in layout['instances']:
            role=instance['component_role']; mapping=spec.role_mappings[role]; shape=role_shapes[role]
            source_rot=mapping.insertion_datum_rotation_deg_xyz; target_rot=instance['transform']['rotation_deg']
            shape=shape.rotate((0,0,0),(1,0,0),source_rot[0]).rotate((0,0,0),(0,1,0),source_rot[1]).rotate((0,0,0),(0,0,1),source_rot[2])
            shape=shape.rotate((0,0,0),(1,0,0),target_rot[0]).rotate((0,0,0),(0,1,0),target_rot[1]).rotate((0,0,0),(0,0,1),target_rot[2])
            local_datum=rotate_vec(mapping.insertion_datum_origin_mm,source_rot); local_datum=rotate_vec(local_datum,target_rot)
            target=instance['transform']['translation_mm']; shape=shape.translate((target[0]-local_datum[0],target[1]-local_datum[1],target[2]-local_datum[2]))
            solids=shape.Solids() or [shape]
            for solid_index,solid in enumerate(solids[:100]):
                vertices,faces=solid.tessellate(linear_deflection,angular_deflection)
                if not vertices or not faces: continue
                total_triangles += len(faces)
                if total_triangles > max_triangles:
                    raise HTTPException(413,"Placed assembly is too detailed for an interactive browser preview. Use simplified display CAD assets or increase tessellation deflection.")
                parts.append({"instance_id":instance['instance_id'],"role":role,"name":mapping.component_name,"solid_index":solid_index,
                    "vertices":[[round(v.x,5),round(v.y,5),round(v.z,5)] for v in vertices],"triangles":[list(face) for face in faces]})
        if not parts: raise HTTPException(422,"No placed CAD solids could be tessellated for the assembly preview.")
        return {"schema":"sahaab.placed-cad-mesh-preview.v1","units":"mm","file_format":"STEP/IGES tessellated preview","component_instance_count":len(layout['instances']),"solid_mesh_count":len(parts),"triangle_count":total_triangles,
            "linear_deflection_mm":linear_deflection,"angular_deflection_rad":angular_deflection,"parts":parts,
            "limitations":["Meshes are tessellated display copies of mapped STEP/IGES solids placed using saved role datums and deterministic layout transforms.","This preview is not editable B-rep geometry and does not preserve feature history.","Nominal placements are not inferred mating constraints; verify all insertion datums, units and orientations.","Visual appearance is not structural, glass-safety, code-compliance or manufacturing approval."]}


@app.post('/v1/staircase/validate-automated-placement')
async def validate_automated_placement(manifest: str = Form(...), files: list[UploadFile] = File(...)):
    """Inspect placed company CAD solids for bounding-box extents and B-rep interference.

    This is a geometry-screening report only. AABB separation is a conservative broad
    phase; exact common-volume is calculated for candidate pairs whose AABBs overlap.
    """
    import json
    try:
        spec = AutomatedStairAssemblyManifest.model_validate_json(manifest)
    except Exception as exc:
        raise HTTPException(422, f"Invalid validation manifest: {str(exc)[:220]}")
    role_items = list(spec.role_mappings.items())
    if len(role_items) != len(files):
        raise HTTPException(422, "Upload exactly one STEP/IGES file for each role mapping, in the same order as role_mappings.")
    req = spec.staircase
    rise = req.floor_to_floor_height / req.risers
    if not 100 <= rise <= 250:
        raise HTTPException(422, f"Riser height {rise:.2f} mm is outside the configured preliminary geometry range (100-250 mm).")
    layout = generate_staircase_layout(StairLayoutRequest(**req.model_dump()))
    required_roles = {item['component_role'] for item in layout['instances']}
    supplied_roles = {role for role, _ in role_items}
    missing = sorted(required_roles - supplied_roles)
    if missing:
        raise HTTPException(422, "Missing CAD role mappings for: " + ", ".join(missing))
    extra = sorted(supplied_roles - required_roles)
    if extra:
        raise HTTPException(422, "Unused CAD role mappings for this configuration: " + ", ".join(extra))

    def rotate_vec(v, angles):
        x, y, z = [float(q) for q in v]
        ax, ay, az = [math.radians(float(q)) for q in angles]
        y, z = y*math.cos(ax)-z*math.sin(ax), y*math.sin(ax)+z*math.cos(ax)
        x, z = x*math.cos(ay)+z*math.sin(ay), -x*math.sin(ay)+z*math.cos(ay)
        x, y = x*math.cos(az)-y*math.sin(az), x*math.sin(az)+y*math.cos(az)
        return [x, y, z]

    with TemporaryDirectory() as td:
        temp = Path(td)
        role_shapes = {}
        for (role, mapping), upload in zip(role_items, files):
            suffix = Path(upload.filename or mapping.file_name).suffix.lower()
            if suffix not in ('.step', '.stp', '.iges', '.igs'):
                raise HTTPException(415, f"{upload.filename}: only STEP/STP and IGES/IGS are supported.")
            raw = await upload.read()
            if not raw:
                raise HTTPException(400, f"{upload.filename}: empty CAD file.")
            source = temp / f"validation_{role}{suffix}"
            source.write_bytes(raw)
            try:
                imported = cq.importers.importStep(str(source)) if suffix in ('.step', '.stp') else cq.importers.importIGES(str(source))
                shape = imported.val()
                factor = mapping.source_unit_to_mm * mapping.scale
                if not 0 < factor <= 100000:
                    raise ValueError("Invalid source unit or scale factor")
                if abs(factor - 1) > 1e-9:
                    shape = shape.scale(factor)
                role_shapes[role] = shape
            except Exception as exc:
                raise HTTPException(422, f"Could not inspect {upload.filename} for role {role}: {str(exc)[:180]}")

        placed = []
        for instance in layout['instances']:
            role = instance['component_role']
            mapping = spec.role_mappings[role]
            shape = role_shapes[role]
            source_rot = mapping.insertion_datum_rotation_deg_xyz
            target_rot = instance['transform']['rotation_deg']
            shape = shape.rotate((0,0,0),(1,0,0),source_rot[0]).rotate((0,0,0),(0,1,0),source_rot[1]).rotate((0,0,0),(0,0,1),source_rot[2])
            shape = shape.rotate((0,0,0),(1,0,0),target_rot[0]).rotate((0,0,0),(0,1,0),target_rot[1]).rotate((0,0,0),(0,0,1),target_rot[2])
            local_datum = rotate_vec(mapping.insertion_datum_origin_mm, source_rot)
            local_datum = rotate_vec(local_datum, target_rot)
            target = instance['transform']['translation_mm']
            shape = shape.translate((target[0]-local_datum[0], target[1]-local_datum[1], target[2]-local_datum[2]))
            bb = shape.BoundingBox()
            placed.append({"instance_id": instance['instance_id'], "role": role, "name": mapping.component_name, "shape": shape,
                "bbox": {"xmin":bb.xmin,"xmax":bb.xmax,"ymin":bb.ymin,"ymax":bb.ymax,"zmin":bb.zmin,"zmax":bb.zmax,
                         "x_mm":bb.xlen,"y_mm":bb.ylen,"z_mm":bb.zlen}})

        findings = []
        for i, a in enumerate(placed):
            ba = a['bbox']
            for b in placed[i+1:]:
                bb = b['bbox']
                overlap_x = min(ba['xmax'],bb['xmax']) - max(ba['xmin'],bb['xmin'])
                overlap_y = min(ba['ymax'],bb['ymax']) - max(ba['ymin'],bb['ymin'])
                overlap_z = min(ba['zmax'],bb['zmax']) - max(ba['zmin'],bb['zmin'])
                broad = overlap_x >= -1e-7 and overlap_y >= -1e-7 and overlap_z >= -1e-7
                if broad:
                    try:
                        common = a['shape'].intersect(b['shape'])
                        volume = max(0.0, float(common.Volume()))
                    except Exception:
                        volume = None
                    status = 'interference_candidate' if volume is None or volume > 1e-5 else 'aabb_overlap_no_volume_detected'
                    gap = 0.0 if volume is not None and volume > 1e-5 else None
                else:
                    dx = max(0.0, -overlap_x); dy = max(0.0, -overlap_y); dz = max(0.0, -overlap_z)
                    gap = math.sqrt(dx*dx + dy*dy + dz*dz)
                    volume = 0.0
                    status = 'separated_by_aabb'
                findings.append({"instance_a":a['instance_id'],"role_a":a['role'],"instance_b":b['instance_id'],"role_b":b['role'],
                    "aabb_overlap":broad,"intersection_volume_mm3":None if volume is None else round(volume,6),
                    "aabb_separation_lower_bound_mm":None if broad else round(gap,6),"status":status,
                    "interpretation":"Potential solid interference; inspect the pair in CAD." if status=='interference_candidate' else
                    "Bounding boxes overlap but no common volume was detected; confirm contact and clearance." if broad else
                    "Bounding boxes are separated; this lower-bound distance is not a certified clearance."})

        collision_candidates = sum(1 for f in findings if f['status']=='interference_candidate')
        uncertain = sum(1 for f in findings if f['status']=='aabb_overlap_no_volume_detected')
        return {"schema":"sahaab.automated-placement-geometry-report.v1","units":"mm","method":"Transformed STEP/IGES B-rep solids; AABB broad phase and OpenCascade common-volume checks for overlapping pairs",
            "configuration":{"family":req.family,"riser_count":req.risers,"going_count":req.goings,"riser_mm":round(rise,3),"going_mm":round(req.horizontal_run/req.goings,3)},
            "summary":{"component_instance_count":len(placed),"pair_count":len(findings),"interference_candidates":collision_candidates,"aabb_overlap_pairs_requiring_review":uncertain,"separated_pairs":len(findings)-collision_candidates-uncertain,"status":"review_required" if collision_candidates or uncertain else "no_aabb_interference_candidates"},
            "components":[{"instance_id":x['instance_id'],"role":x['role'],"name":x['name'],"bounding_box_mm":{k:round(v,3) for k,v in x['bbox'].items()}} for x in placed],
            "pair_findings":findings,"manufacturing_release_allowed":False,"engineering_review_required":True,
            "limitations":["Checks use the supplied mapped CAD solids and deterministic nominal placement transforms only.","Bounding-box separation is a lower-bound screening result, not an exact minimum-distance measurement.","AABB-overlap pairs without common volume may still have inadequate clearance or unintended contact.","Intentional joints, fastener engagement, welds, glass edge distances, tolerance stack, structural capacity and building-code compliance are not inferred.","This report is geometric screening only and never authorises manufacturing or installation."]}

# Milestone 20: deterministic mounting-pattern fitment screening.
class MountHole(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    x: float
    y: float
    diameter: float = Field(gt=0, le=200)

class HolePlate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    holes: list[MountHole] = Field(min_length=1, max_length=200)
    # Optional plate envelope in the same XY datum frame, centred at the origin.
    width: float | None = Field(default=None, gt=0, le=10000)
    height: float | None = Field(default=None, gt=0, le=10000)

class FitmentCheckRequest(BaseModel):
    component_a: HolePlate
    component_b: HolePlate
    fastener_shank_diameter: float = Field(gt=0, le=100)
    centre_tolerance_mm: float = Field(default=0.5, ge=0, le=10)
    minimum_edge_distance_mm: float | None = Field(default=None, ge=0, le=500)

@app.post('/v1/fitment/check-patterns')
def check_mounting_patterns(req: FitmentCheckRequest):
    """Compare two user-supplied 2D hole patterns in a shared XY datum frame.

    This is dimensional fitment screening only. It does not determine fastener grade,
    preload, bearing/tear-out capacity, weld design, plate strength or code compliance.
    """
    a=req.component_a; b=req.component_b
    if len(a.holes) > 200 or len(b.holes) > 200:
        raise HTTPException(422, 'A pattern may contain at most 200 holes.')
    if len(a.holes) != len(b.holes):
        count_note=f'Hole counts differ ({len(a.holes)} vs {len(b.holes)}); unmatched holes are reported.'
    else:
        count_note='Hole counts match.'
    unmatched_b=set(range(len(b.holes))); matches=[]; unmatched_a=[]
    for ha in a.holes:
        candidates=[(math.hypot(ha.x-hb.x,ha.y-hb.y),j,hb) for j,hb in enumerate(b.holes) if j in unmatched_b]
        if not candidates:
            unmatched_a.append(ha.id); continue
        distance,j,hb=min(candidates,key=lambda item:item[0])
        if distance <= req.centre_tolerance_mm:
            unmatched_b.remove(j)
            min_hole=min(ha.diameter,hb.diameter)
            radial_clearance=(min_hole-req.fastener_shank_diameter)/2
            matches.append({"hole_a":ha.id,"hole_b":hb.id,"centre_offset_mm":round(distance,4),"hole_a_diameter_mm":ha.diameter,"hole_b_diameter_mm":hb.diameter,"fastener_radial_clearance_mm":round(radial_clearance,4),"fastener_fits_nominally":radial_clearance >= 0})
        else:
            unmatched_a.append(ha.id)
    unmatched_b_ids=[b.holes[j].id for j in sorted(unmatched_b)]
    edge_findings=[]
    if req.minimum_edge_distance_mm is not None:
        for plate in (a,b):
            if plate.width is None or plate.height is None:
                edge_findings.append({"plate":plate.name,"status":"not_checked","reason":"Plate width and height are required for edge-distance screening."})
                continue
            for hole in plate.holes:
                edge=min(plate.width/2-abs(hole.x), plate.height/2-abs(hole.y)) - hole.diameter/2
                edge_findings.append({"plate":plate.name,"hole":hole.id,"edge_distance_mm":round(edge,4),"meets_user_threshold":edge >= req.minimum_edge_distance_mm})
    all_fasteners_fit=all(m['fastener_fits_nominally'] for m in matches)
    complete=not unmatched_a and not unmatched_b_ids and len(matches)==len(a.holes)==len(b.holes)
    edge_checked=[e for e in edge_findings if e.get('status')!='not_checked']
    edge_ok=all(e.get('meets_user_threshold',True) for e in edge_checked)
    status='match' if complete and all_fasteners_fit and edge_ok else ('partial' if matches else 'no_match')
    return {"status":status,"units":"mm","component_a":a.name,"component_b":b.name,"summary":{"matched_holes":len(matches),"holes_a":len(a.holes),"holes_b":len(b.holes),"unmatched_a":unmatched_a,"unmatched_b":unmatched_b_ids,"all_fasteners_fit_nominally":all_fasteners_fit,"edge_distance_threshold_mm":req.minimum_edge_distance_mm,"edge_distance_checks_passed":edge_ok},"matches":matches,"edge_distance_findings":edge_findings,"notes":[count_note,"Patterns are compared in the same user-defined XY datum frame; rotate/translate source patterns into a common frame before checking.","Nominal shank-to-hole clearance is a dimensional check only, not a fastener or connection design approval.","Edge-distance results use a centred rectangular plate envelope and do not account for cut-outs, rounded corners, slots, countersinks or local geometry.","This endpoint does not assess structural capacity, fatigue, welds, bolt grade/preload, material suitability, tolerance stack-up or regulatory compliance. Obtain qualified engineering approval before fabrication."]}

# Milestone 21: inspect imported STEP geometry for cylindrical and planar face candidates.
@app.post('/v1/fitment/inspect-step')
async def inspect_step_fitment_geometry(file: UploadFile = File(...)):
    """Extract measurable geometric face candidates from a STEP file.

    Cylindrical faces are reported as candidates only: a cylinder may be a hole,
    pin, boss, sleeve or exterior surface. The service deliberately does not
    silently classify every cylindrical face as a mounting hole.
    """
    filename=(file.filename or 'component.step').lower()
    if not filename.endswith(('.step','.stp')):
        raise HTTPException(415, 'Upload a STEP/STP file. IGES inspection is not supported by this endpoint yet.')
    payload=await file.read()
    if not payload or len(payload)>50*1024*1024:
        raise HTTPException(413, 'STEP file must be non-empty and no larger than 50 MB.')
    try:
        with TemporaryDirectory() as td:
            source=Path(td)/'inspection.step'
            source.write_bytes(payload)
            shape=cq.importers.importStep(str(source)).val()
            if shape.isNull():
                raise ValueError('The STEP file contains no readable solid geometry.')
            from OCP.BRepAdaptor import BRepAdaptor_Surface
            from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Cone
            cylindrical=[]; planar=[]; conical=[]; recognized=[]; mounting_faces=[]
            for index, face in enumerate(shape.Faces(), start=1):
                adaptor=BRepAdaptor_Surface(face.wrapped, True)
                surface_type=adaptor.GetType()
                center=face.Center()
                area=float(face.Area())
                if surface_type==GeomAbs_Cylinder:
                    cylinder=adaptor.Cylinder()
                    axis=cylinder.Axis()
                    loc=axis.Location(); direction=axis.Direction()
                    axis_origin=[float(loc.X()),float(loc.Y()),float(loc.Z())]
                    axis_direction=[float(direction.X()),float(direction.Y()),float(direction.Z())]
                    sample=center
                    radial=[sample.x-axis_origin[0],sample.y-axis_origin[1],sample.z-axis_origin[2]]
                    if math.sqrt(sum(v*v for v in radial)) <= 1e-7:
                        vertices=face.Vertices()
                        if vertices:
                            sample=vertices[0].Center()
                            radial=[sample.x-axis_origin[0],sample.y-axis_origin[1],sample.z-axis_origin[2]]
                    try:
                        n=face.normalAt(sample)
                        normal=[float(n.x),float(n.y),float(n.z)]
                        dot=sum(radial[i]*normal[i] for i in range(3))
                        orientation_hint='likely_internal_bore' if dot < -1e-7 else ('likely_external_cylinder' if dot > 1e-7 else 'ambiguous_cylinder')
                    except Exception:
                        normal=None; dot=None; orientation_hint='ambiguous_cylinder'
                    item={
                        'face_id':index,
                        'radius_mm':round(float(cylinder.Radius()),5),
                        'diameter_mm':round(float(cylinder.Radius())*2,5),
                        'axis_origin_mm':[round(v,5) for v in axis_origin],
                        'axis_direction':[round(v,7) for v in axis_direction],
                        'face_center_mm':[round(center.x,5),round(center.y,5),round(center.z,5)],
                        'surface_area_mm2':round(area,4),
                        'orientation_hint':orientation_hint,
                        'normal_radial_dot':round(dot,7) if dot is not None else None,
                        'classification':'cylindrical_surface_candidate'
                    }
                    cylindrical.append(item)
                    recognized.append({**item,'feature_type':orientation_hint,'confidence':'heuristic','requires_user_confirmation':True})
                elif surface_type==GeomAbs_Cone:
                    cone=adaptor.Cone(); axis=cone.Axis(); loc=axis.Location(); direction=axis.Direction()
                    conical.append({'face_id':index,'reference_radius_mm':round(float(cone.RefRadius()),5),'semi_angle_degrees':round(math.degrees(float(cone.SemiAngle())),5),'axis_origin_mm':[round(loc.X(),5),round(loc.Y(),5),round(loc.Z(),5)],'axis_direction':[round(direction.X(),7),round(direction.Y(),7),round(direction.Z(),7)],'face_center_mm':[round(center.x,5),round(center.y,5),round(center.z,5)],'surface_area_mm2':round(area,4),'classification':'conical_transition_candidate','possible_use':'countersink_or_tapered_external_feature','requires_user_confirmation':True})
                elif surface_type==GeomAbs_Plane:
                    try:
                        normal=face.normalAt(center)
                        normal_values=[round(float(normal.x),7),round(float(normal.y),7),round(float(normal.z),7)]
                    except Exception:
                        normal_values=None
                    plane_item={
                        'face_id':index,
                        'center_mm':[round(center.x,5),round(center.y,5),round(center.z,5)],
                        'normal':normal_values,
                        'surface_area_mm2':round(area,4)
                    }
                    planar.append(plane_item)
                    if area >= 100:
                        mounting_faces.append({**plane_item,'classification':'potential_mounting_face','requires_user_confirmation':True})
            # Group likely bore candidates sharing a common axis line and nominal diameter.
            # This is a review aid only; topology and face orientation can be ambiguous.
            bore_candidates=[x for x in recognized if x['feature_type']=='likely_internal_bore']
            grouped=[]
            for candidate in bore_candidates:
                d=candidate['axis_direction']; o=candidate['axis_origin_mm']; r=candidate['radius_mm']
                found=None
                for group in grouped:
                    gd=group['axis_direction']; go=group['axis_origin_mm']
                    parallel=abs(sum(d[i]*gd[i] for i in range(3))) >= 0.999
                    delta=[o[i]-go[i] for i in range(3)]
                    axial=sum(delta[i]*gd[i] for i in range(3))
                    perpendicular=math.sqrt(sum((delta[i]-axial*gd[i])**2 for i in range(3)))
                    if parallel and perpendicular <= 0.05 and abs(r-group['radius_mm']) <= 0.01:
                        found=group; break
                if found:
                    found['face_ids'].append(candidate['face_id'])
                else:
                    grouped.append({'candidate_group_id':len(grouped)+1,'radius_mm':r,'diameter_mm':candidate['diameter_mm'],'axis_origin_mm':o,'axis_direction':d,'face_ids':[candidate['face_id']],'feature_type':'possible_hole_axis','requires_user_confirmation':True})
            solids=len(shape.Solids())
            bb=shape.BoundingBox()
            return {
                'file_name':file.filename,
                'units':'mm (STEP import coordinates as interpreted by OpenCascade; verify source units)',
                'geometry':{
                    'solid_count':solids,'face_count':len(shape.Faces()),
                    'edge_count':len(shape.Edges()),
                    'bounding_box_mm':{'x':round(bb.xlen,5),'y':round(bb.ylen,5),'z':round(bb.zlen,5)},
                    'volume_mm3':round(float(shape.Volume()),5)
                },
                'cylindrical_face_candidates':cylindrical,
                'planar_face_candidates':planar,
                'conical_face_candidates':conical,
                'recognized_feature_candidates':recognized,
                'possible_hole_groups':grouped,
                'potential_mounting_face_candidates':mounting_faces,
                'recognition_method':'Heuristic face-orientation, surface-type and coaxial grouping. All feature labels require human confirmation.',
                'notes':[
                    'Likely internal/external cylinder labels are heuristics based on oriented face normals and radial direction. Imported face orientation may be inconsistent; confirm in a CAD viewer.',
                    'Conical faces are reported as possible countersinks or tapered external features; the software does not prove countersink intent.',
                    'Coaxial grouping is a review aid based on axis alignment and nominal radius, not proof of a drilled hole or mounting pattern.',
                    'Planar faces above the area threshold are only potential mounting faces; no contact, flatness, thickness or load suitability is established.',
                    'Cylindrical faces are geometric candidates, not confirmed mounting holes. They may represent bores, bosses, pins, sleeves or exterior cylindrical surfaces.',
                    'A STEP file may not reliably communicate its original unit metadata through this inspection path. Confirm source units before using coordinates.',
                    'Face identifiers are inspection-order identifiers and may change if the source CAD file is re-exported.',
                    'The service does not infer threaded features, countersinks, counterbores, fastener type, hole intent or structural suitability.',
                    'Review candidate faces in a CAD application and have connection details approved by a qualified engineer before fabrication.'
                ]
            }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, f'Could not inspect STEP geometry: {str(exc)[:240]}')


# Milestone 25: rigid transform proposal from confirmed mounting-hole coordinates.
def _fit_rigid_transform(source_points, target_points):
    """Return proper rotation/translation mapping source points onto target points."""
    import numpy as np
    src=np.asarray(source_points,dtype=float); dst=np.asarray(target_points,dtype=float)
    if src.shape != dst.shape or src.ndim != 2 or src.shape[1] != 3:
        raise ValueError('Point arrays must have matching Nx3 shapes.')
    src_centroid=src.mean(axis=0); dst_centroid=dst.mean(axis=0)
    covariance=(src-src_centroid).T @ (dst-dst_centroid)
    u,_,vt=np.linalg.svd(covariance)
    correction=np.eye(3); correction[2,2]=np.linalg.det(vt.T @ u.T)
    rotation=vt.T @ correction @ u.T
    translation=dst_centroid-rotation @ src_centroid
    transformed=(rotation @ src.T).T+translation
    residuals=np.linalg.norm(transformed-dst,axis=1)
    return rotation,translation,residuals

def _point_pattern_is_3d(points, eps=1e-7):
    import numpy as np
    p=np.asarray(points,dtype=float)
    if len(p)<3: return False
    centered=p-p.mean(axis=0)
    return int(np.linalg.matrix_rank(centered,tol=eps)) >= 2

@app.post('/v1/fitment/solve-connection')
async def solve_component_connection(payload: dict = Body(...)):
    """Propose a rigid placement from two sets of human-confirmed hole centres.

    The source component is transformed into the target component's coordinate frame.
    This is a geometric placement proposal only; it does not certify contact or strength.
    """
    import itertools
    import numpy as np
    a=payload.get('target') or {}; b=payload.get('source') or {}
    holes_a=a.get('holes') or []; holes_b=b.get('holes') or []
    diameter_tol=float(payload.get('diameter_tolerance_mm',0.15))
    fit_tol=float(payload.get('fit_tolerance_mm',0.25))
    if not (0 <= diameter_tol <= 5 and 0 <= fit_tol <= 10):
        raise HTTPException(422,'Tolerances must be between 0 and 5 mm (diameter) and 0 and 10 mm (fit).')
    if len(holes_a)!=len(holes_b) or len(holes_a)<3:
        raise HTTPException(422,'Select interfaces with the same number of at least three confirmed mounting holes.')
    if len(holes_a)>8:
        raise HTTPException(422,'This solver supports up to eight confirmed holes per interface. Split larger patterns into smaller interfaces.')
    try:
        pa=np.asarray([h['center_mm'] for h in holes_a],dtype=float)
        pb=np.asarray([h['center_mm'] for h in holes_b],dtype=float)
        da=np.asarray([float(h['diameter_mm']) for h in holes_a])
        db=np.asarray([float(h['diameter_mm']) for h in holes_b])
        if pa.shape!=(len(holes_a),3) or pb.shape!=(len(holes_b),3) or not np.isfinite(pa).all() or not np.isfinite(pb).all():
            raise ValueError('Every hole requires a finite centre_mm [x,y,z].')
        if not np.isfinite(da).all() or not np.isfinite(db).all() or np.any(da<=0) or np.any(db<=0):
            raise ValueError('Every hole requires a positive finite diameter_mm.')
    except (KeyError,TypeError,ValueError) as exc:
        raise HTTPException(422,f'Invalid confirmed hole data: {str(exc)[:180]}')
    if not _point_pattern_is_3d(pa) or not _point_pattern_is_3d(pb):
        raise HTTPException(422,'Hole centres must contain at least three non-collinear points to determine a stable rigid placement.')
    # Enumerate only diameter-compatible correspondences, then choose the lowest rigid-fit residual.
    best=None; checked=0
    for perm in itertools.permutations(range(len(holes_b))):
        if any(abs(da[i]-db[perm[i]])>diameter_tol for i in range(len(holes_a))):
            continue
        checked+=1
        try:
            rotation,translation,residuals=_fit_rigid_transform(pb[list(perm)],pa)
        except Exception:
            continue
        rms=float(np.sqrt(np.mean(residuals**2)))
        maximum=float(np.max(residuals))
        if best is None or (rms,maximum)<(best['rms'],best['maximum']):
            best={'permutation':perm,'rotation':rotation,'translation':translation,'residuals':residuals,'rms':rms,'maximum':maximum}
    if best is None:
        return {'status':'no_diameter_compatible_mapping','units':'mm','candidate_mappings_checked':checked,'notes':['No one-to-one hole correspondence satisfies the diameter tolerance.']}
    R=best['rotation']; t=best['translation']
    matrix=np.eye(4); matrix[:3,:3]=R; matrix[:3,3]=t
    # Face normals are optional user-confirmed data. Compare after applying the solved rotation.
    face_check=None
    na=(a.get('mounting_face') or {}).get('normal'); nb=(b.get('mounting_face') or {}).get('normal')
    if na is not None and nb is not None:
        na=np.asarray(na,dtype=float); nb=np.asarray(nb,dtype=float)
        if na.shape==(3,) and nb.shape==(3,) and np.linalg.norm(na)>1e-9 and np.linalg.norm(nb)>1e-9:
            na=na/np.linalg.norm(na); transformed=R @ (nb/np.linalg.norm(nb))
            face_check={'target_normal':na.round(7).tolist(),'transformed_source_normal':transformed.round(7).tolist(),'dot_product':round(float(np.dot(na,transformed)),7),'opposed_within_5_degrees':bool(float(np.dot(na,transformed))<=-math.cos(math.radians(5))),'interpretation':'Normals should generally oppose for two contacting faces; confirm face orientation in the source CAD.'}
    matches=[]
    for i,j in enumerate(best['permutation']):
        matches.append({'target_hole_index':i,'source_hole_index':j,'target_diameter_mm':round(float(da[i]),5),'source_diameter_mm':round(float(db[j]),5),'diameter_deviation_mm':round(abs(float(da[i]-db[j])),5),'residual_mm':round(float(best['residuals'][i]),6)})
    within=best['maximum']<=fit_tol
    return {
        'status':'placement_solution_within_tolerance' if within else 'placement_solution_outside_tolerance',
        'units':'mm','source_to_target_transform':{'rotation_matrix_3x3':R.round(10).tolist(),'translation_mm':t.round(6).tolist(),'homogeneous_matrix_4x4':matrix.round(10).tolist()},
        'fit':{'rms_residual_mm':round(best['rms'],6),'maximum_residual_mm':round(best['maximum'],6),'fit_tolerance_mm':fit_tol,'within_tolerance':within,'matched_holes':len(matches),'candidate_mappings_checked':checked},
        'hole_correspondence':matches,'mounting_face_check':face_check,
        'notes':['The transform maps the source component coordinate frame into the target component coordinate frame.','A proper rigid rotation (determinant +1) and translation are solved; scale is never changed.','Hole centres must be confirmed by a user and expressed in millimetres in their respective component coordinate frames.','The fit is based on hole centres and diameters. It does not prove face contact, bolt access, thread engagement, edge distance, material suitability, structural capacity, weld strength, tolerance stack-up or code compliance.','Review the proposed transform and actual solids in a CAD application; obtain qualified engineering approval before fabrication.']
    }

# Milestone 29: nominal fastener / hardware dimensional fitment screening.
class HardwareFitmentRequest(BaseModel):
    hole_diameter_mm: float = Field(gt=0, le=500)
    fastener_shank_diameter_mm: float = Field(gt=0, le=200)
    head_diameter_mm: float | None = Field(default=None, gt=0, le=500)
    washer_outer_diameter_mm: float | None = Field(default=None, gt=0, le=1000)
    plate_thickness_mm: float | None = Field(default=None, gt=0, le=10000)
    fastener_length_mm: float | None = Field(default=None, gt=0, le=10000)
    nominal_radial_clearance_min_mm: float = Field(default=0.25, ge=0, le=10)
    nominal_radial_clearance_max_mm: float = Field(default=1.0, ge=0, le=20)

@app.post('/v1/fitment/check-hardware')
def check_hardware_fitment(req: HardwareFitmentRequest):
    """Dimensional screening only; no grade, capacity, embedment or code approval."""
    if req.nominal_radial_clearance_max_mm < req.nominal_radial_clearance_min_mm:
        raise HTTPException(422, 'Maximum radial clearance must be >= minimum radial clearance.')
    radial=(req.hole_diameter_mm-req.fastener_shank_diameter_mm)/2
    coverage=None
    bearing_status='not_checked'
    bearing_diameter=req.washer_outer_diameter_mm or req.head_diameter_mm
    if bearing_diameter is not None:
        coverage=(bearing_diameter-req.hole_diameter_mm)/2
        bearing_status='nominal_coverage' if coverage>0 else 'insufficient_nominal_coverage'
    length_projection=None
    if req.plate_thickness_mm is not None and req.fastener_length_mm is not None:
        length_projection=req.fastener_length_mm-req.plate_thickness_mm
    clearance_status='too_tight' if radial<req.nominal_radial_clearance_min_mm else ('within_user_range' if radial<=req.nominal_radial_clearance_max_mm else 'loose')
    return {
      'status':'dimensional_screen_complete','units':'mm',
      'hole_diameter_mm':req.hole_diameter_mm,'fastener_shank_diameter_mm':req.fastener_shank_diameter_mm,
      'radial_clearance_mm':round(radial,4),'diametral_clearance_mm':round(radial*2,4),
      'clearance_status':clearance_status,
      'user_clearance_range_mm':{'minimum_radial':req.nominal_radial_clearance_min_mm,'maximum_radial':req.nominal_radial_clearance_max_mm},
      'bearing_surface':{'outer_diameter_mm':bearing_diameter,'radial_coverage_beyond_hole_mm':round(coverage,4) if coverage is not None else None,'status':bearing_status},
      'length_screen':{'fastener_length_mm':req.fastener_length_mm,'plate_thickness_mm':req.plate_thickness_mm,'nominal_projection_mm':round(length_projection,4) if length_projection is not None else None,'status':'projection_only_not_thread_engagement' if length_projection is not None else 'not_checked'},
      'limitations':['Uses nominal dimensions supplied by the user or catalog; verify supplier drawings and actual tolerances.','Does not check thread pitch/class, nut engagement, grip stack, washer thickness, countersink/counterbore geometry, anchor embedment or substrate suitability.','Does not assess bolt grade, preload, shear/tension/bearing/tear-out capacity, fatigue, corrosion compatibility, installation torque or code compliance.','A positive washer coverage value is only a diameter comparison; it does not establish adequate bearing strength.','This result is not a fastener specification, engineering approval or manufacturing release. Obtain qualified engineering review.'],
      'manufacturing_release_allowed':False
    }
