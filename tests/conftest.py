"""pytest only: marks the slowest tests so `-m "not slow"` skips them.

Done here, not with @pytest.mark in the tests, because CI runs them under
unittest with no pytest installed.
"""
SLOW = {
    "test_house_garages.py::Garages::test_a_regional_share_is_used",
    "test_house_garages.py::Garages::test_it_is_the_same_every_time",
    "test_house_garages.py::Garages::test_a_garage_is_not_a_way_through_and_the_house_joins_up",
    "test_house_garages.py::Garages::test_the_garage_door_is_three_tiles_on_the_street_and_not_the_front_door",
    "test_house_garages.py::Garages::test_about_a_third_of_houses_have_one",
    "test_apartment_layout_settings.py::ApartmentLayoutSettings::test_deep_mixed_block_keeps_wide_flats_and_uses_the_osm_count",
    "test_apartment_layout_settings.py::ApartmentLayoutSettings::test_ground_lobby_prefers_surveyed_geometry_to_building_age",
    "test_malls.py::FloorPlan::test_food_court_off_the_court_on_ground_only",
    "test_malls.py::FloorPlan::test_arms_reach_the_wall_and_storerooms_are_and_cut_the_storerooms",
    "test_malls.py::Budget::test_biggest_allowed_mall_lays_out_in_budget",
    "test_malls.py::Atrium::test_escalators_and_lift_in_the_centre_court",
    "test_sizing.py::Flats::test_masked_flats_keep_bathroom",
    "test_build_entrances.py::TheDoorIsOnTheStreet::test_every_kind_opens_onto_the_street_it_stands_on",
    "test_chunked_build.py::QuadrantBuildTests::test_build_chunked_stitches_four_quadrants",
}


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: see tests/conftest.py")


def pytest_collection_modifyitems(items):
    import pytest

    for item in items:
        if item.nodeid.split("tests/", 1)[-1] in SLOW:
            item.add_marker(pytest.mark.slow)
