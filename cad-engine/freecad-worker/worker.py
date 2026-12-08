"""Durable FreeCAD job poller for Sahaab.

The worker only accepts database jobs claimed through the service-role RPC.
It never accepts HTTP requests or executes user-supplied scripts.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import shlex
import signal
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

ENGINE_DIR = Path(__file__).resolve().parent / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from design_spec import DesignSpecError, validate_design_spec  # noqa: E402

LOGGER = logging.getLogger("sahaab.freecad.worker")
MACRO_PATH = Path(__file__).resolve().parent / "engine" / "build_straight.FCMacro"
BUCKET = "freecad-artifacts"
ARTIFACTS = {
    "fcstd": ("sahaab-straight-stair.FCStd", "application/zip", 50 * 1024 * 1024),
    "step": ("sahaab-straight-stair.step", "application/step", 50 * 1024 * 1024),
    "preview": ("sahaab-straight-stair.preview.json", "application/json", 25 * 1024 * 1024),
}


class WorkerError(RuntimeError):
    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class SupabaseError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    service_role_key: str
    freecad_command: str
    poll_interval_seconds: float = 5.0
    lease_seconds: int = 600
    freecad_timeout_seconds: int = 240
    http_timeout_seconds: int = 45
    worker_id: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
        key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        command = os.environ.get("FREECADCMD", "/opt/sahaab/scripts/freecadcmd.sh").strip()
        parsed_url = urlparse(url)
        local_hosts = {"localhost", "127.0.0.1", "::1"}
        if (
            not parsed_url.hostname
            or parsed_url.username
            or parsed_url.password
            or not (
                parsed_url.scheme == "https"
                or (parsed_url.scheme == "http" and parsed_url.hostname in local_hosts)
            )
        ):
            raise RuntimeError("SUPABASE_URL must be HTTPS (HTTP is allowed only for localhost development).")
        if not key:
            raise RuntimeError("SUPABASE_SERVICE_ROLE_KEY is required by the private worker.")
        if not command:
            raise RuntimeError("FREECADCMD must not be empty.")

        poll = float(os.environ.get("FREECAD_POLL_INTERVAL_SECONDS", "5"))
        lease = int(os.environ.get("FREECAD_JOB_LEASE_SECONDS", "600"))
        timeout = int(os.environ.get("FREECAD_TIMEOUT_SECONDS", "240"))
        http_timeout = int(os.environ.get("SUPABASE_HTTP_TIMEOUT_SECONDS", "45"))
        if not 1 <= poll <= 60:
            raise RuntimeError("FREECAD_POLL_INTERVAL_SECONDS must be between 1 and 60.")
        if not 120 <= lease <= 900:
            raise RuntimeError("FREECAD_JOB_LEASE_SECONDS must be between 120 and 900.")
        if not 30 <= timeout <= 300 or lease < timeout + 120:
            raise RuntimeError("FreeCAD timeout must be 30–300 seconds and the lease at least 120 seconds longer.")
        if not 5 <= http_timeout <= 120:
            raise RuntimeError("SUPABASE_HTTP_TIMEOUT_SECONDS must be between 5 and 120.")

        return cls(
            supabase_url=url,
            service_role_key=key,
            freecad_command=command,
            poll_interval_seconds=poll,
            lease_seconds=lease,
            freecad_timeout_seconds=timeout,
            http_timeout_seconds=http_timeout,
            worker_id=f"freecad-{uuid.uuid4()}",
        )


class SupabaseRest:
    """Small service-role client limited to RPC and Storage REST operations."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def _request(
        self,
        method: str,
        url: str,
        payload: dict[str, Any] | None = None,
        data: bytes | None = None,
        content_type: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        body = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("utf-8") if payload is not None else data
        request = Request(url, data=body, method=method)
        request.add_header("apikey", self.settings.service_role_key)
        request.add_header("Authorization", f"Bearer {self.settings.service_role_key}")
        request.add_header("Accept", "application/json")
        if payload is not None:
            request.add_header("Content-Type", "application/json")
        elif content_type:
            request.add_header("Content-Type", content_type)
        for name, value in (extra_headers or {}).items():
            request.add_header(name, value)

        try:
            with urlopen(request, timeout=self.settings.http_timeout_seconds) as response:
                raw = response.read()
                if not raw:
                    return None
                try:
                    return json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return raw
        except HTTPError as exc:
            detail = exc.read(2048).decode("utf-8", errors="replace")
            retryable = exc.code == 429 or exc.code >= 500
            raise SupabaseError(
                f"Supabase returned HTTP {exc.code}{' (retryable)' if retryable else ''}: {detail[:500]}"
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise SupabaseError(f"Supabase request failed: {type(exc).__name__}") from exc

    def rpc(self, name: str, payload: dict[str, Any]) -> Any:
        url = f"{self.settings.supabase_url}/rest/v1/rpc/{quote(name, safe='')}"
        return self._request("POST", url, payload=payload)

    def upload_file(self, remote_path: str, local_path: Path, content_type: str) -> None:
        encoded = "/".join(quote(segment, safe="") for segment in remote_path.split("/"))
        url = f"{self.settings.supabase_url}/storage/v1/object/{BUCKET}/{encoded}"
        self._request(
            "POST",
            url,
            data=local_path.read_bytes(),
            content_type=content_type,
            extra_headers={"x-upsert": "true"},
        )


def _safe_uuid(value: Any, field: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise WorkerError("invalid_job_record", f"Claimed job has an invalid {field}.") from exc


def _canonical_spec_hash(spec: dict[str, Any]) -> str:
    # Match the Next.js route's stable JSON: sorted keys and integer-valued
    # floats rendered without a trailing .0.
    canonical = {
        key: int(value) if isinstance(value, float) and value.is_integer() else value
        for key, value in spec.items()
    }
    encoded = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate_outputs(output_dir: Path, expected_spec: dict[str, Any] | None, artifacts: dict[str, tuple[str, str, int]] = ARTIFACTS) -> dict[str, Path]:
    result_file = output_dir / "result.json"
    if not result_file.is_file() or result_file.stat().st_size > 64 * 1024:
        raise WorkerError("engine_output_invalid", "FreeCAD did not produce a valid result manifest.", True)
    try:
        result = json.loads(result_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WorkerError("engine_output_invalid", "FreeCAD result manifest could not be read.", True) from exc
    if not isinstance(result, dict) or result.get("status") != "ok":
        raise WorkerError("engine_output_invalid", "FreeCAD reported an unsuccessful generation.", True)

    paths: dict[str, Path] = {}
    for key, (filename, _content_type, max_bytes) in artifacts.items():
        path = output_dir / filename
        if not path.is_file():
            raise WorkerError("engine_output_invalid", f"FreeCAD did not produce the {key} artifact.", True)
        size = path.stat().st_size
        if size < 128 or size > max_bytes:
            raise WorkerError("artifact_size_invalid", f"The generated {key} artifact has an invalid size.")
        paths[key] = path

    fcstd = paths["fcstd"]
    if not zipfile.is_zipfile(fcstd):
        raise WorkerError("fcstd_invalid", "The generated FreeCAD document is not a valid FCStd archive.", True)
    try:
        with zipfile.ZipFile(fcstd) as archive:
            if not any(name.endswith("Document.xml") for name in archive.namelist()):
                raise WorkerError("fcstd_invalid", "The FreeCAD document is missing its native document data.", True)
    except (OSError, zipfile.BadZipFile) as exc:
        raise WorkerError("fcstd_invalid", "The generated FreeCAD document could not be inspected.", True) from exc

    try:
        with paths["step"].open("rb") as stream:
            header = stream.read(256)
    except OSError as exc:
        raise WorkerError("step_invalid", "The generated STEP file could not be read.", True) from exc
    if b"ISO-10303-21" not in header:
        raise WorkerError("step_invalid", "The generated STEP file does not have a valid exchange-file header.", True)

    try:
        preview = json.loads(paths["preview"].read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WorkerError("preview_invalid", "The generated browser preview is not valid JSON.", True) from exc
    if (
        not isinstance(preview, dict)
        or preview.get("schema") != "sahaab.cad-preview.v1"
        or (expected_spec is not None and preview.get("design_spec") != expected_spec)
        or not isinstance(preview.get("components"), list)
        or not preview["components"]
        or preview.get("component_count") != len(preview["components"])
    ):
        raise WorkerError("preview_invalid", "The generated browser preview does not match the requested design.", True)

    if len(preview["components"]) > 200:
        raise WorkerError("preview_invalid", "The preview contains too many components.", True)
    component_ids: set[str] = set()
    for component in preview["components"]:
        if not isinstance(component, dict):
            raise WorkerError("preview_invalid", "A preview component is malformed.", True)
        component_id = component.get("id")
        vertices = component.get("vertices_mm")
        triangles = component.get("triangles")
        volume = component.get("volume_mm3")
        bounds = component.get("bounding_box_mm")
        if (
            not isinstance(component_id, str)
            or not component_id
            or component_id in component_ids
            or not isinstance(component.get("role"), str)
            or isinstance(volume, bool)
            or not isinstance(volume, (int, float))
            or not math.isfinite(volume)
            or volume <= 0
            or not isinstance(vertices, list)
            or not vertices
            or not isinstance(triangles, list)
            or not triangles
            or not isinstance(bounds, dict)
        ):
            raise WorkerError("preview_invalid", "A preview component is missing valid mesh geometry.", True)
        component_ids.add(component_id)
        for vertex in vertices:
            if (
                not isinstance(vertex, list)
                or len(vertex) != 3
                or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in vertex)
            ):
                raise WorkerError("preview_invalid", "A preview component has invalid vertex coordinates.", True)
        for triangle in triangles:
            if (
                not isinstance(triangle, list)
                or len(triangle) != 3
                or any(isinstance(index, bool) or not isinstance(index, int) or index < 0 or index >= len(vertices) for index in triangle)
            ):
                raise WorkerError("preview_invalid", "A preview component has invalid triangle indices.", True)
        for axis in ("x", "y", "z"):
            size = bounds.get(axis)
            if isinstance(size, bool) or not isinstance(size, (int, float)) or not math.isfinite(size) or size <= 0:
                raise WorkerError("preview_invalid", "A preview component has invalid bounding dimensions.", True)

    return paths


class FreeCADWorker:
    def __init__(self, settings: Settings, client: SupabaseRest | Any):
        self.settings = settings
        self.client = client

    def _generate(self, job: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Path]]:
        if job.get("status") != "processing" or job.get("worker_id") != self.settings.worker_id:
            raise WorkerError("job_lease_invalid", "The worker does not hold the claimed job lease.")
        try:
            organization_id = _safe_uuid(job.get("organization_id"), "organization_id")
            job_id = _safe_uuid(job.get("id"), "id")
        except WorkerError:
            raise

        job_type = job.get("job_type", "parametric_straight")
        if job_type == "source_model":
            shape = job.get("stair_shape")
            if shape not in {"straight", "l_shape", "u_shape", "spiral"}:
                raise WorkerError("invalid_stair_shape", "The requested source staircase shape is not supported.")
            spec = job.get("design_spec")
            if (
                not isinstance(spec, dict)
                or not {"source_model", "shape"}.issubset(spec)
                or set(spec) - {"source_model", "shape", "component_transforms", "component_dimensions", "component_profiles"}
                or spec.get("source_model") is not True
                or spec.get("shape") != shape
                or ("component_transforms" in spec and not isinstance(spec["component_transforms"], list))
                or len(spec.get("component_transforms", [])) > 200
                or ("component_dimensions" in spec and not isinstance(spec["component_dimensions"], list))
                or len(spec.get("component_dimensions", [])) > 200
                or ("component_profiles" in spec and not isinstance(spec["component_profiles"], list))
                or len(spec.get("component_profiles", [])) > 200
            ):
                raise WorkerError("invalid_design_spec", "The source-model job specification is invalid.")
            seen_component_ids: set[str] = set()
            for transform in spec.get("component_transforms", []):
                if (
                    not isinstance(transform, dict)
                    or set(transform) != {"component_id", "offset_mm"}
                    or not isinstance(transform.get("component_id"), str)
                    or not transform["component_id"]
                    or transform["component_id"] in seen_component_ids
                    or not isinstance(transform.get("offset_mm"), list)
                    or len(transform["offset_mm"]) != 3
                    or any(
                        isinstance(value, bool)
                        or not isinstance(value, (int, float))
                        or not math.isfinite(value)
                        or abs(value) > 5000
                        for value in transform["offset_mm"]
                    )
                ):
                    raise WorkerError("invalid_component_transform", "A source component transform is invalid.")
                seen_component_ids.add(transform["component_id"])
            seen_dimension_ids: set[str] = set()
            for dimension in spec.get("component_dimensions", []):
                if (
                    not isinstance(dimension, dict)
                    or set(dimension) != {"component_id", "size_mm"}
                    or not isinstance(dimension.get("component_id"), str)
                    or not dimension["component_id"]
                    or dimension["component_id"] in seen_dimension_ids
                    or not isinstance(dimension.get("size_mm"), list)
                    or len(dimension["size_mm"]) != 3
                    or any(
                        isinstance(value, bool)
                        or not isinstance(value, (int, float))
                        or not math.isfinite(value)
                        or value < 10
                        or value > 10000
                        for value in dimension["size_mm"]
                    )
                ):
                    raise WorkerError("invalid_component_dimension", "A source component dimension is invalid.")
                seen_dimension_ids.add(dimension["component_id"])
            seen_profile_ids: set[str] = set()
            profile_ranges = {
                "wedge": {"inner_radius_mm": (10, 5000), "outer_radius_mm": (20, 10000), "sweep_angle_deg": (0.1, 180), "thickness_mm": (5, 500)},
                "slotted_plate": {"width_mm": (30, 3000), "length_mm": (30, 5000), "thickness_mm": (3, 250), "slot_radius_mm": (2, 250)},
            }
            for profile in spec.get("component_profiles", []):
                if (
                    not isinstance(profile, dict)
                    or set(profile) != {"component_id", "kind", "parameters"}
                    or not isinstance(profile.get("component_id"), str)
                    or not profile["component_id"]
                    or profile["component_id"] in seen_profile_ids
                    or profile["component_id"] in seen_dimension_ids
                    or profile.get("kind") not in profile_ranges
                    or not isinstance(profile.get("parameters"), dict)
                    or not profile["parameters"]
                ):
                    raise WorkerError("invalid_component_profile", "A native source component profile edit is invalid.")
                ranges = profile_ranges[profile["kind"]]
                for key, value in profile["parameters"].items():
                    limits = ranges.get(key)
                    if (
                        limits is None or isinstance(value, bool)
                        or not isinstance(value, (int, float)) or not math.isfinite(value)
                        or value < limits[0] or value > limits[1]
                    ):
                        raise WorkerError("invalid_component_profile", "A native profile parameter is unsupported or outside its safe range.")
                parameters = profile["parameters"]
                if profile["kind"] == "wedge" and "inner_radius_mm" in parameters and "outer_radius_mm" in parameters and parameters["outer_radius_mm"] <= parameters["inner_radius_mm"]:
                    raise WorkerError("invalid_component_profile", "A wedge outer radius must exceed its inner radius.")
                seen_profile_ids.add(profile["component_id"])
            artifacts = {
                "fcstd": (f"sahaab-{shape}-source.FCStd", "application/zip", 50 * 1024 * 1024),
                "step": (f"sahaab-{shape}-source.step", "application/step", 50 * 1024 * 1024),
                "preview": (f"sahaab-{shape}-source.preview.json", "application/json", 25 * 1024 * 1024),
            }
            macro_path = Path(__file__).resolve().parent / "engine" / "import_source_model.FCMacro"
            source_job = True
        elif job_type == "parametric_straight":
            try:
                spec = validate_design_spec(job.get("design_spec"))
            except DesignSpecError as exc:
                raise WorkerError("invalid_design_spec", str(exc), False) from exc
            artifacts = ARTIFACTS
            macro_path = MACRO_PATH
            source_job = False
        else:
            raise WorkerError("invalid_job_type", "The requested CAD job type is not supported.")

        expected_hash = job.get("design_spec_sha256")
        if not isinstance(expected_hash, str) or _canonical_spec_hash(spec) != expected_hash:
            raise WorkerError("design_spec_hash_mismatch", "The queued design specification failed its integrity check.")

        with tempfile.TemporaryDirectory(prefix=f"sahaab-freecad-{job_id[:8]}-") as temp:
            root = Path(temp)
            spec_path = root / "design-spec.json"
            output_dir = root / "output"
            output_dir.mkdir(mode=0o700)
            spec_path.write_text(json.dumps(spec, separators=(",", ":"), allow_nan=False), encoding="utf-8")

            env = os.environ.copy()
            env.update({
                "SAHAAB_OUTPUT_DIR": str(output_dir),
                "QT_QPA_PLATFORM": "offscreen",
            })
            if source_job:
                env.update({
                    "SAHAAB_SOURCE_DIR": "/opt/sahaab/reference-models",
                    "SAHAAB_STAIR_SHAPE": shape,
                    "SAHAAB_SPEC_PATH": str(spec_path),
                })
            else:
                env["SAHAAB_SPEC_PATH"] = str(spec_path)
            command = shlex.split(self.settings.freecad_command) + [str(macro_path)]
            log_path = root / "freecad.log"
            try:
                with log_path.open("wb") as log_file:
                    completed = subprocess.run(
                        command,
                        cwd=str(root),
                        env=env,
                        stdout=log_file,
                        stderr=subprocess.STDOUT,
                        timeout=self.settings.freecad_timeout_seconds,
                        check=False,
                    )
            except subprocess.TimeoutExpired as exc:
                raise WorkerError("freecad_timeout", "CAD generation exceeded its execution time limit.", True) from exc
            except OSError as exc:
                raise WorkerError("freecad_unavailable", "The FreeCAD runtime could not be started.", True) from exc

            if completed.returncode != 0:
                log_tail = ""
                try:
                    log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-2500:]
                except OSError:
                    pass
                # Keep user-visible errors short and avoid returning worker paths or full logs.
                detail = "FreeCAD could not complete this staircase geometry."
                markers = ("SAHAAB_FREECAD_ERROR=", "SAHAAB_SOURCE_IMPORT_ERROR=")
                marker = next((candidate for candidate in markers if candidate in log_tail), None)
                if marker:
                    try:
                        failure = json.loads(log_tail.rsplit(marker, 1)[1].splitlines()[0])
                        raw_message = failure.get("error")
                        if isinstance(raw_message, str) and raw_message:
                            detail = raw_message[:300]
                    except (ValueError, AttributeError, IndexError):
                        pass
                raise WorkerError("freecad_generation_failed", detail, True)

            outputs = _validate_outputs(output_dir, None if source_job else spec, artifacts)
            if source_job:
                preview = json.loads(outputs["preview"].read_text(encoding="utf-8"))
                if (
                    preview.get("stair_shape") != shape
                    or preview.get("design_spec") != spec
                    or preview.get("engineering_status") != "reference_geometry_requires_professional_review"
                ):
                    raise WorkerError("preview_invalid", "The imported source preview does not match its requested component edits or review metadata.", True)
            # The caller uploads before this temporary directory is removed, so
            # copy generated files into a fresh caller-owned directory is avoided.
            retained_dir = Path(tempfile.mkdtemp(prefix=f"sahaab-artifacts-{job_id[:8]}-"))
            persistent: dict[str, Path] = {}
            try:
                for key, source in outputs.items():
                    target = retained_dir / source.name
                    target.write_bytes(source.read_bytes())
                    persistent[key] = target
            except Exception:
                shutil.rmtree(retained_dir, ignore_errors=True)
                raise
            return {"organization_id": organization_id, "job_id": job_id, "spec": spec, "artifacts": artifacts}, persistent

    def process_job(self, job: dict[str, Any]) -> None:
        job_id = str(job.get("id", ""))
        worker_id = self.settings.worker_id
        retained: dict[str, Path] = {}
        try:
            context, retained = self._generate(job)
            artifact_paths: dict[str, str] = {}
            for key, (filename, content_type, _max_size) in context["artifacts"].items():
                remote_path = f"{context['organization_id']}/{context['job_id']}/{filename}"
                self.client.upload_file(remote_path, retained[key], content_type)
                artifact_paths[key] = remote_path

            self.client.rpc("complete_freecad_job", {
                "p_job_id": context["job_id"],
                "p_worker_id": worker_id,
                "p_artifact_paths": artifact_paths,
            })
            LOGGER.info("Completed FreeCAD job %s", context["job_id"])
        except WorkerError as exc:
            LOGGER.warning("FreeCAD job %s failed (%s): %s", job_id, exc.code, exc)
            self._report_failure(job_id, worker_id, exc.code, str(exc), exc.retryable)
        except Exception:
            LOGGER.exception("Unexpected FreeCAD worker error for job %s", job_id)
            self._report_failure(
                job_id,
                worker_id,
                "worker_internal_error",
                "CAD generation failed because of an internal worker error.",
                True,
            )
        finally:
            for path in retained.values():
                try:
                    path.unlink(missing_ok=True)
                    path.parent.rmdir()
                except OSError:
                    pass

    def _report_failure(
        self,
        job_id: str,
        worker_id: str,
        code: str,
        message: str,
        retryable: bool,
    ) -> None:
        try:
            self.client.rpc("fail_freecad_job", {
                "p_job_id": job_id,
                "p_worker_id": worker_id,
                "p_error_code": code,
                "p_error_message": message[:500],
                "p_retryable": retryable,
            })
        except Exception:
            # The database lease is the recovery mechanism if the worker cannot
            # report failure because the network/database is unavailable.
            LOGGER.exception("Could not report failure for CAD job %s; lease recovery will retry it", job_id)

    def run_once(self) -> bool:
        claimed = self.client.rpc("claim_next_freecad_job", {
            "p_worker_id": self.settings.worker_id,
            "p_lease_seconds": self.settings.lease_seconds,
        })
        if not claimed:
            return False
        if isinstance(claimed, dict):
            self.process_job(claimed)
        elif isinstance(claimed, list):
            for job in claimed:
                if isinstance(job, dict):
                    self.process_job(job)
        else:
            raise SupabaseError("Claim RPC returned an unexpected payload.")
        return True

    def run_forever(self) -> None:
        LOGGER.info("Starting private FreeCAD worker %s", self.settings.worker_id)
        while not _STOP:
            try:
                found = self.run_once()
                if not found:
                    time.sleep(self.settings.poll_interval_seconds)
            except Exception:
                LOGGER.exception("FreeCAD worker poll failed")
                time.sleep(min(30.0, self.settings.poll_interval_seconds * 2))


_STOP = False


def _stop(_signum: int, _frame: Any) -> None:
    global _STOP
    _STOP = True


def main() -> None:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    settings = Settings.from_env()
    client = SupabaseRest(settings)
    FreeCADWorker(settings, client).run_forever()


if __name__ == "__main__":
    main()
