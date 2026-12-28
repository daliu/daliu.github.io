import unittest

from scripts.repair_autotrader_tags import BROKEN, FIXED, repair


class RepairTagsTest(unittest.TestCase):
    def test_only_complete_head_block_changes_once(self):
        body = b"<body>G-GR5Z815VXW\n" + BROKEN + b"</body>"
        source = b"<head>\n" + BROKEN + b"\n</head>" + body
        expected = b"<head>\n" + FIXED + b"\n</head>" + body
        self.assertEqual(repair(source), expected)
        self.assertEqual(repair(expected), expected)
        self.assertEqual(FIXED.count(b"GT-WK5N6S6F"), 2)

    def test_untagged_partial_mixed_and_duplicate_blocks_stay_unchanged(self):
        for block in (
            b"", b"G-GR5Z815VXW", BROKEN.splitlines()[0], BROKEN.splitlines()[-2],
            BROKEN.replace(b"G-GR5Z815VXW", b"GT-WK5N6S6F", 1), BROKEN + BROKEN,
            BROKEN + FIXED, b"<!--\n" + BROKEN + b"\n-->",
        ):
            source = b"<head>\n" + block + b"\n</head>"
            self.assertEqual(repair(source), source)
