import unittest

from .photos import WIKI_PHOTOS, enrich_photo


class WikiPhotoTests(unittest.TestCase):
    def test_identity_and_credit(self):
        spot = dict(spot_id=2061337, spot_name="北固山")
        enrich_photo(spot)
        self.assertTrue(spot["img_url"].startswith("https://thumb.wikimedia.org/"))
        self.assertTrue(spot["img_credit"].startswith("https://commons.wikimedia.org/wiki/File:"))
        different = dict(spot_id=2061337, spot_name="其他景点")
        enrich_photo(different)
        self.assertIsNone(different["img_url"])

    def test_existing_image_and_unique_filenames(self):
        original = "https://example.org/original.jpg"
        spot = dict(spot_id=2061337, spot_name="北固山", img_url=original)
        enrich_photo(spot)
        self.assertEqual(spot["img_url"], original)
        self.assertNotIn("img_credit", spot)
        self.assertEqual(len(WIKI_PHOTOS), len({r[1] for r in WIKI_PHOTOS.values()}))
