import unittest
from refresh_vod_catalog import confirmed_release_year, valid_movie_candidate, valid_series_year, allowed_license, deduplicate_movie_titles

class VodSafetyTests(unittest.TestCase):
    def test_title_year_is_used_not_archive_upload_year(self):
        self.assertEqual(confirmed_release_year({"year":"2024"}, "Example Film (1998)"), 1998)

    def test_archive_year_alone_is_not_release_proof(self):
        self.assertEqual(confirmed_release_year({"year":"2024"}, "Example Film"), 0)

    def test_explicit_release_year_is_accepted(self):
        self.assertEqual(confirmed_release_year({"release_year":"2021"}, "Example Film"), 2021)

    def test_pre_1991_title_is_allowed(self):
        item={"release_year":"1988"}
        self.assertTrue(valid_movie_candidate(item, "Example Film (1988)", "", ["Feature Films"]))

    def test_movie_without_release_year_is_allowed(self):
        item={}
        self.assertTrue(valid_movie_candidate(item, "Example Feature Film", "", ["Feature Films"]))

    def test_tutorial_and_tv_collection_are_rejected(self):
        item={"release_year":"2022"}
        self.assertFalse(valid_movie_candidate(item, "Blender Official Overview (2022)", "new features", ["Open Movies"]))
        self.assertFalse(valid_movie_candidate(item, "Children's TV Collection Volume 4 (2022)", "", ["Animation"]))

    def test_event_recordings_are_not_classified_as_films(self):
        item={}
        self.assertFalse(valid_movie_candidate(item, "Discussion of the Documentary Film Sentenced", "", ["Documentary"]))
        self.assertFalse(valid_movie_candidate(item, "Documentary & Conversation at the Library", "", ["Documentary"]))
        self.assertFalse(valid_movie_candidate(item, "National Film Registry Announcement", "", ["Documentary"]))
        self.assertFalse(valid_movie_candidate(item, "AMS Lecture: Music and Film", "", ["Documentary"]))

    def test_actual_documentary_films_remain_eligible(self):
        item={}
        self.assertTrue(valid_movie_candidate(item, "Bluegrass Odyssey: A Documentary in Pictures and Words", "", ["Documentary"]))

    def test_duplicate_movie_uploads_are_removed_by_title_and_year(self):
        items = [
            {"title":"Tiger Cage III [1991 DUBBED]", "year":"1991", "id":"one"},
            {"title":"Tiger Cage III [Dubbed] 1991", "year":"1991", "id":"two"},
            {"title":"Tiger Cage II [1990 DUBBED]", "year":"1990", "id":"three"},
        ]
        result = deduplicate_movie_titles(items)
        self.assertEqual([item["id"] for item in result], ["one", "three"])

    def test_feature_film_with_permitted_category_is_accepted(self):
        item={"release_year":"2022"}
        self.assertTrue(valid_movie_candidate(item, "Example Feature Film (2022)", "A drama film", ["Feature Films"]))

    def test_series_from_any_era_are_allowed(self):
        self.assertTrue(valid_series_year("1978"))
        self.assertTrue(valid_series_year("2004"))
        self.assertTrue(valid_series_year("2026"))
        self.assertTrue(valid_series_year(""))


    def test_public_youtube_playlist_feed_extracts_full_episode_metadata(self):
        from refresh_vod_catalog import parse_youtube_playlist_feed
        xml = """<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">
          <entry><yt:videoId>abc12345678</yt:videoId><yt:position>2</yt:position>
            <title>المسلسل׃ الحلقة 02 من 30</title><published>2026-12-01T10:00:00+00:00</published></entry>
          <entry><yt:videoId>promo1234567</yt:videoId><yt:position>3</yt:position><title>إعلان المسلسل</title></entry>
        </feed>"""
        template = {"seriesName":"المسلسل","sourceName":"القناة الرسمية","sourceUrl":"https://www.youtube.com/@official","genres":["دراما"],"country":"مصر","language":"العربية"}
        items = parse_youtube_playlist_feed(xml, "PLtest", template)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["youtubeVideoId"], "abc12345678")
        self.assertEqual(items[0]["episodeNumber"], 2)
        self.assertEqual(items[0]["playbackMode"], "youtube-embed")

    def test_only_cc_public_domain_or_by_licenses_are_allowed(self):
        self.assertTrue(allowed_license("https://creativecommons.org/licenses/by/4.0/"))
        self.assertTrue(allowed_license("https://creativecommons.org/publicdomain/mark/1.0/"))
        self.assertFalse(allowed_license("https://example.com/license"))

if __name__ == "__main__":
    unittest.main()
