import importlib.util
import json
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("scout", Path(__file__).parents[1] / "scout.py")
scout = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scout)


class ScoutFilterTests(unittest.TestCase):
    def test_relevant_video_description_is_matched(self):
        hits = scout.phrase_hits(
            "Open-source text-to-video generation model",
            scout.CONFIG["categories"][0]["keywords"]
        )
        self.assertIn("text-to-video", hits)

    def test_irrelevant_repo_does_not_match_video_category(self):
        hits = scout.phrase_hits(
            "Android UI integration screenshot testing framework",
            scout.CONFIG["categories"][0]["keywords"]
        )
        self.assertEqual(hits, [])

    def test_gling_free_plan_is_not_mislabeled_as_watermark_free(self):
        catalog = json.loads((Path(__file__).parents[1] / "config" / "verified_tools.json").read_text())
        gling = next(x for x in catalog["tools"] if x["id"] == "gling")
        self.assertIn("watermark", gling["watermark"].lower())
        self.assertIn("NOT RECOMMENDED", gling["verdict"])

    def test_pixverse_free_rights_are_flagged(self):
        catalog = json.loads((Path(__file__).parents[1] / "config" / "verified_tools.json").read_text())
        pixverse = next(x for x in catalog["tools"] if x["id"] == "pixverse")
        self.assertIn("paid", pixverse["rights"].lower())
        self.assertIn("NO-GO", pixverse["verdict"])


if __name__ == "__main__":
    unittest.main()
