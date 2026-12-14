"""Part A: turn a folder of company documents into a searchable, access-controlled index.

    python rag_pipeline.py                                   # ingest data/docs
    python rag_pipeline.py --search "meal limit" --role intern

Embeddings: all-MiniLM-L6-v2 (HuggingFace), run locally by ChromaDB. No API key needed.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import chromadb
from chromadb.config import Settings
from rank_bm25 import BM25Okapi

from fs_tools import list_files, read_file

ROOT = Path(__file__).parent
DOCS_DIR = ROOT / "data" / "docs"
RULES_FILE = ROOT / "data" / "access_rules.json"
INDEX_DIR = ROOT / ".chroma"

ROLES = ("intern", "employee", "engineer", "hr_manager", "finance_manager", "legal_counsel", "executive")
SENSITIVITIES = ("public", "internal", "confidential", "restricted")
# Applied to any document without a complete access rule. Never public.
DEFAULT_ACCESS = {"sensitivity": "restricted", "allowed_roles": ["executive"]}

TOP_K = 1
CANDIDATES = 20  # how many results each ranking passes to the fusion step
RRF_K = 60  # standard reciprocal rank fusion constant
MAX_WORDS = 160  # stays under the 256-token limit of the embedding model

STOPWORDS = set("a an and are at be by can do does for from how i if in is it many much my of on or "
                "our the this to was we what when which who will with you your".split())


# ---------------------------------------------------------------- chunking
def chunk_by_structure(markdown: str, max_words: int = MAX_WORDS) -> list[dict]:
    """Split on headings. Tables and paragraphs are never cut; a long section splits between them.

    Returns [{"heading_path": "Travel Policy > Meals", "text": ...}].
    """
    chunks: list[dict] = []
    headings: list[tuple[int, str]] = []
    blocks: list[str] = []

    def flush() -> None:
        if blocks:
            chunks.append({"heading_path": " > ".join(h for _, h in headings), "text": "\n\n".join(blocks)})
            blocks.clear()

    # A heading always stands alone, even if the author left no blank line after it.
    spaced = re.sub(r"^(#{1,6} .*)$", r"\n\1\n", markdown, flags=re.M)
    for block in re.split(r"\n\s*\n", spaced):
        block = block.strip()
        if not block:
            continue
        if heading := re.fullmatch(r"(#{1,6}) (.*)", block):
            flush()
            level = len(heading[1])
            headings[:] = [h for h in headings if h[0] < level] + [(level, heading[2].strip())]
            continue
        if blocks and len(" ".join([*blocks, block]).split()) > max_words:
            flush()
        blocks.append(block)
    flush()
    return chunks


# ---------------------------------------------------------------- access rules
def access_for(doc_id: str, rules: dict) -> dict:
    """Access metadata for one document. Missing or incomplete rules fall back to DEFAULT_ACCESS."""
    rule = rules.get(doc_id, {})
    if not rule.get("allowed_roles") or rule.get("sensitivity") not in SENSITIVITIES:
        return {**rule, **DEFAULT_ACCESS}
    if unknown := set(rule["allowed_roles"]) - set(ROLES):
        raise ValueError(f"{doc_id}: unknown roles in access rule: {sorted(unknown)}")
    return rule


# ---------------------------------------------------------------- ingestion
def load_chunks(docs_dir: Path = DOCS_DIR, rules_file: Path = RULES_FILE, chunker=chunk_by_structure) -> list[dict]:
    """Read every document under docs_dir/<department>/ and return chunks with their metadata."""
    rules = json.loads(rules_file.read_text())
    chunks, seen = [], set()
    for department in sorted(p for p in docs_dir.iterdir() if p.is_dir()):
        for file in list_files(str(department)):
            doc_id = Path(file["name"]).stem
            if doc_id in seen:
                raise ValueError(f"Duplicate doc_id {doc_id}: file names must be unique")
            seen.add(doc_id)
            result = read_file(file["path"])
            if not result["success"]:
                raise RuntimeError(f"Cannot ingest {file['name']}: {result['error']}")
            text = result["content"]
            access = access_for(doc_id, rules)
            title = re.search(r"^# (.*)$", text, re.M)
            metadata = {
                "doc_id": doc_id,
                "title": title[1].strip() if title else doc_id,
                "department": access.get("department", {"hr": "HR", "it": "IT"}.get(department.name, department.name.title())),
                "sensitivity": access["sensitivity"],
                "allowed_roles": ",".join(access["allowed_roles"]),
                "doc_type": file["extension"].lstrip("."),
                "last_updated": access.get("last_updated", ""),
                # One boolean per role, so the vector store itself can apply the access filter.
                **{f"role_{role}": True for role in access["allowed_roles"]},
            }
            for n, chunk in enumerate(chunker(text), 1):
                chunks.append({"chunk_id": f"{doc_id}:{n}", "text": chunk["text"],
                               "metadata": {**metadata, "heading_path": chunk["heading_path"]}})
    return chunks


def searchable_text(heading_path: str, text: str) -> str:
    """Both indexes see the heading path, so a bare table is still findable by its topic."""
    return f"{heading_path}\n{text}"


def tokenize(text: str) -> list[str]:
    """Lowercase words without stopwords; keeps codes such as BW-4012 and Q3 whole."""
    return [w for w in re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", text.lower()) if w not in STOPWORDS]


class Index:
    """ChromaDB collection plus a BM25 index, both restricted to what a role may read."""

    def __init__(self, path: Path | None = INDEX_DIR, name: str = "company_docs"):
        settings = Settings(anonymized_telemetry=False)
        self.client = (chromadb.PersistentClient(str(path), settings) if path
                       else chromadb.EphemeralClient(settings))
        self.name = name
        self.collection = self.client.get_or_create_collection(name, configuration={"hnsw": {"space": "cosine"}})
        self._bm25: dict[str, tuple] = {}

    def build(self, chunks: list[dict]) -> None:
        """Replace the whole index, so deleted documents and revoked access never linger."""
        self.client.delete_collection(self.name)
        self.collection = self.client.create_collection(self.name, configuration={"hnsw": {"space": "cosine"}})
        self._bm25.clear()
        self.collection.add(
            ids=[c["chunk_id"] for c in chunks],
            documents=[searchable_text(c["metadata"]["heading_path"], c["text"]) for c in chunks],
            metadatas=[{**c["metadata"], "text": c["text"]} for c in chunks],
        )

    @staticmethod
    def access_filter(role: str) -> dict:
        """An unknown role matches no chunk, so it can read nothing."""
        return {f"role_{role}": True}

    def _semantic(self, query: str, role: str) -> dict[str, tuple[float, dict]]:
        found = self.collection.query(query_texts=[query], n_results=CANDIDATES, where=self.access_filter(role),
                                      include=["metadatas", "distances"])
        return {i: (1 - d, m) for i, d, m in zip(found["ids"][0], found["distances"][0], found["metadatas"][0])}

    def _keyword(self, query: str, role: str) -> dict[str, tuple[float, dict]]:
        if role not in self._bm25:
            # BM25 is built only from chunks the role may read, so restricted text is never scored.
            allowed = self.collection.get(where=self.access_filter(role), include=["documents", "metadatas"])
            model = BM25Okapi([tokenize(d) for d in allowed["documents"]]) if allowed["ids"] else None
            self._bm25[role] = (model, allowed["ids"], allowed["metadatas"])
        model, ids, metadatas = self._bm25[role]
        if model is None:
            return {}
        ranked = sorted(zip(model.get_scores(tokenize(query)), ids, metadatas), key=lambda r: (-r[0], r[1]))
        return {i: (float(s), m) for s, i, m in ranked[:CANDIDATES] if s > 0}

    def search(self, query: str, role: str, k: int = TOP_K, mode: str = "hybrid") -> list[dict]:
        """Top k chunks the role may read. mode: hybrid, semantic or keyword."""
        semantic = self._semantic(query, role) if mode != "keyword" else {}
        keyword = self._keyword(query, role) if mode != "semantic" else {}

        fused: dict[str, float] = {}
        for ranking in (semantic, keyword):
            for rank, chunk_id in enumerate(ranking, 1):
                fused[chunk_id] = fused.get(chunk_id, 0) + 1 / (RRF_K + rank)

        results = []
        for chunk_id in sorted(fused, key=lambda i: (-fused[i], i))[:k]:
            meta = (semantic.get(chunk_id) or keyword[chunk_id])[1]
            results.append({
                "chunk_id": chunk_id,
                **{f: meta[f] for f in ("doc_id", "title", "heading_path", "department", "sensitivity", "last_updated", "text")},
                "semantic_score": round(semantic[chunk_id][0], 4) if chunk_id in semantic else None,
                "keyword_score": round(keyword[chunk_id][0], 4) if chunk_id in keyword else None,
                "fused_score": round(fused[chunk_id], 5),
            })
        return results


def ingest(index: Index | None = None) -> Index:
    index = index or Index()
    index.build(load_chunks())
    return index


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest company documents, or search the index.")
    parser.add_argument("--search", metavar="QUERY", help="Search instead of ingesting")
    parser.add_argument("--role", choices=ROLES, default="intern")
    args = parser.parse_args()

    if args.search:
        for r in Index().search(args.search, args.role):
            print(f"{r['fused_score']:.5f}  sem={r['semantic_score']}  bm25={r['keyword_score']}  "
                  f"{r['chunk_id']}  [{r['heading_path']}]")
        return

    metadatas = ingest().collection.get(include=["metadatas"])["metadatas"]
    docs = {m["doc_id"]: m for m in metadatas}
    print(f"Indexed {len(docs)} documents as {len(metadatas)} chunks in {INDEX_DIR.name}/")
    undeclared = sorted(set(docs) - set(json.loads(RULES_FILE.read_text())))
    for doc_id in undeclared:
        print(f"  no access rule for {doc_id}: defaulted to {docs[doc_id]['sensitivity']}, "
              f"roles = {docs[doc_id]['allowed_roles']}")


if __name__ == "__main__":
    main()
