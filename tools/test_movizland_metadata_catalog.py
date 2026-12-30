#!/usr/bin/env python3
"""Structural checks for the TMDB discovery catalogue (metadata only)."""
import json
import unittest
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "catalog" / "movizland-discovery.json"


class MovizlandMetadataCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads(CATALOG.read_text(encoding="utf-8"))

    def test_catalog_has_movie_and_series_records(self):
        self.assertEqual(self.catalog.get("schemaVersion"), 3)
        self.assertGreater(len(self.catalog.get("movies", [])), 0)
        self.assertGreater(len(self.catalog.get("series", [])), 0)

    def test_tmdb_ids_are_unique_per_media_type(self):
        for kind in ("movies", "series"):
            ids = [str(x.get("tmdbId")) for x in self.catalog.get(kind, [])]
            self.assertTrue(all(ids))
            self.assertEqual(len(ids), len(set(ids)))

    def test_series_include_real_season_and_episode_metadata(self):
        series = self.catalog.get("series", [])
        seasons = [season for item in series for season in item.get("seasons", [])]
        episodes = [episode for season in seasons for episode in season.get("episodes", [])]
        self.assertGreater(len(seasons), 0, "No TMDB season metadata was collected")
        self.assertGreater(len(episodes), 0, "No TMDB episode metadata was collected")
        for season in seasons:
            if season.get("episodes"):
                self.assertEqual(season.get("episodeCount"), len(season["episodes"]))
            for episode in season.get("episodes", []):
                self.assertTrue(episode.get("name") or episode.get("episodeNumber"))

    def test_metadata_catalog_does_not_claim_playback(self):
        for kind in ("movies", "series"):
            for item in self.catalog.get(kind, []):
                self.assertNotIn("video", item)
                self.assertNotIn("url", item)
                self.assertIsNot(item.get("playbackVerified"), True)


if __name__ == "__main__":
    unittest.main()
