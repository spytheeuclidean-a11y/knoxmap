"""Which tests take minutes, and how to leave them out.

    python -m unittest discover tests                      # everything
    KNOXMAP_FAST=1 python -m unittest discover tests       # the quick half
    python tools/run_tests.py --fast                       # the quick half, parallel

checks.yml runs the whole suite; the quick half is for a contributor before a
pull request.

A class is marked rather than a file: the basement tests that only do
arithmetic are still in the quick half, and only the ones that build and
compile a town are left out of it.

`SLOW` names tests that are slow but are not decorated (pytest marks them with
`-m "not slow"`; `tools/run_tests.py --fast` leaves them out of the unittest
run). Written as pytest nodeids, relative to `tests/`.
"""
from __future__ import annotations

import os
import unittest

# Set by whoever wants the quick half: CI, a contributor before a pull request,
# or tools/run_tests.py --fast. Unset means nothing is skipped.
FAST = os.environ.get("KNOXMAP_FAST") == "1"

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


def unittest_ids() -> set[str]:
    """`SLOW` as unittest test ids (``tests.file.Class.test``)."""
    out = set()
    for nodeid in SLOW:
        name, *rest = nodeid.split("::")
        out.add(".".join(["tests", name[:-3].replace("/", "."), *rest]))
    return out


def slow(obj):
    """Skip a test class or method when only the quick half was asked for."""
    return unittest.skipIf(FAST, "slow: run without KNOXMAP_FAST=1")(obj)
