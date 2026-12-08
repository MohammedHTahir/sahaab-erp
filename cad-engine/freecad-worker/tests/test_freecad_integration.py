import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from design_spec import DEFAULT_STRAIGHT_SPEC, validate_design_spec


ENGINE = Path(__file__).resolve().parents[1] / "engine"
MACRO = ENGINE / "build_straight.FCMacro"


@pytest.fixture
def freecadcmd():
    configured = os.environ.get("FREECADCMD")
    command = configured or shutil.which("freecadcmd") or shutil.which("FreeCADCmd")
    if not command:
        pytest.skip("FreeCADCmd is not available; run this test inside the FreeCAD Docker image.")
    return command


@pytest.mark.parametrize(
    ("overrides", "expected_roles"),
    [
        (
            {},
            {"tread": 14, "steel_support": 14, "glass_panel": 2, "handrail": 2},
        ),
        (
            {"glass": "none"},
            {"tread": 14, "steel_support": 14},
        ),
        (
            {"support_system": "side_supported", "glass": "left"},
            {"tread": 14, "side_stringer": 2, "glass_panel": 1, "handrail": 1},
        ),
        (
            {"support_system": "side_supported", "glass": "right"},
            {"tread": 14, "side_stringer": 2, "glass_panel": 1, "handrail": 1},
        ),
        (
            {"support_system": "side_supported", "glass": "both"},
            {"tread": 14, "side_stringer": 2, "glass_panel": 2, "handrail": 2},
        ),
    ],
)
def test_native_stair_generates_fcstd_step_and_preview(
    tmp_path, freecadcmd, overrides, expected_roles
):
    spec_input = dict(DEFAULT_STRAIGHT_SPEC)
    spec_input.update(overrides)
    spec = validate_design_spec(spec_input)

    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    output = tmp_path / "output"
    output.mkdir()

    env = os.environ.copy()
    env["SAHAAB_SPEC_PATH"] = str(spec_path)
    env["SAHAAB_OUTPUT_DIR"] = str(output)
    env["QT_QPA_PLATFORM"] = "offscreen"

    completed = subprocess.run(
        [freecadcmd, str(MACRO)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        timeout=240,
    )

    assert completed.returncode == 0, completed.stdout + "\\n" + completed.stderr
    result_path = output / "result.json"
    assert result_path.exists(), completed.stdout + "\\n" + completed.stderr
    result = json.loads(result_path.read_text(encoding="utf-8"))

    fcstd = output / result["document"]
    step = output / result["step"]
    preview = output / result["preview"]
    assert fcstd.is_file() and fcstd.stat().st_size > 1024
    assert step.is_file() and step.stat().st_size > 1024
    assert preview.is_file() and preview.stat().st_size > 128

    # FCStd is a ZIP-based native document container.
    assert zipfile.is_zipfile(fcstd)
    with zipfile.ZipFile(fcstd) as archive:
        names = set(archive.namelist())
        assert any(name.endswith("Document.xml") for name in names)

    step_text = step.read_text(encoding="latin-1", errors="ignore")
    assert "ISO-10303-21" in step_text
    assert "END-ISO-10303-21" in step_text

    mesh = json.loads(preview.read_text(encoding="utf-8"))
    roles = {}
    for component in mesh["components"]:
        roles[component["role"]] = roles.get(component["role"], 0) + 1
        assert component["volume_mm3"] > 0
        assert component["vertices_mm"] and component["triangles"]
        assert component["bounding_box_mm"]["x"] > 0
        assert component["bounding_box_mm"]["y"] > 0
        assert component["bounding_box_mm"]["z"] > 0

    expected_count = sum(expected_roles.values())
    assert roles == expected_roles
    assert result["status"] == "ok"
    assert result["component_count"] == expected_count
    assert mesh["component_count"] == expected_count
    assert mesh["design_spec"] == spec
    assert mesh["engineering_status"] == "concept_geometry_requires_professional_review"

    ids = [item["id"] for item in mesh["components"]]
    assert len(ids) == len(set(ids))
