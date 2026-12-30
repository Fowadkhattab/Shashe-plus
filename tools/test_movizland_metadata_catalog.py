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

    def test_series_include_inline_season_and_episode_metadata(self):
        series = self.catalog.get("series", [])
        seasons = [season for item in series for season in item.get("seasons", [])]
        self.assertGreater(len(seasons), 0, "No TMDB season metadata was collected")
        total_episodes = 0
        for season in seasons:
            episodes = season.get("episodes", [])
            total_episodes += len(episodes)
            episode_count = int(season.get("episodeCount") or 0)
            self.assertGreaterEqual(episode_count, len(episodes))
            if not season.get("episodesTruncated"):
                self.assertEqual(episode_count, len(episodes))
            for episode in episodes:
                self.assertTrue(episode.get("name") or episode.get("episodeNumber"))
        self.assertGreater(total_episodes, 0, "No TMDB episode metadata was collected")

    def test_metadata_catalog_does_not_claim_playback(self):
        for kind in ("movies", "series"):
            for item in self.catalog.get(kind, []):
                self.assertNotIn("video", item)
                self.assertNotIn("url", item)
                self.assertIsNot(item.get("playbackVerified"), True)


if __name__ == "__main__":
    unittest.main()
