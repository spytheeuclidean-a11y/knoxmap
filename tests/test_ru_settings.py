"""The project_russia_tiles setting: auto / on / off."""
import unittest

from knoxbuild.settings import Settings


class ProjectRussiaTiles(unittest.TestCase):
    def test_default_is_auto(self):
        self.assertEqual(Settings().project_russia_tiles, "auto")

    def test_values_round_trip(self):
        for value in ("on", "off"):
            s = Settings.from_dict({"project_russia_tiles": value})
            self.assertEqual(
                Settings.from_dict(s.to_dict()).to_dict()["project_russia_tiles"],
                value)

    def test_unknown_value_falls_back_to_auto(self):
        for junk in ("maybe", None, 3):
            self.assertEqual(
                Settings.from_dict({"project_russia_tiles": junk}).project_russia_tiles,
                "auto")

    def test_old_settings_file_without_it_loads(self):
        self.assertEqual(Settings.from_dict({}).project_russia_tiles, "auto")

    def test_settings_api_exposes_it(self):
        from app import app

        body = app.test_client().get("/api/settings").get_json()
        self.assertEqual(body["types"]["project_russia_tiles"], "enum")
        self.assertEqual(body["options"]["project_russia_tiles"],
                         [["auto", "Auto"], ["on", "On"], ["off", "Off"]])
        self.assertEqual(body["defaults"]["project_russia_tiles"], "auto")
