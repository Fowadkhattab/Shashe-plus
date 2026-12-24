import unittest
from refresh_vod_catalog import confirmed_release_year, valid_movie_candidate, valid_series_year, allowed_license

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

    def test_feature_film_with_permitted_category_is_accepted(self):
        item={"release_year":"2022"}
        self.assertTrue(valid_movie_candidate(item, "Example Feature Film (2022)", "A drama film", ["Feature Films"]))

    def test_series_from_any_era_are_allowed(self):
        self.assertTrue(valid_series_year("1978"))
        self.assertTrue(valid_series_year("2004"))
        self.assertTrue(valid_series_year("2026"))
        self.assertTrue(valid_series_year(""))

    def test_only_cc_public_domain_or_by_licenses_are_allowed(self):
        self.assertTrue(allowed_license("https://creativecommons.org/licenses/by/4.0/"))
        self.assertTrue(allowed_license("https://creativecommons.org/publicdomain/mark/1.0/"))
        self.assertFalse(allowed_license("https://example.com/license"))

if __name__ == "__main__":
    unittest.main()
