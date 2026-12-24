import sys
import unittest
import tempfile
from pathlib import Path

from prompt_tracker import apify
from prompt_tracker.budget import Budget, BudgetExceeded
from prompt_tracker.collect import expand
from prompt_tracker.serp import related
from prompt_tracker.sql import statements

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from bait import is_bait  # noqa: E402
from check_labels import compare  # noqa: E402


class Core(unittest.TestCase):
    def test_comment_bait_needs_a_keyword_and_an_offer(self):
        for text in ('Comment "PROMPT" and I\'ll send you the guide', "Comment SKILLS and I'll DM you", 'Drop “Edit” to get the link'):
            self.assertTrue(is_bait(text), text)
        for text in ("Leave a comment and I'll share more", 'Someone will comment "wow" on this', "Type your idea and get a video"):
            self.assertFalse(is_bait(text), text)

    def test_label_check_counts_only_finished_answers(self):
        key = {i: {"source": "Google", "theme": "Video", "make": m} for i, m in zip("abc", ("image", "code", "text"))}
        out, misses = compare(key, {"a": {"theme": "Video", "make": "video"}, "b": {"theme": "Unclear", "make": "unclear"}, "c": {"theme": "Video"}})
        self.assertEqual((out["theme"]["All"], out["make"]["Google"]), ([1, 2], [1, 2]))
        self.assertIn(("make", "something else", "can't tell"), misses)

    def budget(self):
        return Budget(Path(tempfile.mkdtemp()) / "l.jsonl", 10, {"meta": 3})

    def test_reservations_count_before_settling(self):
        b = self.budget()
        b.reserve("a", "x", 6)
        with self.assertRaises(BudgetExceeded):
            b.reserve("b", "x", 5)

    def test_group_cap(self):
        b = self.budget()
        b.reserve("ig", "meta", 2)
        with self.assertRaises(BudgetExceeded):
            b.reserve("fb", "meta", 2)

    def test_settle_counts_larger_figure(self):
        b = self.budget()
        b.reserve("a", "x", 6)
        b.settle("a", {"list_price_usd": 1, "usage_usd": 2})
        self.assertEqual(b.spent(), 2)

    def test_expand(self):
        self.assertEqual(expand({"s": ["{engine} prompt", "z"], "n": 1}, ["A", "B"]),
                         {"s": ["A prompt", "B prompt", "z"], "n": 1})

    def test_expand_tasks(self):
        self.assertEqual(expand(["{task} prompt", "q={task_q}"], ["A"], ["Amazon listing"]),
                         ["Amazon listing prompt", "q=Amazon+listing"])

    def test_related(self):
        md = ("People also ask\n\nIs it free?\n\n[A result?](https://x.y/z)\n\n## Web results\n\nWhat?\n\n"
              "People also search for\n\n[ChatGPT prompts text](https://g.co/a)\n\n# Page Navigation\n[2](https://g.co)")
        self.assertEqual(related(md), [("also_ask", "Is it free?"), ("also_search", "ChatGPT prompts text")])

    def test_statements_drop_comments(self):
        self.assertEqual(statements("SELECT 1;\n\n-- note\nSELECT 2;\n"), ["SELECT 1", "SELECT 2"])

    def test_list_price(self):
        run = {"id": "r", "status": "SUCCEEDED", "startedAt": "t", "stats": {"runTimeSecs": 60},
               "usageTotalUsd": 0.1, "chargedEventCounts": {"post": 100},
               "pricingInfo": {"pricingPerEvent": {"actorChargeEvents": {"post": {"eventPriceUsd": 0.001}}}}}
        s = apify.summarize(run, 100)
        self.assertAlmostEqual(s["list_price_usd"], 0.1)
        self.assertEqual(s["items_per_min"], 100)


if __name__ == "__main__":
    unittest.main()
