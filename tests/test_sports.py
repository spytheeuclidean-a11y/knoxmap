"""Sports pitches and playgrounds (knoxbuild/sports.py)."""
import contextlib
import io
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image
from shapely import affinity
from shapely.geometry import LineString, Polygon, box

from generator import osm, pz_colors as C
from generator.osm import OSMFeature
from knoxbuild import fences, sports as S
from knoxbuild.settings import LIMITS, PRESETS, Settings

SIZE = 160
PROJ = SimpleNamespace(to_px=lambda lat, lon: (lon, lat), to_latlon=lambda x, y: (y, x), width=SIZE, height=SIZE)


def ring(x0, y0, x1, y1):
    return [(y0, x0), (y0, x1), (y1, x1), (y1, x0), (y0, x0)]


def way(osm_id, tags, points):
    return OSMFeature(osm_id, "way", tags, points)


def pitch(sport, x0, y0, x1, y1, osm_id=1, **tags):
    return way(osm_id, {"leisure": "pitch", **({"sport": sport} if sport else {}), **tags}, ring(x0, y0, x1, y1))


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name
        self.ground = np.zeros((SIZE, SIZE, 3), np.uint8)
        self.ground[:] = C.MEDIUM_GRASS
        self.veg = np.zeros((SIZE, SIZE, 3), np.uint8)
        self.veg[:] = C.TREES
        self.occupied = np.zeros((SIZE, SIZE), bool)
        self.hierarchy = np.zeros((SIZE, SIZE), np.uint8)
        self.hierarchy[:, :4] = 3                                  # a street down the west side
        self.said = ""

    def plan(self, feats, settings=None, info=None, hierarchy=True, **kw):
        for name, a in (("m", self.ground), ("m_veg", self.veg)):
            Image.fromarray(a).save(os.path.join(self.dir, f"{name}.bmp"), "BMP")
        info = {"meters_per_tile": 1.0, "bbox": dict(south=0, west=0, north=1, east=1), **(info or {})}
        out = io.StringIO()
        with mock.patch.object(osm, "load_cache", lambda *_a, **_k: list(feats)), contextlib.redirect_stdout(out):
            got = S.plan(self.dir, "m", info, PROJ, settings or Settings(), self.occupied,
                         self.hierarchy if hierarchy else None, self.hierarchy, **kw)
        self.said = out.getvalue()
        return got

    def painted(self, pitches):
        pitches.paint(self.dir, "m")
        return [np.array(Image.open(os.path.join(self.dir, f"{n}.bmp")).convert("RGB")) for n in ("m", "m_veg")]


class Setting(Case):
    def test_on_by_default_and_one_setting_turns_it_off(self):
        self.assertEqual(Settings().sports_pitches, 1)
        self.assertEqual(LIMITS["sports_pitches"], (0, 1))
        self.assertTrue(all(p.sports_pitches == 1 for p in PRESETS.values()))

    def test_off_reads_nothing(self):
        with mock.patch.object(S, "outlines", side_effect=AssertionError("read the map")):
            self.assertIsNone(self.plan([], Settings(sports_pitches=0)))
        self.assertEqual(self.said, "")

    def test_a_map_with_none_is_not_touched(self):
        with mock.patch("generator.octilinear.replay", side_effect=AssertionError("moved the roads")):
            self.assertIsNone(self.plan([way(1, {"leisure": "park"}, ring(20, 20, 80, 80))],
                                        info={"straight_roads": 1}))
        self.assertEqual(self.said, "")

    def test_steps_aside_and_says_why(self):
        one = [pitch("tennis", 20, 20, 56, 56)]
        for kw, why in (({"info": {"meters_per_tile": 2}}, "1 m per tile"), ({"part_of_map": True}, "too big"),
                        ({"hierarchy": False}, "no record of its streets")):
            self.assertIsNone(self.plan(one, **kw))
            self.assertIn(why, self.said)


class Kinds(Case):
    def test_what_each_is_built_as(self):
        for tags, kind in (({"sport": "tennis"}, "tennis"), ({"name": "Tennis Courts"}, "tennis"),
                           ({"sport": "soccer"}, "football"), ({"sport": "basketball"}, "court"),
                           ({"sport": "netball"}, "court"), ({"sport": "multi"}, "court"),
                           ({"sport": "cricket_nets"}, "nets"), ({}, "lawn"),
                           ({"sport": "tennis;tennis"}, "tennis"),
                           ({"sport": "tennis;basketball", "surface": "asphalt"}, "court"),
                           ({"sport": "soccer;baseball"}, "lawn")):
            self.assertEqual(S.kind_of({"leisure": "pitch", **tags}), kind, tags)

    def test_no_sport_is_taken_for_another(self):
        for sport in ("baseball", "softball", "american_football", "football", "cricket", "rugby_union", "field_hockey",
                      "volleyball", "beachvolleyball", "table_tennis", "lacrosse", "skateboard", "boules", "padel"):
            self.assertEqual(S.kind_of({"leisure": "pitch", "sport": sport}), "lawn", sport)

    def test_nor_a_loose_surface_for_a_hard_one(self):
        self.assertEqual(S.kind_of({"leisure": "pitch", "sport": "basketball", "surface": "sand"}), "lawn")
        self.assertEqual(S.kind_of({"leisure": "pitch", "sport": "netball", "surface": "grass"}), "lawn")

    def test_left_alone_indoors_and_on_a_roof(self):
        for tags in ({"indoor": "yes"}, {"layer": "1"}, {"building": "yes"}, {"covered": "yes"}, {"location": "roof"}):
            self.assertIsNone(S.kind_of({"leisure": "pitch", "sport": "tennis", **tags}), tags)
        self.assertIsNone(S.kind_of({"leisure": "park"}))
        self.assertEqual(S.kind_of({"leisure": "playground"}), "playground")

    def test_courts_side_by_side(self):
        got = self.plan([pitch("tennis", 20, 20, 56, 56)])
        self.assertEqual(sum(t[4] in (S.SPORTS + "49", S.SPORTS + "54") for t in got.tiles), 2)     # two nets
        self.assertEqual([style for _line, style in got.fences], ["tall_chainlink"])

    def test_a_soccer_pitch_has_two_goals_and_no_fence(self):
        got = self.plan([pitch("soccer", 20, 20, 120, 84)])
        self.assertEqual(sum(t[4] in (S.SPORTS + "18", S.SPORTS + "19") for t in got.tiles), 2)
        self.assertEqual(got.fences, [])

    def test_a_playgrounds_kit_is_spread_over_it(self):
        for w, h in ((40, 40), (70, 24), (20, 60)):
            tiles, _rings = S.playground(S.Frame(0, 0, w, h), "N")
            at = [(x, y) for x, y, _z, layer, _t in tiles if layer in S.KIT_LAYERS]
            for halves in ({x * 2 < w for x, _y in at}, {y * 2 < h for _x, y in at}):
                self.assertEqual(halves, {True, False}, (w, h))
            self.assertTrue(all(0 < x < w - 1 and 0 < y < h - 1 for x, y in at))
            for q in ((0, 0), (1, 0), (0, 1), (1, 1)):                # kit in every quarter of it
                self.assertTrue(any((x * 2 // w, y * 2 // h) == q for x, y in at), (w, h, q))

    def test_a_playground_has_a_gate_and_sand_only_inside(self):
        area = affinity.rotate(box(40, 40, 60, 56), 20)
        self.ground[30:66, 30:70] = C.SAND                         # as Generate painted it
        got = self.plan([way(1, {"leisure": "playground"}, [(y, x) for x, y in area.exterior.coords])])
        (line, style), = got.fences
        self.assertEqual(style, "black_metal")
        self.assertEqual(abs(line[0][0] - line[-1][0]) + abs(line[0][1] - line[-1][1]), 1)          # the gate
        ((x0, y0, x1, y1), _fenced), = got.boxes
        ground, _veg = self.painted(got)
        sand = np.all(ground == C.SAND, axis=2)
        self.assertTrue(sand[y0:y1, x0:x1].all())
        spill = np.zeros((SIZE, SIZE), bool)
        spill[S._raster(area, (SIZE, SIZE))] = True
        spill[y0:y1, x0:x1] = False
        self.assertFalse((sand & spill).any())

    def test_a_lawn_only_loses_its_trees(self):
        got = self.plan([pitch("baseball", 20, 20, 80, 80)])
        self.assertEqual((got.tiles, got.fences, got.ground), ([], [], []))
        ground, veg = self.painted(got)
        self.assertTrue((ground == self.ground).all())
        self.assertFalse(veg[25:75, 25:75].any())
        self.assertTrue((veg[:, 100:] == C.TREES).all())

    def test_every_fence_style_is_one_build_has(self):
        got = self.plan([pitch("tennis", 20, 20, 56, 56), pitch("cricket_nets", 70, 20, 100, 32, osm_id=2),
                         way(3, {"leisure": "playground"}, ring(70, 60, 100, 90))])
        self.assertEqual(len(got.count), 3)
        self.assertTrue({style for _l, style in got.fences} <= set(fences.STYLES))


class Ground(Case):
    everything = [pitch("tennis", 20, 20, 56, 56), pitch("soccer", 60, 20, 150, 80, osm_id=2),
                  way(3, {"leisure": "playground"}, ring(20, 70, 50, 95)), pitch("baseball", 60, 90, 150, 150, osm_id=4),
                  pitch("basketball", 20, 110, 50, 140, osm_id=5)]

    def test_nothing_on_a_road_a_path_a_building_or_the_water(self):
        shut = np.zeros((SIZE, SIZE), bool)
        self.hierarchy[:, 100:103] = 1                             # a path through three of them
        self.hierarchy[26:34, :] = 3                               # a street across the courts
        self.occupied[75:85, 40:60] = True
        self.ground[120:125, 20:26] = C.WATER
        self.ground[:, 60:62] = C.PALE_CONCRETE
        for m in (self.hierarchy > 0, self.occupied, np.all(self.ground == C.WATER, axis=2),
                  np.all(self.ground == C.PALE_CONCRETE, axis=2)):
            shut |= m
        got = self.plan(self.everything)
        self.assertFalse((got.mask & shut).any())
        self.assertFalse([t for t in got.tiles if shut[t[1], t[0]]])
        self.assertFalse([b for b, _c in got.ground if shut[b[1]:b[3], b[0]:b[2]].any()])

    def test_left_out_where_there_is_no_room(self):
        self.occupied[20:60, 20:50] = True
        self.assertIsNone(self.plan([pitch("tennis", 20, 20, 60, 60)]))
        self.assertIn("no room for 1", self.said)

    def test_the_smaller_gives_way_to_the_bigger(self):
        got = self.plan([pitch("tennis", 30, 30, 50, 60, osm_id=2), pitch("soccer", 20, 20, 120, 84)])
        self.assertEqual(dict(got.count), {"football": 1})

    def test_every_piece_is_on_the_map(self):
        got = self.plan([pitch("soccer", 60, 60, 200, 180)])
        self.assertTrue(all(0 <= x < SIZE and 0 <= y < SIZE for x, y, *_r in got.tiles))

    def test_what_comes_after_keeps_off_and_claims_outside_count(self):
        got = self.plan(self.everything)
        taken = got.over(self.occupied)
        self.assertTrue(taken[got.mask].all())
        self.assertFalse(self.occupied.any())
        taken[2, 150] = True                                       # a sign put up since
        back = got.back(self.occupied, taken)
        self.assertEqual(int(back.sum()), 1)

    def test_the_same_every_time(self):
        a, b = self.plan(self.everything), self.plan(self.everything)
        self.assertEqual((a.tiles, a.fences, a.boxes), (b.tiles, b.fences, b.boxes))

    def test_a_pitch_taken_off_the_map_by_hand_is_gone(self):
        with open(os.path.join(self.dir, "m_edits.json"), "w", encoding="utf-8") as f:
            f.write('{"removed": [1], "moved": {}, "tags": {}}')
        self.assertIsNone(self.plan([pitch("tennis", 20, 20, 56, 56)]))


class Fences(Case):
    def test_one_fence_round_a_pitch(self):
        got = self.plan([pitch("tennis", 20, 20, 56, 56)])
        (x0, y0, x1, y1), _fenced = got.boxes[0]
        mapped = ([(x0 - 1, y0 - 1), (x1 + 1, y0 - 1), (x1 + 1, y1 + 1), (x0 - 1, y1 + 1), (x0 - 1, y0 - 1)], {"a": 1})
        far = ([(80, 80), (90, 80)], {"b": 1})
        through = ([(0, 40), (120, 40)], {"c": 1})
        got_lines = got.clear([mapped, far, through])
        self.assertEqual([r for *_p, r in got_lines], [{"b": 1}, {"c": 1}, {"c": 1}])
        for pts, _tags in got_lines:
            self.assertGreaterEqual(LineString(pts).distance(box(x0, y0, x1, y1)), S.FENCE_CLEAR - 1e-9)

    def test_an_unfenced_pitch_keeps_the_fence_round_it(self):
        got = self.plan([pitch("soccer", 20, 20, 120, 84)])
        x0, y0, x1, y1 = got.boxes[0][0]
        around = ([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], {})
        self.assertEqual(got.clear([around]), [around])
        through = got.clear([([(0, 50), (150, 50)], {})])
        self.assertFalse(any(LineString(p).intersects(Polygon(box(x0, y0, x1, y1)).buffer(-1)) for p, _t in through))

    def test_a_yards_fence_keeps_its_style_and_gates(self):
        got = self.plan([pitch("tennis", 20, 20, 56, 56)])
        self.assertEqual(got.clear([([(80, 80), (90, 80)], "tall_wooden", [(85, 80)])]),
                         [([(80, 80), (90, 80)], "tall_wooden", [(85, 80)])])


if __name__ == "__main__":
    unittest.main()
