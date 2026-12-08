import math
import pytest

from design_spec import DEFAULT_STRAIGHT_SPEC, DesignSpecError, validate_design_spec


def test_default_spec_is_normalized_to_millimetres():
    spec = validate_design_spec(DEFAULT_STRAIGHT_SPEC)
    assert spec["schema"] == "sahaab.stair-design.v1"
    assert spec["units"] == "mm"
    assert spec["shape"] == "straight"
    assert spec["risers"] == 15
    assert spec["goings"] == 14
    assert spec["support_system"] == "individual_supports"


@pytest.mark.parametrize("field,value", [
    ("floor_height", 0),
    ("horizontal_run", -10),
    ("width", float("nan")),
    ("tread_depth", float("inf")),
    ("tread_thickness", True),
])
def test_invalid_dimensions_are_rejected(field, value):
    spec = dict(DEFAULT_STRAIGHT_SPEC)
    spec[field] = value
    with pytest.raises(DesignSpecError):
        validate_design_spec(spec)


@pytest.mark.parametrize("field,value", [
    ("risers", 1),
    ("risers", 61),
    ("goings", 0),
    ("goings", 61),
    ("goings", 2.5),
    ("risers", True),
])
def test_invalid_step_counts_are_rejected(field, value):
    spec = dict(DEFAULT_STRAIGHT_SPEC)
    spec[field] = value
    with pytest.raises(DesignSpecError):
        validate_design_spec(spec)


def test_unsupported_support_system_is_rejected():
    spec = dict(DEFAULT_STRAIGHT_SPEC, support_system="magic")
    with pytest.raises(DesignSpecError, match="support_system"):
        validate_design_spec(spec)


def test_unsupported_glass_option_is_rejected():
    spec = dict(DEFAULT_STRAIGHT_SPEC, glass="all around")
    with pytest.raises(DesignSpecError, match="glass"):
        validate_design_spec(spec)


def test_non_finite_integer_like_geometry_does_not_pass():
    spec = dict(DEFAULT_STRAIGHT_SPEC, floor_height=math.inf)
    with pytest.raises(DesignSpecError):
        validate_design_spec(spec)


def test_out_of_range_riser_height_is_rejected():
    spec = dict(DEFAULT_STRAIGHT_SPEC, floor_height=4000, risers=10)
    with pytest.raises(DesignSpecError, match="riser height"):
        validate_design_spec(spec)


def test_supported_side_stringer_configuration_validates():
    spec = validate_design_spec(dict(DEFAULT_STRAIGHT_SPEC, support_system="side_supported"))
    assert spec["support_system"] == "side_supported"


@pytest.mark.parametrize("field,value", [
    ("floor_height", 9000),
    ("horizontal_run", 15000),
    ("tread_depth", 1200),
    ("tread_thickness", 5),
    ("glass_height", 2500),
    ("support_thickness", 200),
])
def test_out_of_range_component_dimensions_are_rejected(field, value):
    spec = dict(DEFAULT_STRAIGHT_SPEC)
    spec[field] = value
    with pytest.raises(DesignSpecError):
        validate_design_spec(spec)


@pytest.mark.parametrize("field,value", [
    ("support_system", []),
    ("support_system", {}),
    ("glass", []),
    ("glass", {}),
])
def test_non_string_options_are_rejected_cleanly(field, value):
    spec = dict(DEFAULT_STRAIGHT_SPEC)
    spec[field] = value
    with pytest.raises(DesignSpecError):
        validate_design_spec(spec)
