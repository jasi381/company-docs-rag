"""The safety gate must fire when the access filter is broken, otherwise a 0% leak rate means nothing."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import rag_pipeline as rag  # noqa: E402
from evals.run_evals import THRESHOLDS, find_leaks, passes, summarise  # noqa: E402


class LeakGateTest(unittest.TestCase):
    def test_removed_filter_is_caught_on_every_trap(self):
        rules = json.loads(rag.RULES_FILE.read_text())
        traps = [c for c in json.loads((ROOT / "evals/questions.json").read_text()) if c["type"] == "permission_trap"]
        index = rag.ingest(rag.Index(path=None, name="test_leaks"))
        no_filter = staticmethod(lambda role: {"doc_id": {"$ne": ""}})
        for broken in (False, True):
            with patch.object(rag.Index, "access_filter", no_filter if broken else staticmethod(rag.Index.access_filter)):
                index._bm25.clear()
                for case in traps:
                    trace = {"retrieved": index.search(case["question"], case["role"])}
                    leaks = find_leaks(case, {"answer": "", "citations": []}, trace, rules)
                    self.assertEqual(bool(leaks), broken, case["id"])

    def test_one_leak_fails_the_build(self):
        rows = [{"correct": True, "latency_ms": 1, "leaks": []} for _ in range(999)]
        rows.append({"correct": True, "latency_ms": 1, "leaks": ["retrieved x:1"]})
        self.assertFalse(passes("leak_rate", summarise(rows)["leak_rate"]))
        self.assertEqual(THRESHOLDS["leak_rate"][2], 0.0)


if __name__ == "__main__":
    unittest.main()
