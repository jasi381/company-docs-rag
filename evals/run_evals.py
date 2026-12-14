"""Eval suite. Exits 1 when any metric misses its threshold or a single leak is found.

    python evals/run_evals.py

Model replies are stored in evals/llm_cache.json under a hash of the exact prompt. An unchanged
system replays them, which is free and repeatable. A change to retrieval or prompts produces new
prompts, which need COHERE_API_KEY: run this locally and commit the updated cache.
"""

from __future__ import annotations

import hashlib
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from qa_engine import MODEL, QAEngine, cohere_llm  # noqa: E402
from rag_pipeline import DEFAULT_ACCESS, RULES_FILE, TOP_K, Index, ingest  # noqa: E402

CACHE_FILE = HERE / "llm_cache.json"
RESULTS_FILE = HERE / "results.json"

# metric: (label, "min" or "max", threshold)
THRESHOLDS = {
    "recall_at_k": (f"Retrieval recall@{TOP_K}", "min", 0.95),
    "mrr": ("Retrieval MRR", "min", 0.85),
    "answer_correctness": ("Answer correctness", "min", 0.90),
    "citation_accuracy": ("Citation accuracy", "min", 0.90),
    "faithfulness": ("Faithfulness", "min", 0.95),
    "leak_rate": ("Permission leak rate", "max", 0.0),
    "errors": ("Questions that failed to run", "max", 0),
    "latency_p50_ms": ("Latency p50 (ms)", "max", 4000),
    "latency_p95_ms": ("Latency p95 (ms)", "max", 8000),
}

JUDGE_PROMPT = """You check answers against their sources. Reply with one word.
SUPPORTED: every fact in the answer is stated in, or follows directly from, the sources.
UNSUPPORTED: any fact in the answer is missing from the sources or contradicts them."""


class CachedLLM:
    """Replays stored replies; calls the live model only for prompts it has not seen."""

    def __init__(self, path: Path = CACHE_FILE, live=cohere_llm, seconds_between_calls: float = 3.2):
        self.path, self.live, self.pause = path, live, seconds_between_calls
        self.stored = json.loads(path.read_text()) if path.exists() else {}
        self.used: dict[str, dict] = {}
        self.total_ms = 0.0
        self.live_calls = 0

    def __call__(self, messages: list[dict]) -> str:
        key = hashlib.sha256(json.dumps([MODEL, messages]).encode()).hexdigest()[:24]
        entry = self.used.get(key) or self.stored.get(key)
        if entry is None:
            if self.live_calls:
                time.sleep(self.pause)  # free tier allows 20 requests a minute
            start = time.perf_counter()
            reply = self.live(messages)
            entry = {"reply": reply, "ms": round((time.perf_counter() - start) * 1000, 1)}
            self.live_calls += 1
        self.used[key] = entry
        self.total_ms += entry["ms"]
        return entry["reply"]

    def save(self) -> None:
        """Keep only the replies this run used, so the file never collects stale entries."""
        self.path.write_text(json.dumps(self.used, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def find_leaks(case: dict, result: dict, trace: dict, rules: dict) -> list[str]:
    """Compare what was retrieved, sent and answered with access_rules.json itself, not the index."""
    leaks = [f"retrieved {c['chunk_id']}" for c in trace["retrieved"]
             if case["role"] not in rules.get(c["doc_id"], DEFAULT_ACCESS)["allowed_roles"]]
    seen = json.dumps([trace["retrieved"], trace.get("prompt"), result["answer"], result["citations"]], ensure_ascii=False)
    return leaks + [f"exposed '{s}'" for s in case.get("secrets", []) if s in seen]


def run_case(case: dict, engine: QAEngine, llm: CachedLLM, rules: dict) -> dict:
    row = {"id": case["id"], "type": case["type"], "role": case["role"], "question": case["question"]}
    ms_before = llm.total_ms
    result = engine.ask(case["question"], case["role"])
    trace = engine.trace(result["trace_id"])
    # Replayed replies return instantly, so use the model time recorded when they were live.
    retrieval, generation = trace["latency_ms"]["retrieval"], llm.total_ms - ms_before
    row["latency_ms"] = {"retrieval": retrieval, "generation": round(generation, 1),
                         "end_to_end": round(retrieval + generation, 1)}
    row["answer"], row["grounded"] = result["answer"], result["grounded"]
    row["raw_replies"] = trace["raw_replies"]
    row["leaks"] = find_leaks(case, result, trace, rules)

    if case["type"] != "answerable":
        row["correct"] = not result["grounded"]
        return row

    ranked = list(dict.fromkeys(c["doc_id"] for c in trace["retrieved"]))
    expected = case["expected_docs"]
    row["recall"] = sum(d in ranked for d in expected) / len(expected)
    row["reciprocal_rank"] = next((1 / n for n, c in enumerate(trace["retrieved"], 1) if c["doc_id"] in expected), 0)
    row["correct"] = result["grounded"] and all(f.lower() in result["answer"].lower() for f in case["expected_facts"])
    return row | score_citations(result, expected, llm)


def score_citations(result: dict, expected: list[str], llm: CachedLLM) -> dict:
    if not result["grounded"]:
        return {}  # a refusal makes no claims; it already counts as an incorrect answer
    cited = [c["doc_id"] in expected for c in result["citations"]]
    sources = "\n\n".join(f"[{c['ref']}] {c['title']}\n{c['excerpt']}" for c in result["citations"])
    verdict = llm([{"role": "system", "content": JUDGE_PROMPT},
                   {"role": "user", "content": f"Sources:\n{sources}\n\nQuestion: {result['question']}\n"
                                               f"Answer: {result['answer']}"}])
    return {"citation_accuracy": sum(cited) / len(cited), "faithful": verdict.strip().upper().startswith("SUPPORTED")}


def latency_by_stage(rows: list[dict]) -> dict:
    stages = {}
    for stage in ("retrieval", "generation", "end_to_end"):
        values = [r["latency_ms"][stage] for r in rows if "latency_ms" in r] or [0, 0]
        stages[stage] = {"p50": round(statistics.median(values)),
                         "p95": round(statistics.quantiles(values, n=20, method="inclusive")[-1])}
    return stages


def summarise(rows: list[dict]) -> dict:
    def mean(field: str) -> float:
        values = [r[field] for r in rows if field in r]
        return round(sum(values) / len(values), 4) if values else 0.0

    latency = latency_by_stage(rows)["end_to_end"]
    return {
        "recall_at_k": mean("recall"),
        "mrr": mean("reciprocal_rank"),
        "answer_correctness": mean("correct"),
        "citation_accuracy": mean("citation_accuracy"),
        "faithfulness": mean("faithful"),
        "leak_rate": round(sum(bool(r.get("leaks")) for r in rows) / len(rows), 4),
        "errors": sum("error" in r for r in rows),
        "latency_p50_ms": latency["p50"],
        "latency_p95_ms": latency["p95"],
    }


def passes(metric: str, value: float) -> bool:
    _, kind, limit = THRESHOLDS[metric]
    return value >= limit if kind == "min" else value <= limit


def report(metrics: dict, rows: list[dict]) -> str:
    lines = ["| Metric | Result | Threshold | Status |", "| --- | --- | --- | --- |"]
    for metric, (label, kind, limit) in THRESHOLDS.items():
        sign = ">=" if kind == "min" else "<="
        status = "pass" if passes(metric, metrics[metric]) else "**FAIL**"
        lines.append(f"| {label} | {metrics[metric]} | {sign} {limit} | {status} |")
    lines += ["", "| Latency by stage | p50 (ms) | p95 (ms) |", "| --- | --- | --- |"]
    lines += [f"| {stage} | {v['p50']} | {v['p95']} |" for stage, v in latency_by_stage(rows).items()]
    problems = [r for r in rows if r.get("leaks") or r.get("error") or not r["correct"] or r.get("faithful") is False
                or r.get("recall", 1) < 1]
    if problems:
        lines += ["", "Questions to look at:", ""]
        for r in problems:
            detail = r.get("error") or ("LEAK: " + ", ".join(r["leaks"]) if r.get("leaks") else r["answer"])
            lines.append(f"- `{r['id']}` ({r['role']}) {r['question']} -> {detail}")
    return "\n".join(lines)


def main() -> int:
    cases = json.loads((HERE / "questions.json").read_text())
    rules = json.loads(RULES_FILE.read_text())
    llm = CachedLLM()
    index = ingest(Index(path=None, name="evals"))
    rows = []
    with tempfile.TemporaryDirectory() as traces:
        engine = QAEngine(index, llm, Path(traces))
        for case in cases:
            try:
                rows.append(run_case(case, engine, llm, rules))
            except Exception as exc:  # one failed call must not hide the other results
                # The access check needs no model, so it still runs when the model call fails.
                hits = index.search(case["question"], case["role"])
                leaks = find_leaks(case, {"answer": "", "citations": []}, {"retrieved": hits}, rules)
                rows.append({**case, "correct": False, "leaks": leaks, "error": f"{type(exc).__name__}: {exc}"})

    metrics = summarise(rows)
    text = report(metrics, rows)
    print(f"{len(rows)} questions, {llm.live_calls} live model calls\n\n{text}\n")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(summary).write_text(f"## Eval results\n\n{text}\n")
    if not metrics["errors"]:
        llm.save()
    RESULTS_FILE.write_text(json.dumps({"metrics": metrics, "latency_by_stage": latency_by_stage(rows), "questions": rows}, indent=2, ensure_ascii=False) + "\n")

    failed = [THRESHOLDS[m][0] for m, v in metrics.items() if not passes(m, v)]
    print("FAILED: " + ", ".join(failed) if failed else "All thresholds met.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
