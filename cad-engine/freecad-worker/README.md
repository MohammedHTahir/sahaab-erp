# Sahaab FreeCAD Engine and Worker

This engine is developed alongside the existing CadQuery service. It does not replace or modify `cad-service/`.

## Runtime and engine scope

- FreeCAD 1.1.4 Linux x86_64 AppImage, pinned by SHA-256.
- Headless FreeCAD command line. The worker does not expose an HTTP listener.
- Python 3.12 worker/test environment; FreeCAD's bundled Python runtime is separate.
- All dimensions are in millimetres.
- First supported geometry family: straight staircase.
- Native outputs: editable FreeCAD document (`.FCStd`), STEP assembly and per-component browser preview JSON.

The initial generator creates separate PartDesign bodies/features for timber treads, individual supports or side stringers, glass panels and handrails. Current support, glass and handrail solids are geometric placeholders, not approved company manufacturing profiles.

The macro validates the spec again inside FreeCAD, recomputes and checks positive-volume solids, writes FCStd and STEP, tessellates every component and reopens the FCStd file to verify its saved bodies. The integration tests run inside the pinned FreeCAD image.

## Secure background job architecture

The browser never calls FreeCAD directly and the FreeCAD container does not accept user HTTP requests.

1. The authenticated Next.js route verifies the Supabase user, organization membership and optional project ownership using the user's session/RLS.
2. The route validates a straight-stair design spec, enforces a 32 KiB request limit and inserts a job into `freecad_generation_jobs`. An organization-scoped idempotency key prevents accidental duplicate submissions.
3. The private worker polls the `claim_next_freecad_job` SECURITY DEFINER RPC. The database claims jobs atomically with `FOR UPDATE SKIP LOCKED` and a 10-minute lease.
4. The worker revalidates the spec and lease, runs a fixed FreeCAD macro in an isolated temporary directory with a 240-second process timeout, validates the FCStd/STEP/preview outputs and uploads them to the private `freecad-artifacts` bucket.
5. Database admission control allows at most five queued/processing jobs per workspace and twenty submissions per rolling ten-minute window. Per-workspace advisory locks make these limits safe under simultaneous requests.
6. The worker marks the job completed or failed through worker-only RPCs. Expired leases can be reclaimed; a job stops after three attempts.
7. An authenticated status route reads jobs under organization RLS and creates 5-minute signed download links only for completed artifacts.

Artifact object paths are fixed to `<organization UUID>/<job UUID>/<fixed filename>`. Browser users may read only artifacts in their own organization; they cannot upload, overwrite or delete CAD outputs. The service-role key exists only in the private worker environment and must never be set as a `NEXT_PUBLIC_*` variable.

## Database setup

Apply `supabase/migrations/202611050002_freecad_generation_jobs.sql` to the Sahaab Supabase project before deploying the worker or calling the new API. It creates the durable jobs table, RLS policies, service-role-only claim/complete/fail RPCs and private Storage bucket. The migration is not applied automatically by this repository change.

The Next.js application uses its existing `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` settings. No service-role secret is required by Vercel for these routes.

## API

Submit:

```http
POST /api/freecad/jobs
Content-Type: application/json
```

```json
{
  "organization_id": "YOUR-ORGANIZATION-UUID",
  "project_id": null,
  "idempotency_key": "design-123-revision-1",
  "design_spec": {
    "support_system": "individual_supports",
    "glass": "both",
    "floor_height": 3000,
    "horizontal_run": 4200,
    "width": 1000,
    "risers": 15,
    "goings": 14,
    "tread_depth": 280,
    "tread_thickness": 40
  }
}
```

A new job returns HTTP 202 with its ID and queued status. Repeating the same key and same design returns the existing job; reusing the key with a different design returns HTTP 409. A full workspace queue or rolling-window rate cap returns HTTP 429.

Read status and signed download links:

```http
GET /api/freecad/jobs/YOUR-JOB-UUID
```

The job status is `queued`, `processing`, `completed` or `failed`. The API does not return private storage paths as public URLs; completed downloads are short-lived signed links.

## Deploying the worker on Render

The root `render.yaml` adds a separate `sahaab-freecad-worker` background worker next to the existing `sahaab-cad-service` web service. Set these two secrets in the worker's Render environment:

- `SUPABASE_URL`: project HTTPS URL.
- `SUPABASE_SERVICE_ROLE_KEY`: service-role key from Supabase. Keep this private and worker-only.

The rest of the worker settings are supplied in `render.yaml`. Deploy the migration first, then deploy the worker. The existing CadQuery service remains independently configured and unchanged.

## Build and test

From the repository root:

```bash
docker build -t sahaab-freecad-engine ./cad-service-freecad
docker run --rm sahaab-freecad-engine
```

The image's default command runs the Python unit tests and the five real FreeCAD integration cases. The worker's HTTP/RPC client, retry paths, artifact validation and queue polling are tested with isolated fakes; the CI workflow also executes the SQL migration against a temporary PostgreSQL fixture.

For a local direct test with FreeCAD installed:

```bash
FREECADCMD=/path/to/FreeCADCmd python -m pytest -q cad-service-freecad/tests
```

## Current limitations and production gate

- Only straight stairs are supported. L, U and spiral layouts are not yet implemented by this engine.
- Original source assemblies support per-component X/Y/Z translation offsets (millimetres). Offsets are applied to each source object's native FreeCAD Placement and included in FCStd, STEP and browser preview outputs.
- Axis-aligned, single-solid box components with six planar faces can be resized by X/Y/Z dimensions in millimetres. The importer verifies topology before allowing this operation, applies a native BRep transform, stores the requested dimensions as FCStd properties, and regenerates STEP and preview geometry.
- Non-box geometry (including spiral wedge treads and slotted mounting plates) remains protected from generic resizing. These parts require dedicated feature reconstruction before their dimensions can be safely edited. This is geometry-level resizing, not yet a fully constrained PartDesign feature-history model.
- M94 adds persistent FreeCAD feature-proxy prototypes for faceted wedge treads and slotted mounting plates. Their profile parameters are native document properties and recompute regenerates a separate candidate BRep. The original source object remains untouched. CI verifies parameter edits, FCStd save/reopen, post-reopen recompute and STEP export. These candidates are not yet created automatically by the source importer and are not yet exposed in the browser UI.\n- Profiles are geometric placeholders, not engineering-approved fabrication components.
- This first runtime is x86_64 only; ARM64 needs a separately tested runtime.
- The worker currently processes one job at a time per process. Multiple replicas can safely claim independent jobs through the database queue.
- Concurrency under real deployment load, worker kill/restart recovery, signed downloads against the live Supabase project and object cleanup after partial uploads still need deployment-level verification.
- No arbitrary user/AI Python or macro is executed.
- Generated geometry is concept geometry and must be reviewed by a qualified engineer before fabrication.

Do not treat this milestone as a customer-ready manufacturing CAD release until real company profiles, engineering dimensions, tolerances, connection details and code/compliance checks are approved and validated.
