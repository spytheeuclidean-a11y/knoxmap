import unittest

from tools.survey_interior_roles import survey


class SurveyTests(unittest.TestCase):
    def test_survey_finds_a_known_role(self):
        r = survey(["stove", "zzz_nothing"])
        self.assertIn("stove", r["stove"])
        self.assertIn("rus_stove_iron_0", r["stove"])
        self.assertEqual(r["zzz_nothing"], [])


if __name__ == "__main__":
    unittest.main()
