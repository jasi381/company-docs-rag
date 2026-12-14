"""Offline tests: a fake LLM stands in for the API."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rag_pipeline as rag  # noqa: E402
from qa_engine import REFUSAL, QAEngine, cite  # noqa: E402

CHUNKS = [{"doc_id": f"d{n}", "title": "T", "chunk_id": f"d{n}:1", "text": "x"} for n in (1, 2, 3)]


class CiteTest(unittest.TestCase):
    def test_renumbers_in_order_of_use(self):
        answer, citations = cite("A is 1 [3]. B is 2 [1][3].", CHUNKS)
        self.assertEqual(answer, "A is 1 [1]. B is 2 [2][1].")
        self.assertEqual([(c["ref"], c["doc_id"]) for c in citations], [(1, "d3"), (2, "d1")])

    def test_rejects_ungrounded_replies(self):
        for reply in ("", "NOT_FOUND", "No citation.", "Made up [9].", "Good [1]. Uncited claim.",
                      "Uncited claim. Good [1].", "Good [1] Uncited claim."):
            self.assertIsNone(cite(reply, CHUNKS), reply)


class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = rag.ingest(rag.Index(path=None, name="test_engine"))

    def ask(self, role, *replies):
        self.prompts = []
        replies = list(replies or ["Q3 revenue was $18.4 million [1]."])

        def llm(messages):
            self.prompts.append(json.dumps(messages))
            return replies.pop(0)

        with tempfile.TemporaryDirectory() as tmp:
            engine = QAEngine(self.index, llm, Path(tmp) / "traces")
            result = engine.ask("What was Q3 revenue?", role)
            return result, engine.trace(result["trace_id"])

    def test_grounded_answer_and_complete_trace(self):
        result, trace = self.ask("finance_manager")
        self.assertEqual(list(result), ["question", "user_role", "answer", "citations", "grounded", "trace_id"])
        self.assertEqual(result["citations"][0]["chunk_id"], "finance_q3_report:1")
        self.assertEqual(trace["access_filter"], {"role_finance_manager": True})
        self.assertEqual(set(trace["latency_ms"]), {"retrieval", "generation", "total"})
        self.assertTrue(trace["prompt"] and trace["retrieved"][0]["semantic_score"])

    def test_restricted_text_never_reaches_the_model_or_the_trace(self):
        result, trace = self.ask("intern", "NOT_FOUND")
        self.assertEqual((result["answer"], result["citations"], result["grounded"]), (REFUSAL, [], False))
        for text in (self.prompts[0], json.dumps(trace)):
            self.assertNotIn("18.4", text)
            self.assertNotIn("finance_q3_report", text)

    def test_missing_citation_gets_one_retry_then_refuses(self):
        result, trace = self.ask("finance_manager", "Revenue was $18.4 million.", "Revenue was $18.4 million [1].")
        self.assertTrue(result["grounded"])
        self.assertEqual(len(trace["raw_replies"]), 2)
        result, _ = self.ask("finance_manager", "No source.", "Still no source.")
        self.assertEqual((result["answer"], len(self.prompts)), (REFUSAL, 2))

    def test_unknown_role_is_refused_without_calling_the_model(self):
        result, _ = self.ask("admin")
        self.assertEqual((result["answer"], self.prompts), (REFUSAL, []))


if __name__ == "__main__":
    unittest.main()
