#!/usr/bin/env python3
"""Safety and ordering checks for the automatic live-channel catalogue."""
import json
import unittest
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "catalog" / "live-channels.json"


class LiveChannelCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        cls.items = cls.catalog.get("items", [])

    def test_catalog_count_and_stream_urls_are_valid(self):
        self.assertGreater(len(self.items), 0)
        self.assertEqual(self.catalog.get("count"), len(self.items))
        for item in self.items:
            self.assertTrue(item.get("name"))
            self.assertTrue(item.get("url", "").startswith(("https://", "http://")))

    def test_syrian_channels_are_prioritized_for_android_cache(self):
        self.assertEqual(self.items[0].get("name"), "Syria TV")
        self.assertEqual(self.items[1].get("name"), "الإخبارية السورية")
        first_android_batch = self.items[:5000]
        self.assertTrue(
            any(item.get("source") == "قنوات سوريا — IPTV-org" for item in first_android_batch),
            "The first 5,000 channels must include the Syrian country playlist",
        )

    def test_public_xtream_server_is_not_in_built_in_catalogue(self):
        self.assertFalse(
            any("Xtream" in str(item.get("source", "")) for item in self.items),
            "Do not bundle a public Xtream server; users may add their own authorized credentials",
        )


if __name__ == "__main__":
    unittest.main()
