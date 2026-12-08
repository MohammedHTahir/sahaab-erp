import json
import subprocess
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import worker
from design_spec import DEFAULT_STRAIGHT_SPEC, validate_design_spec


ORG_ID = "00000000-0000-4000-8000-000000000001"
JOB_ID = "00000000-0000-4000-8000-000000000002"
WORKER_ID = "worker-test-01"


class FakeSupabase:
    def __init__(self):
        self.uploads = []
        self.rpc_calls = []

    def upload_file(self, remote_path, local_path, content_type):
        self.uploads.append((remote_path, local_path.read_bytes(), content_type))

    def rpc(self, name, payload):
        self.rpc_calls.append((name, payload))
        return None


def settings(**overrides):
    values = dict(
        supabase_url="https://example.supabase.co",
        service_role_key="service-role-test-key",
        freecad_command="/opt/sahaab/scripts/freecadcmd.sh",
        poll_interval_seconds=1,
        lease_seconds=600,
        freecad_timeout_seconds=240,
        http_timeout_seconds=10,
        worker_id=WORKER_ID,
    )
    values.update(overrides)
    return worker.Settings(**values)


def job(spec=None):
    spec_payload = spec if spec is not None else dict(DEFAULT_STRAIGHT_SPEC)
    try:
        normalized = validate_design_spec(spec_payload)
    except ValueError:
        normalized = validate_design_spec(DEFAULT_STRAIGHT_SPEC)
    return {
        "id": JOB_ID,
        "organization_id": ORG_ID,
        "status": "processing",
        "worker_id": WORKER_ID,
        "design_spec": spec_payload,
        "design_spec_sha256": worker._canonical_spec_hash(normalized),
    }


def create_output_files(output_dir: Path, spec: dict):
    with zipfile.ZipFile(output_dir / "sahaab-straight-stair.FCStd", "w") as archive:
        archive.writestr("Document.xml", "<Document/>")

    (output_dir / "sahaab-straight-stair.step").write_text(
        "ISO-10303-21;\nHEADER;\n" + ("/*Sahaab test exchange file*/\n" * 8) + "ENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n",
        encoding="ascii",
    )

    preview = {
        "schema": "sahaab.cad-preview.v1",
        "design_spec": spec,
        "component_count": 1,
        "components": [{
            "id": "tread-001",
            "role": "tread",
            "editable_dimensions": True,
            "dimensions_mm": {"x": 100, "y": 200, "z": 30},
            "volume_mm3": 1000.0,
            "bounding_box_mm": {"x": 1, "y": 1, "z": 1},
            "vertices_mm": [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
            "triangles": [[0, 1, 2]],
        }],
    }
    (output_dir / "sahaab-straight-stair.preview.json").write_text(
        json.dumps(preview), encoding="utf-8"
    )
    (output_dir / "result.json").write_text(
        json.dumps({"status": "ok", "component_count": 1}), encoding="utf-8"
    )


def test_settings_rejects_lease_shorter_than_execution_timeout(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "secret")
    monkeypatch.setenv("FREECAD_TIMEOUT_SECONDS", "240")
    monkeypatch.setenv("FREECAD_JOB_LEASE_SECONDS", "300")
    with pytest.raises(RuntimeError, match="lease at least"):
        worker.Settings.from_env()


def test_validate_outputs_accepts_valid_fcstd_step_and_preview(tmp_path):
    spec = validate_design_spec(DEFAULT_STRAIGHT_SPEC)
    create_output_files(tmp_path, spec)

    outputs = worker._validate_outputs(tmp_path, spec)

    assert set(outputs) == {"fcstd", "step", "preview"}
    assert outputs["fcstd"].is_file()
    assert outputs["step"].is_file()
    assert outputs["preview"].is_file()


def test_validate_outputs_rejects_invalid_step_header(tmp_path):
    spec = validate_design_spec(DEFAULT_STRAIGHT_SPEC)
    create_output_files(tmp_path, spec)
    (tmp_path / "sahaab-straight-stair.step").write_text("not a STEP file" + (" " * 256), encoding="utf-8")

    with pytest.raises(worker.WorkerError, match="STEP file"):
        worker._validate_outputs(tmp_path, spec)


def test_successful_job_uploads_all_three_artifacts_and_completes(monkeypatch):
    client = FakeSupabase()
    spec = validate_design_spec(DEFAULT_STRAIGHT_SPEC)

    def fake_run(command, cwd, env, stdout, stderr, timeout, check):
        assert command[-1] == str(worker.MACRO_PATH)
        assert timeout == 240
        assert env["QT_QPA_PLATFORM"] == "offscreen"
        output_dir = Path(env["SAHAAB_OUTPUT_DIR"])
        create_output_files(output_dir, spec)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(worker.subprocess, "run", fake_run)
    subject = worker.FreeCADWorker(settings(), client)

    subject.process_job(job())

    assert [item[0].rsplit("/", 1)[-1] for item in client.uploads] == [
        "sahaab-straight-stair.FCStd",
        "sahaab-straight-stair.step",
        "sahaab-straight-stair.preview.json",
    ]
    assert len(client.uploads) == 3
    complete = [item for item in client.rpc_calls if item[0] == "complete_freecad_job"]
    assert len(complete) == 1
    payload = complete[0][1]
    assert payload["p_job_id"] == JOB_ID
    assert payload["p_worker_id"] == WORKER_ID
    assert payload["p_artifact_paths"] == {
        "fcstd": f"{ORG_ID}/{JOB_ID}/sahaab-straight-stair.FCStd",
        "step": f"{ORG_ID}/{JOB_ID}/sahaab-straight-stair.step",
        "preview": f"{ORG_ID}/{JOB_ID}/sahaab-straight-stair.preview.json",
    }
    assert not [item for item in client.rpc_calls if item[0] == "fail_freecad_job"]


def test_invalid_design_spec_is_reported_without_starting_freecad(monkeypatch):
    client = FakeSupabase()

    def unexpected_run(*args, **kwargs):
        pytest.fail("FreeCAD must not start for an invalid job specification.")

    monkeypatch.setattr(worker.subprocess, "run", unexpected_run)
    subject = worker.FreeCADWorker(settings(), client)

    subject.process_job(job({"floor_height": -1}))

    failed = [item for item in client.rpc_calls if item[0] == "fail_freecad_job"]
    assert len(failed) == 1
    assert failed[0][1]["p_error_code"] == "invalid_design_spec"
    assert failed[0][1]["p_retryable"] is False


def test_freecad_timeout_is_reported_as_retryable(monkeypatch):
    client = FakeSupabase()

    def timeout_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], timeout=240)

    monkeypatch.setattr(worker.subprocess, "run", timeout_run)
    subject = worker.FreeCADWorker(settings(), client)

    subject.process_job(job())

    failed = [item for item in client.rpc_calls if item[0] == "fail_freecad_job"]
    assert len(failed) == 1
    assert failed[0][1]["p_error_code"] == "freecad_timeout"
    assert failed[0][1]["p_retryable"] is True


def test_claim_poller_processes_only_claimed_jobs(monkeypatch):
    class ClaimClient(FakeSupabase):
        def rpc(self, name, payload):
            self.rpc_calls.append((name, payload))
            if name == "claim_next_freecad_job":
                return []
            return None

    client = ClaimClient()
    subject = worker.FreeCADWorker(settings(), client)

    assert subject.run_once() is False
    assert client.rpc_calls == [(
        "claim_next_freecad_job",
        {"p_worker_id": WORKER_ID, "p_lease_seconds": 600},
    )]


def test_job_ids_are_validated_before_artifact_paths_are_created():
    client = FakeSupabase()
    subject = worker.FreeCADWorker(settings(), client)
    bad_job = job()
    bad_job["id"] = "../../other-tenant"

    subject.process_job(bad_job)

    failed = [item for item in client.rpc_calls if item[0] == "fail_freecad_job"]
    assert len(failed) == 1
    assert failed[0][1]["p_error_code"] == "invalid_job_record"


def test_worker_rejects_a_job_claimed_by_another_worker(monkeypatch):
    client = FakeSupabase()
    subject = worker.FreeCADWorker(settings(), client)
    claimed_by_other = job()
    claimed_by_other["worker_id"] = "another-worker"

    def unexpected_run(*args, **kwargs):
        pytest.fail("A worker must not execute another worker's leased job.")

    monkeypatch.setattr(worker.subprocess, "run", unexpected_run)
    subject.process_job(claimed_by_other)

    failed = [item for item in client.rpc_calls if item[0] == "fail_freecad_job"]
    assert len(failed) == 1
    assert failed[0][1]["p_error_code"] == "job_lease_invalid"


def source_job(shape="l_shape"):
    spec = {"source_model": True, "shape": shape, "component_transforms": [], "component_dimensions": []}
    return {
        "id": JOB_ID,
        "organization_id": ORG_ID,
        "status": "processing",
        "worker_id": WORKER_ID,
        "job_type": "source_model",
        "stair_shape": shape,
        "design_spec": spec,
        "design_spec_sha256": worker._canonical_spec_hash(spec),
    }


def create_source_output_files(output_dir: Path, shape: str, preview_shape: str | None = None):
    stem = f"sahaab-{shape}-source"
    with zipfile.ZipFile(output_dir / f"{stem}.FCStd", "w") as archive:
        archive.writestr("Document.xml", "<Document/>")
    (output_dir / f"{stem}.step").write_text(
        "ISO-10303-21;\\nHEADER;\\n" + ("/*Sahaab source test*/\\n" * 8) + "ENDSEC;\\nDATA;\\nENDSEC;\\nEND-ISO-10303-21;\\n",
        encoding="ascii",
    )
    preview = {
        "schema": "sahaab.cad-preview.v1",
        "source_model": f"Stair_Concept_{shape}.FCStd",
        "stair_shape": preview_shape or shape,
        "design_spec": {"source_model": True, "shape": shape, "component_transforms": [], "component_dimensions": []},
        "component_count": 1,
        "components": [{
            "id": f"{shape}-tread-001",
            "role": "tread",
            "volume_mm3": 1000.0,
            "bounding_box_mm": {"x": 100, "y": 200, "z": 30},
            "vertices_mm": [[0, 0, 0], [100, 0, 0], [0, 200, 0]],
            "triangles": [[0, 1, 2]],
        }],
        "engineering_status": "reference_geometry_requires_professional_review",
    }
    (output_dir / f"{stem}.preview.json").write_text(json.dumps(preview), encoding="utf-8")
    (output_dir / "result.json").write_text(json.dumps({"status": "ok"}), encoding="utf-8")


def test_source_model_job_uses_allowlisted_importer_and_shape_artifact_names(monkeypatch):
    client = FakeSupabase()
    shape = "l_shape"

    def fake_run(command, cwd, env, stdout, stderr, timeout, check):
        assert command[-1].endswith("import_source_model.FCMacro")
        assert env["SAHAAB_SOURCE_DIR"] == "/opt/sahaab/reference-models"
        assert env["SAHAAB_STAIR_SHAPE"] == shape
        assert Path(env["SAHAAB_SPEC_PATH"]).is_file()
        output_dir = Path(env["SAHAAB_OUTPUT_DIR"])
        create_source_output_files(output_dir, shape)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(worker.subprocess, "run", fake_run)
    subject = worker.FreeCADWorker(settings(), client)
    subject.process_job(source_job(shape))

    names = [item[0].rsplit("/", 1)[-1] for item in client.uploads]
    assert names == [
        f"sahaab-{shape}-source.FCStd",
        f"sahaab-{shape}-source.step",
        f"sahaab-{shape}-source.preview.json",
    ]
    complete = [payload for name, payload in client.rpc_calls if name == "complete_freecad_job"]
    assert len(complete) == 1
    assert complete[0]["p_artifact_paths"]["fcstd"].endswith(f"sahaab-{shape}-source.FCStd")


def test_source_model_worker_accepts_native_profile_edits(monkeypatch):
    client = FakeSupabase()
    subject_job = source_job("spiral")
    subject_job["design_spec"]["component_profiles"] = [{
        "component_id": "stair-concept-spiral-wedge-tread-001",
        "kind": "wedge",
        "parameters": {"outer_radius_mm": 1350, "thickness_mm": 42},
    }]
    subject_job["design_spec_sha256"] = worker._canonical_spec_hash(subject_job["design_spec"])

    def fake_run(command, cwd, env, stdout, stderr, timeout, check):
        spec = json.loads(Path(env["SAHAAB_SPEC_PATH"]).read_text(encoding="utf-8"))
        assert spec["component_profiles"][0]["parameters"]["outer_radius_mm"] == 1350
        output_dir = Path(env["SAHAAB_OUTPUT_DIR"])
        create_source_output_files(output_dir, "spiral")
        preview_path = output_dir / "sahaab-spiral-source.preview.json"
        preview = json.loads(preview_path.read_text(encoding="utf-8"))
        preview["design_spec"] = spec
        preview_path.write_text(json.dumps(preview), encoding="utf-8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(worker.subprocess, "run", fake_run)
    worker.FreeCADWorker(settings(), client).process_job(subject_job)
    assert len([item for item in client.rpc_calls if item[0] == "complete_freecad_job"]) == 1


def test_source_model_worker_rejects_unsafe_native_profile_edits(monkeypatch):
    client = FakeSupabase()
    subject_job = source_job("spiral")
    subject_job["design_spec"]["component_profiles"] = [{
        "component_id": "spiral-wedge-001",
        "kind": "wedge",
        "parameters": {"outer_radius_mm": 1},
    }]
    subject_job["design_spec_sha256"] = worker._canonical_spec_hash(subject_job["design_spec"])
    monkeypatch.setattr(worker.subprocess, "run", lambda *args, **kwargs: pytest.fail("Invalid profile edits must not start FreeCAD."))
    worker.FreeCADWorker(settings(), client).process_job(subject_job)
    failed = [payload for name, payload in client.rpc_calls if name == "fail_freecad_job"]
    assert len(failed) == 1
    assert failed[0]["p_error_code"] == "invalid_component_profile"


def test_source_model_worker_rejects_unlisted_shape_without_running_freecad(monkeypatch):
    client = FakeSupabase()
    invalid = source_job("custom_macro")
    monkeypatch.setattr(
        worker.subprocess, "run",
        lambda *args, **kwargs: pytest.fail("Unlisted source shapes must never start FreeCAD."),
    )
    worker.FreeCADWorker(settings(), client).process_job(invalid)
    failed = [payload for name, payload in client.rpc_calls if name == "fail_freecad_job"]
    assert len(failed) == 1
    assert failed[0]["p_error_code"] == "invalid_stair_shape"
    assert failed[0]["p_retryable"] is False


def test_source_model_worker_accepts_legacy_source_spec(monkeypatch):
    client = FakeSupabase()
    subject_job = source_job("straight")
    subject_job["design_spec"] = {"source_model": True, "shape": "straight"}
    subject_job["design_spec_sha256"] = worker._canonical_spec_hash(subject_job["design_spec"])

    def fake_run(command, cwd, env, stdout, stderr, timeout, check):
        spec = json.loads(Path(env["SAHAAB_SPEC_PATH"]).read_text(encoding="utf-8"))
        assert set(spec) == {"source_model", "shape"}
        output_dir = Path(env["SAHAAB_OUTPUT_DIR"])
        create_source_output_files(output_dir, "straight")
        preview_path = output_dir / "sahaab-straight-source.preview.json"
        preview = json.loads(preview_path.read_text(encoding="utf-8"))
        preview["design_spec"] = spec
        preview_path.write_text(json.dumps(preview), encoding="utf-8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(worker.subprocess, "run", fake_run)
    worker.FreeCADWorker(settings(), client).process_job(subject_job)
    assert len([item for item in client.rpc_calls if item[0] == "complete_freecad_job"]) == 1


def test_source_model_worker_accepts_valid_component_dimensions(monkeypatch):
    client = FakeSupabase()
    subject_job = source_job("straight")
    subject_job["design_spec"]["component_dimensions"] = [{
        "component_id": "straight-tread-001",
        "size_mm": [320, 1100, 45],
    }]
    subject_job["design_spec_sha256"] = worker._canonical_spec_hash(subject_job["design_spec"])

    def fake_run(command, cwd, env, stdout, stderr, timeout, check):
        spec = json.loads(Path(env["SAHAAB_SPEC_PATH"]).read_text(encoding="utf-8"))
        assert spec["component_dimensions"][0]["size_mm"] == [320, 1100, 45]
        output_dir = Path(env["SAHAAB_OUTPUT_DIR"])
        create_source_output_files(output_dir, "straight")
        preview_path = output_dir / "sahaab-straight-source.preview.json"
        preview = json.loads(preview_path.read_text(encoding="utf-8"))
        preview["design_spec"] = spec
        preview_path.write_text(json.dumps(preview), encoding="utf-8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(worker.subprocess, "run", fake_run)
    worker.FreeCADWorker(settings(), client).process_job(subject_job)
    assert len([item for item in client.rpc_calls if item[0] == "complete_freecad_job"]) == 1


def test_source_model_worker_rejects_out_of_range_component_dimensions(monkeypatch):
    client = FakeSupabase()
    invalid = source_job("straight")
    invalid["design_spec"]["component_dimensions"] = [{
        "component_id": "straight-tread-001",
        "size_mm": [320, 1100, 10001],
    }]
    invalid["design_spec_sha256"] = worker._canonical_spec_hash(invalid["design_spec"])
    monkeypatch.setattr(
        worker.subprocess, "run",
        lambda *args, **kwargs: pytest.fail("Invalid dimensions must never start FreeCAD."),
    )
    worker.FreeCADWorker(settings(), client).process_job(invalid)
    failed = [payload for name, payload in client.rpc_calls if name == "fail_freecad_job"]
    assert len(failed) == 1
    assert failed[0]["p_error_code"] == "invalid_component_dimension"


def test_source_model_worker_rejects_preview_shape_mismatch(monkeypatch):
    client = FakeSupabase()
    shape = "spiral"

    def fake_run(command, cwd, env, stdout, stderr, timeout, check):
        output_dir = Path(env["SAHAAB_OUTPUT_DIR"])
        create_source_output_files(output_dir, shape, preview_shape="u_shape")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(worker.subprocess, "run", fake_run)
    worker.FreeCADWorker(settings(), client).process_job(source_job(shape))
    failed = [payload for name, payload in client.rpc_calls if name == "fail_freecad_job"]
    assert len(failed) == 1
    assert failed[0]["p_error_code"] == "preview_invalid"
