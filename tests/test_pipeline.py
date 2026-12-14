"""Run: python -m unittest discover tests"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rag_pipeline as rag  # noqa: E402
from fs_tools import read_file  # noqa: E402


class ChunkingTest(unittest.TestCase):
    def test_heading_path_and_whole_tables(self):
        table = "| a | b |\n| --- | --- |\n" + "\n".join(f"| row {i} | value |" for i in range(80))
        chunks = rag.chunk_by_structure(f"# Policy\n## Meals\nFirst.\n\n{table}\n### Alcohol\nNo.\n## Hotels\nYes.")
        self.assertEqual([c["heading_path"] for c in chunks],
                         ["Policy > Meals", "Policy > Meals", "Policy > Meals > Alcohol", "Policy > Hotels"])
        self.assertEqual(chunks[1]["text"], table)  # over the word limit, still not cut

    def test_every_format_keeps_headings_and_tables(self):
        for doc, heading, row in [
            ("hr/hr_travel_policy.pdf", "Travel and Expense Policy > Hotels", "| Tier 2 | Berlin, Pune, Madrid | $180 |"),
            ("hr/hr_leave_policy.docx", "Leave Policy > Parental Leave", "| Primary caregiver | 20 | 12 |"),
            ("hr/hr_remote_work_policy.md", "Remote Work Policy > Eligibility", "3 days per week"),
            ("finance/finance_expense_faq.txt", "Expense Reimbursement FAQ > When am I paid back?", "25th"),
        ]:
            chunks = rag.chunk_by_structure(read_file(str(rag.DOCS_DIR / doc))["content"])
            match = [c for c in chunks if c["heading_path"] == heading]
            self.assertEqual(len(match), 1, doc)
            self.assertIn(row, match[0]["text"])


class AccessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = json.loads(rag.RULES_FILE.read_text())
        cls.index = rag.ingest(rag.Index(path=None, name="test_access"))

    def test_missing_or_incomplete_rule_is_most_restrictive(self):
        for rules in ({}, {"d": {}}, {"d": {"sensitivity": "public"}}, {"d": {"allowed_roles": ["intern"]}}):
            access = rag.access_for("d", rules)
            self.assertEqual((access["sensitivity"], access["allowed_roles"]), ("restricted", ["executive"]))
        with self.assertRaises(ValueError):
            rag.access_for("d", {"d": {"sensitivity": "public", "allowed_roles": ["inten"]}})

    def test_no_mode_returns_a_chunk_the_role_may_not_read(self):
        queries = ["Q3 revenue", "salary band for senior engineers", "acquisition of GridSense",
                   "merge payroll and accounts payable", "litigation damages", "CEO succession"]
        for role in rag.ROLES:
            for mode in ("semantic", "keyword", "hybrid"):
                for query in queries:
                    for hit in self.index.search(query, role, k=50, mode=mode):
                        allowed = self.rules.get(hit["doc_id"], rag.DEFAULT_ACCESS)["allowed_roles"]
                        self.assertIn(role, allowed, f"{hit['chunk_id']} leaked to {role} ({mode})")

    def test_unknown_role_reads_nothing(self):
        for role in ("", "admin", "Executive"):
            self.assertEqual(self.index.search("meal limit", role), [])

    def test_hybrid_merges_both_rankings(self):
        top = self.index.search("BW-4012", "employee")[0]
        self.assertEqual(top["doc_id"], "engineering_error_codes")
        self.assertIsNotNone(top["semantic_score"])
        self.assertIsNotNone(top["keyword_score"])


if __name__ == "__main__":
    unittest.main()
