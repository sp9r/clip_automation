import unittest

from caption_boundary_v2 import assign_word_ids, optimize_boundaries


class CaptionBoundaryV2Tests(unittest.TestCase):
    def test_assigns_stable_word_ids_and_preserves_source(self):
        words = [{"word": "大阪大学", "start": 0, "end": 1}, {"word": "です", "start": 1, "end": 1.4}]
        tagged = assign_word_ids(words)
        self.assertEqual([item["word_id"] for item in tagged], [0, 1])
        self.assertEqual("".join(item["word"] for item in tagged), "大阪大学です")

    def test_does_not_split_particle_or_auxiliary_pairs(self):
        words = [
            {"word": "これ", "start": 0, "end": .4},
            {"word": "を", "start": .4, "end": .5},
            {"word": "確認", "start": .9, "end": 1.3},
            {"word": "して", "start": 1.3, "end": 1.6},
            {"word": "いる", "start": 1.6, "end": 1.9},
            {"word": "ところです。", "start": 1.9, "end": 2.5},
        ]
        breaks = optimize_boundaries(words, max_chars=9)
        self.assertNotIn(1, breaks)
        self.assertNotIn(3, breaks)
        self.assertEqual(breaks[-1], len(words) - 1)


if __name__ == "__main__":
    unittest.main()
