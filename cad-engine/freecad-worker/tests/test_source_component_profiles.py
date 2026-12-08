import pytest

from source_component_profiles import (
    SourceProfileError,
    validate_slotted_plate_profile,
    validate_wedge_profile,
)


def wedge(**overrides):
    value = {
        "component_id": "spiral-tread-01",
        "center_mm": [0, 0],
        "inner_radius_mm": 100,
        "outer_radius_mm": 1300,
        "start_angle_deg": 270.859437,
        "sweep_angle_deg": 18.281127,
        "segments_per_arc": 8,
        "thickness_mm": 70,
        "z_min_mm": 87.894737,
    }
    value.update(overrides)
    return value


def plate(**overrides):
    value = {
        "component_id": "straight-plate-01",
        "origin_mm": [0, 0, 0],
        "u_axis_xy": [1, 0],
        "width_mm": 264,
        "length_mm": 450,
        "thickness_mm": 18,
        "holes": [
            {"center_mm": [20, 20], "radius_mm": 6},
            {"center_mm": [244, 20], "radius_mm": 6},
            {"center_mm": [20, 430], "radius_mm": 6},
            {"center_mm": [244, 430], "radius_mm": 6},
        ],
        "slot_start_mm": [132, 178.64],
        "slot_end_mm": [132, 271.36],
        "slot_radius_mm": 17,
    }
    value.update(overrides)
    return value


def test_wedge_profile_normalizes_and_preserves_faceted_parameters():
    result = validate_wedge_profile(wedge())
    assert result["schema"] == "sahaab.source-wedge-profile.v1"
    assert result["segments_per_arc"] == 8
    assert result["inner_radius_mm"] == 100.0
    assert result["outer_radius_mm"] == 1300.0


@pytest.mark.parametrize("overrides", [
    {"outer_radius_mm": 90},
    {"sweep_angle_deg": 181},
    {"segments_per_arc": True},
    {"segments_per_arc": 1},
    {"thickness_mm": float("nan")},
    {"center_mm": [0, 0, 0]},
    {"unexpected": 1},
])
def test_invalid_wedge_profiles_are_rejected(overrides):
    with pytest.raises(SourceProfileError):
        validate_wedge_profile(wedge(**overrides))


def test_plate_profile_normalizes_local_frame_and_cut_features():
    result = validate_slotted_plate_profile(plate())
    assert result["schema"] == "sahaab.source-slotted-plate-profile.v1"
    assert len(result["holes"]) == 4
    assert result["slot_radius_mm"] == 17.0
    assert result["u_axis_xy"] == [1.0, 0.0]


@pytest.mark.parametrize("overrides", [
    {"u_axis_xy": [2, 0]},
    {"holes": []},
    {"holes": [{"center_mm": [10, 10], "radius_mm": 6}] * 3},
    {"holes": [{"center_mm": [2, 2], "radius_mm": 6}] * 4},
    {"slot_start_mm": [132, 200], "slot_end_mm": [132, 200]},
    {"slot_radius_mm": 200},
    {"thickness_mm": 0},
    {"extra": True},
])
def test_invalid_slotted_plate_profiles_are_rejected(overrides):
    with pytest.raises(SourceProfileError):
        validate_slotted_plate_profile(plate(**overrides))
