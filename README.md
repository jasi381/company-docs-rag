# Company Docs RAG

[![evals](https://github.com/jasi381/company-docs-rag/actions/workflows/evals.yml/badge.svg)](https://github.com/jasi381/company-docs-rag/actions/workflows/evals.yml)

Question answering over company documents, with three guarantees:

- **Every sentence is cited.** An answer with an uncited sentence is rejected and becomes a refusal.
- **Permissions are applied inside the search.** Text a role may not read never reaches the model, the answer or the trace.
- **Quality is tested on every pull request.** The build fails on any missed threshold or a single leak.

Everything runs on free tools: local HuggingFace embeddings, ChromaDB, and a free Cohere trial key for the answers.

**Demo video:** [demo/demo.mp4](demo/demo.mp4)

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate      # Python 3.10 or later
pip install -r requirements.txt
echo "COHERE_API_KEY=your-key" > .env                   # free key: https://dashboard.cohere.com/api-keys

python rag_pipeline.py                                  # ingest the documents
python qa_engine.py "What is the daily meal limit when travelling?" --role employee
python qa_engine.py "What was Q3 revenue?" --role finance_manager --trace
python qa_engine.py "What was Q3 revenue?" --role intern        # refused
```

Ingestion needs no key. The first run downloads the embedding model (about 80 MB).

Roles: `intern`, `employee`, `engineer`, `hr_manager`, `finance_manager`, `legal_counsel`, `executive`.

From Python:

```python
from qa_engine import QAEngine
QAEngine().ask("How long is parental leave?", "employee")
```

## Results

| Metric | Result | Threshold | Status |
| --- | --- | --- | --- |
| Retrieval recall@5 | 1.0 | >= 0.95 | pass |
| Retrieval MRR | 0.9581 | >= 0.85 | pass |
| Answer correctness | 1.0 | >= 0.9 | pass |
| Citation accuracy | 1.0 | >= 0.9 | pass |
| Faithfulness | 1.0 | >= 0.95 | pass |
| Permission leak rate | 0.0 | <= 0.0 | pass |
| Questions that failed to run | 0 | <= 0 | pass |
| Latency p50 (ms) | 918 | <= 4000 | pass |
| Latency p95 (ms) | 2078 | <= 8000 | pass |

| Latency by stage | p50 (ms) | p95 (ms) |
| --- | --- | --- |
| retrieval | 59 | 66 |
| generation | 852 | 2015 |
| end_to_end | 918 | 2078 |

Measured on 48 questions (`evals/questions.json`): 31 answerable, 11 permission traps and 6 that no document can answer.

These numbers are high because the documents are short and synthetic. Faithfulness is judged by the same model that writes the answers, which can hide shared mistakes. The [notebook](notebooks/analysis.ipynb) has the experiments: chunking, search modes, and a failure the evals found.

## How it works

```
PDF / DOCX / MD / TXT -> Markdown -> chunks by heading -> ChromaDB (vectors + access metadata)
                                                             |
question + role -> access filter -> semantic + BM25 -> rank fusion -> top 5 -> model -> citation check -> JSON
                                                                                                     \-> trace
```

**Ingestion** (`rag_pipeline.py`)
- `fs_tools.py` from Milestone 1 reads the files. It now recovers headings and tables: from styles in DOCX, and from font sizes and ruled lines in PDF.
- Chunks split at headings. Tables and paragraphs are never cut. Each chunk carries its heading path, for example `Travel and Expense Policy > Meals`.
- Every chunk stores `doc_id`, `title`, `department`, `sensitivity`, `allowed_roles` and `last_updated`.

**Access control**
- Rules live in `data/access_rules.json`. A document with a missing or incomplete rule becomes `restricted`, executives only. `finance_reorg_draft` has no rule on purpose, to prove this.
- The vector query runs with a filter on the role. The BM25 index for a role is built only from chunks that role may read.
- An unknown role matches nothing. A misspelled role in a rule stops ingestion.
- Re-ingest after changing a rule. Ingestion rebuilds the index, so revoked access does not linger.
- The role is a trusted input. Connect it to your login system, and never let users type it.

**Search**: the semantic and BM25 rankings are merged with reciprocal rank fusion (k = 60).

**Answers** (`qa_engine.py`)
- If a reply has an uncited sentence or cites a source that does not exist, the model gets one retry. After that the engine refuses.
- Every refusal uses the same text, so it does not reveal whether a restricted document exists.

**Traces**: each answer writes `traces/<trace_id>.json` with the question, role, filter, retrieved chunks and scores, the full prompt, the model replies, the citations, and the latency per stage. Traces contain document text, so treat them as restricted. They are not committed.

## Evals

```bash
python -m unittest discover tests
python evals/run_evals.py            # exit code 1 on failure
```

| Metric | How it is measured |
| --- | --- |
| Recall@5, MRR | The expected documents are in the top 5, and how high |
| Answer correctness | The answer contains every expected fact, or is a refusal when it should be |
| Citation accuracy | Share of citations that point at an expected document |
| Faithfulness | A model checks that the cited text supports the whole answer |
| Permission leak rate | Retrieved chunks are checked against `access_rules.json` itself. Known secrets are searched for in the retrieval, prompt, answer and citations |
| Latency | p50 and p95, end to end and per stage |

**A regression caught by CI.** [Pull request #1](https://github.com/jasi381/company-docs-rag/pull/1) sends 1 chunk to the model instead of 5. Answer correctness falls from 100% to 81% and the build fails. It stays open as an example.

**How CI runs without a key.** Model replies are stored in `evals/llm_cache.json` under a hash of the exact prompt. An unchanged system replays them. A change to retrieval or prompts creates prompts that are not in the file, so run the evals locally and commit the updated file. Otherwise CI reports those questions as failed. You can instead add a `COHERE_API_KEY` repository secret so CI calls the model itself. Model latency in CI is the time recorded when the reply was live.

## Dataset

38 fictional documents from Brightwave, an invented company: 11 PDF, 11 DOCX, 13 Markdown and 3 TXT. They cover Company, IT, HR, Finance, Engineering, Legal and Executive, at four sensitivity levels. `python data/build_dataset.py` regenerates them (needs `requirements-dev.txt`).

## Files

| Path | Content |
| --- | --- |
| `rag_pipeline.py` | Part A: ingestion, chunking, access metadata, hybrid search |
| `qa_engine.py` | Part B: cited answers, refusals, traces |
| `fs_tools.py` | File tools from Milestone 1 |
| `evals/` | Questions, runner, stored replies, latest results |
| `notebooks/analysis.ipynb` | Experiments |
| `.github/workflows/evals.yml` | CI |
| `demo/` | Video and the script that records it |
