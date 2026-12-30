#!/usr/bin/env python3
"""Structural checks for TMDB metadata and per-series episode catalogues."""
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

    def test_series_include_split_season_and_episode_metadata(self):
        series = self.catalog.get("series", [])
        seasons = [season for item in series for season in item.get("seasons", [])]
        self.assertGreater(len(seasons), 0, "No TMDB season metadata was collected")
        episode_files = [item.get("episodeCatalogFile") for item in series if item.get("episodeCatalogFile")]
        self.assertEqual(len(episode_files), len(series), "Every series must have its own episode catalogue file")
        total_episodes = 0
        for relative_path in episode_files:
            root = Path(__file__).resolve().parents[1]
            path = (root / relative_path).resolve()
            self.assertTrue(path.is_relative_to(root.resolve()), f"Unsafe episode catalog path: {relative_path}")
            self.assertTrue(path.is_file(), f"Missing episode catalog file: {relative_path}")
            payload = json.loads(path.read_text(encoding="utf-8"))
            series_id = relative_path.rsplit("/", 1)[-1].removesuffix(".json")
            self.assertEqual(str(payload.get("tmdbId")), series_id, f"Wrong series ID in {relative_path}")
            for season in payload.get("seasons", []):
                episodes = season.get("episodes", [])
                total_episodes += len(episodes)
                if episodes and not season.get("episodesTruncated"):
                    self.assertEqual(
                        season.get("episodeCount"),
                        len(episodes),
                        f"Episode count mismatch in {relative_path}, season {season.get('seasonNumber')}"
                    )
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
