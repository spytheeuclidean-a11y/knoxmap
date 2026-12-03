"""Settings only one region has: /api/region, and the settings panel that asks it."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app as knoxmap
from knoxbuild import regional
from knoxbuild.settings import Settings
from web import common, system

JS = {p.name: p.read_text(encoding="utf-8")
      for p in (Path(__file__).resolve().parent.parent / "static" / "js").glob("*.js")}
PLACES = {"london": (51.507, -0.128), "cardiff": (51.48, -3.18), "edinburgh": (55.95, -3.19),
          "lerwick": (60.155, -1.145), "belfast": (54.597, -5.93), "derry": (54.997, -7.32),
          "stornoway": (58.21, -6.39), "douglas": (54.15, -4.48), "dublin": (53.35, -6.26),
          "calais": (50.95, 1.856), "boulogne": (50.725, 1.61), "lexington": (38.03, -84.5)}


class Region(unittest.TestCase):
    def setUp(self):
        self.client = knoxmap.app.test_client()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        for where in (common, system):
            if hasattr(where, "OUTPUT_DIR"):
                patch = mock.patch.object(where, "OUTPUT_DIR", self.out)
                patch.start()
                self.addCleanup(patch.stop)

    def ask(self, place=None, country=None, **query):
        if place:
            lat, lon = PLACES[place]
            query.update(south=lat - 0.005, north=lat + 0.005, west=lon - 0.005, east=lon + 0.005)
        with mock.patch.object(system, "_country_here", lambda _box: country):
            return self.client.get("/api/region", query_string=query).get_json()["region"]

    def make(self, name, place, country=None, names=()):
        lat, lon = PLACES[place]
        box = {"south": lat - 0.005, "north": lat + 0.005, "west": lon - 0.005, "east": lon + 0.005}
        (self.out / name).mkdir()
        (self.out / name / f"{name}_info.json").write_text(json.dumps({"bbox": box}), encoding="utf-8")
        (self.out / name / f"{name}_knoxdata.json").write_text(json.dumps({"region": country}), encoding="utf-8")
        (self.out / name / f"{name}_buildings.geojson").write_text(json.dumps(
            {"features": [{"properties": {"name": n}} for n in names]}), encoding="utf-8")
        return box

    def test_the_boxes_answer_where_no_country_is_known(self):
        got = {p: self.ask(p) for p in PLACES}
        self.assertEqual({p for p, r in got.items() if r == "gb"},
                         {"london", "cardiff", "edinburgh", "lerwick", "belfast", "douglas", "boulogne"})

    def test_a_country_beats_the_box(self):
        for place, country, region in (("derry", "GB", "gb"), ("stornoway", "GB", "gb"), ("belfast", "GB", "gb"),
                                       ("dublin", "IE", None), ("calais", "FR", None), ("boulogne", "FR", None)):
            self.assertEqual(self.ask(place, country), region, place)

    def test_it_is_what_build_would_say(self):
        for place, (lat, lon) in PLACES.items():
            for country in (None, "GB", "FR"):
                box = {"south": lat - 0.005, "north": lat + 0.005, "west": lon - 0.005, "east": lon + 0.005}
                self.assertEqual(self.ask(place, country), regional.detect_region({}, box, country))

    def test_an_open_map_answers_by_what_was_recorded_on_it(self):
        self.make("Derry", "derry", "GB")
        self.assertEqual(self.ask(map="Derry"), "gb")
        self.make("Boulogne", "boulogne", "FR")
        self.assertIsNone(self.ask(map="Boulogne"))
        self.make("Chinatown", "london", "GB", ["唐人街"] * 10)
        self.assertEqual(self.ask(map="Chinatown"), "cn")

    def test_the_selection_of_an_open_map_is_the_map_and_another_is_not(self):
        box = self.make("Derry", "derry", "GB")
        self.assertEqual(self.ask(map="Derry", **{k: round(v, 6) for k, v in box.items()}), "gb")
        self.assertIsNone(self.ask("lexington", "US", map="Derry"))

    def test_nothing_drawn_and_no_map(self):
        self.assertIsNone(self.ask())
        self.assertIsNone(self.ask(map="nope", south="", west="", north="", east=""))

    def test_nothing_is_downloaded_for_a_drawn_area(self):
        with mock.patch("knoxdata.cache.fresh", lambda *_a: False), mock.patch("knoxdata.cache.download") as asked:
            self.assertIsNone(system._country_here({"south": 51, "north": 52, "west": 0, "east": 1}))
        asked.assert_not_called()


class ProfileIntegration(unittest.TestCase):
    def test_gb_profile_has_survey_layout_and_no_separate_uk_layout_setting(self):
        self.assertNotIn("uk_layout", Settings().to_dict())
        self.assertTrue(regional.profile("gb").survey_layout)
        self.assertFalse(regional.profile("us").survey_layout)
        self.assertFalse(regional.profile("ru").survey_layout)


if __name__ == "__main__":
    unittest.main()
