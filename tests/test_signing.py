"""
Unit tests for src/core/signing module (ABogus, SM3, WebSign)
"""

import unittest
from src.core.signing import ABogus, sign, pick_uifid, encode_pairs, sm3_hash


class TestSigning(unittest.TestCase):

    def test_sm3_hash(self):
        # Empty string test (32 raw bytes)
        digest = sm3_hash(b"")
        self.assertEqual(len(digest), 32)
        # Known string test
        digest2 = sm3_hash(b"abc")
        self.assertEqual(len(digest2), 32)

    def test_abogus_generation(self):
        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
        ab = ABogus(user_agent=ua)
        query = "device_platform=webapp&aid=6383&aweme_id=7699207823171383269"
        val = ab.get_value(query)
        self.assertIsInstance(val, str)
        self.assertTrue(len(val) > 50)

    def test_websign_signature(self):
        pairs = [("device_platform", "webapp"), ("aweme_id", "12345")]
        uifid = "0a839c9c63c7e3f07e03443571e24a9052b8929df651315ff9a47968becbfc2e"
        query, sig, headers = sign(pairs, uifid=uifid, timestamp=1700000000)
        self.assertIn("x-secsdk-web-signature=", query)
        self.assertEqual(headers["uifid"], uifid)
        self.assertEqual(headers["x-secsdk-web-signature"], sig)
        self.assertEqual(headers["x-secsdk-web-expire"], "1700000000")
        self.assertEqual(len(sig), 32)

    def test_pick_uifid(self):
        jar = {"UIFID": "uifid_val_1"}
        self.assertEqual(pick_uifid(jar), "uifid_val_1")

        jar_temp = {"UIFID_TEMP": "uifid_val_2"}
        self.assertEqual(pick_uifid(jar_temp), "uifid_val_2")

        self.assertIsNone(pick_uifid({}))


if __name__ == "__main__":
    unittest.main()
