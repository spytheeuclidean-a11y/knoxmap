"""Observations from the final plan must not change its door assignments."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from knoxbuild.layout import Plan, Room
from knoxbuild.layout.furnishing import _facade_runs
from knoxbuild.layout.mixed_ground import ApartmentSite, Section, entrance_report
from knoxbuild.pedestrian_access import DoorApproach
from knoxbuild.planning import DecisionLog, planning_report


class PlanningDiagnostics(unittest.TestCase):
    def setUp(self):
        self.plan = Plan(6, 4, rooms=[Room(0, 0, 5, 3, is_core=True)], grid=[[1] * 6 for _ in range(4)])
        self.runs = _facade_runs(self.plan.grid)
        self.point = (2.1, 0, {"entrance": "staircase"})

    def events(self, points, assigned=(), approaches=None):
        section = Section(0, 0, 6, 4, None, "N", assigned)
        site = ApartmentSite((section,), (), points, approaches)
        report = entrance_report(site, self.plan, runs=self.runs)
        mapped = [dict(building="a.tbx", **item) for item in report]
        snapshot = json.dumps(mapped)
        log = planning_report([], [], mapped)
        self.assertEqual(json.dumps(mapped), snapshot)
        self.assertEqual(log, planning_report([], [], json.loads(snapshot)))
        self.assertEqual(len(log["events"]), len(points))
        return log["events"]

    def test_reachable_facade_does_not_imply_section_assignment(self):
        approach = DoorApproach((2, 0, "N"), "N", 1, True, True)
        event, = self.events((self.point,), approaches=(approach,))
        self.assertEqual((event["stage"], event["reason"]), ("section", "no_section_assigned"))
        self.assertEqual(event["evidence"]["sections"], [])
        self.assertEqual(event["evidence"]["reachable_edges"], 1)

    def test_unknown_approach_is_distinct_from_no_reachable_edges(self):
        for approaches, expected in ((None, None), ((), 0)):
            event, = self.events((self.point,), (self.point,), approaches)
            self.assertEqual(event["reason"], "no_residential_door_on_facade")
            self.assertEqual(event["evidence"]["sections"], [1])
            self.assertEqual(event["evidence"]["reachable_edges"], expected)

    def test_exact_match_wins_and_the_other_marker_reports_contention(self):
        self.plan.doors.append((2, 0, "N"))
        points = ((3.4, 0, {"entrance": "main"}), self.point)
        first, second = self.events(points, points)
        self.assertEqual(first["reason"], "door_already_matched")
        self.assertEqual(first["evidence"]["matching_doors"], 1)
        self.assertEqual(first["evidence"]["section_residential_markers"], 1)
        self.assertEqual(second["outcome"], "placed")
        self.assertEqual(second["evidence"]["mapped_index"], 1)

    def test_no_section_does_not_override_source_facade_or_business_constraints(self):
        points = ((2, 0, {"entrance": "no"}), (3, 0, {"entrance": "shop"}),
                  (20, 0, {"entrance": "staircase"}))
        closed, shop, far = self.events(points)
        self.assertEqual([closed["stage"], shop["stage"], far["stage"]], ["source", "business", "facade"])
        self.assertNotIn("sections", shop["evidence"])
        self.plan.party = {(x, 0, "N") for x in range(6)}
        shared, = self.events((self.point,))
        self.assertEqual(shared["reason"], "facade_is_shared_wall")

    def test_layout_findings_retain_building_and_occurrences(self):
        clean = (1, 1, 0, None, [], None, {})
        dirty = (*clean[:6], {"furniture on the stairs": 2})
        failed = (0, 0, 0, "bad layout", [], None, None)
        unchecked = (*clean[:6], None)
        log = planning_report([("a",), ("b",), ("c",), ("d",)], [clean, dirty, failed, unchecked], [])
        self.assertEqual(log["counts"], {"layout": {"warning": 1, "failed": 1}})
        warning, failure = log["events"]
        self.assertEqual((warning["building"], warning["evidence"]["occurrences"]), ("b", 2))
        self.assertEqual(failure["building"], "c")

    def test_section_offsets_and_multiple_markers_on_different_walls(self):
        main = (0, 1.5, {"entrance": "main"})
        section = Section(0, 1, 6, 3, None, "W",
                          ((0, 0.5, main[2]), (6, 1, self.point[2])))
        site = ApartmentSite((section,), (), (main, (6, 2, self.point[2])))
        self.plan.doors.append((6, 2, "W"))
        mapped = [dict(building="a", **r) for r in entrance_report(site, self.plan, runs=self.runs)]
        first, second = planning_report([], [], mapped)["events"]
        self.assertEqual(first["reason"], "no_residential_door_on_facade")
        self.assertEqual(first["evidence"]["sections"], [1])
        self.assertEqual(first["evidence"]["section_residential_markers"], 1)
        self.assertEqual(second["outcome"], "placed")

    def test_missing_plan_does_not_invent_zero_candidates(self):
        site = ApartmentSite((), (), (self.point,))
        item, = entrance_report(site)
        event, = planning_report([], [], [dict(building="a", **item)])["events"]
        self.assertEqual(event["stage"], "build")
        self.assertEqual(event["evidence"], {"mapped_index": 0})

    def test_stitched_decisions_refer_to_global_buildings_and_door_rows(self):
        part = DecisionLog()
        part.record("a.tbx", "layout", "audit", "warning", "room with no way in", occurrences=2)
        part.record("b.tbx", "mapped_entrance", "door_match", "placed", mapped_index=0)
        audit = {"planning": part.report()}
        joined = DecisionLog()
        joined.add_part(audit, "q0_", 0)
        joined.add_part({}, "q1_", 1)
        joined.add_part(audit, "q2_", 1)
        self.assertEqual([e["building"] for e in joined.events], ["q0_a.tbx", "q0_b.tbx",
                                                                   "q2_a.tbx", "q2_b.tbx"])
        self.assertEqual(joined.events[-1]["evidence"]["mapped_index"], 1)
        self.assertEqual(part.events[-1]["evidence"]["mapped_index"], 0)
        self.assertEqual(joined.report()["counts"]["layout"], {"warning": 2})

    def test_build_reuses_evidence_without_leaking_worker_keys(self):
        from generator import osm, renderer
        from knoxbuild import build, world
        from knoxbuild.settings import Settings
        from tools.selftest import SOUTH, WEST, NORTH, EAST, _ll, box, way

        bounds = SOUTH, WEST, NORTH, EAST
        features = [way({"highway": "residential"}, [(30, 110), (380, 110)]),
                    way({"building": "apartments", "building:levels": "5"}, box(60, 120, 84, 132)),
                    osm.OSMFeature(99999, "node", {"entrance": "staircase"}, [_ll(72, 120)])]
        config = Settings(seed=1, region_override="RU", vanilla_tiles=1, basement_share=0)
        self.addCleanup(world.set_origin, world.origin())
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()), \
                patch.dict(os.environ, KNOXBUILD_WORKERS="1"):
            cache = osm.cache_path(folder, "town")
            osm.save_cache(cache, bounds, features)
            renderer.render(features, *bounds, 1.0, folder, "town", country="RU",
                            osm_cache=Path(cache).name, osm_bbox=bounds)
            self.assertEqual(build.build(folder, settings=config), 0)
            path = Path(folder) / "town_layout.json"
            first = json.loads(path.read_bytes())
            marker, = first["mapped_entrances"]
            self.assertNotIn("_planning", marker)
            event, = [e for e in first["planning"]["events"] if e["subject"] == "mapped_entrance"]
            self.assertEqual(event["outcome"], marker["status"])
            self.assertIn("facade_edges", event["evidence"])
            with patch.object(build, "_make_all", wraps=build._make_all) as make:
                self.assertEqual(build.build(folder, settings=config), 0)
                self.assertFalse(make.call_args_list[0].args[0])
            self.assertEqual(first, json.loads(path.read_bytes()))
