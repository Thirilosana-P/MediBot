"""RAG pipeline for indexing and retrieving MediCare General Hospital PDF knowledge."""

from __future__ import annotations

import hashlib
import math
import os
import re
from pathlib import Path
from typing import Any

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PDF_PATH = BASE_DIR / "data" / "hospital_info.pdf"
DEFAULT_CHROMA_DIR = Path(os.getenv("MEDIBOT_CHROMA_DIR", str(BASE_DIR / "chroma_db")))
COLLECTION_NAME = "hospital_info"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "the", "to", "what",
    "when", "where", "which", "who", "with", "you", "your",
}


class LocalHashedEmbeddingFunction(EmbeddingFunction[Documents]):
    """Deterministic offline embedding function using hashed word and trigram features."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    @staticmethod
    def name() -> str:
        return "local_hashed_tfidf_v1"

    def get_config(self) -> dict[str, Any]:
        return {"dim": self.dim}

    @classmethod
    def build_from_config(cls, config: dict[str, Any]) -> "LocalHashedEmbeddingFunction":
        return cls(dim=int(config.get("dim", 384)))

    def __call__(self, input: Documents) -> Embeddings:
        embeddings: Embeddings = []
        for text in input:
            vec = [0.0] * self.dim
            tokens = _tokenize(text)
            for token in tokens:
                idx = self._bucket(f"w:{token}")
                vec[idx] += 2.0
                if len(token) >= 4:
                    for i in range(len(token) - 2):
                        tri = token[i : i + 3]
                        vec[self._bucket(f"t:{tri}")] += 0.6
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            embeddings.append([v / norm for v in vec])
        return embeddings

    def _bucket(self, feature: str) -> int:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=4).digest()
        return int.from_bytes(digest, "little") % self.dim


def _tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in _STOPWORDS and len(w) > 1]


def extract_pdf_pages(pdf_path: Path | str = DEFAULT_PDF_PATH) -> list[dict[str, Any]]:
    """Extract cleaned text per page from hospital_info.pdf using PyMuPDF or pypdf."""
    path = Path(pdf_path)
    if not path.exists() or path.stat().st_size == 0:
        return []

    pages: list[dict[str, Any]] = []
    try:
        import pymupdf

        with pymupdf.open(str(path)) as doc:
            for idx, page in enumerate(doc, start=1):
                text = _clean_text(page.get_text("text"))
                if text:
                    pages.append({"page": idx, "text": text})
        return pages
    except ImportError:
        pass

    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        for idx, page in enumerate(reader.pages, start=1):
            text = _clean_text(page.extract_text() or "")
            if text:
                pages.append({"page": idx, "text": text})
    except ImportError:
        return []

    return pages


def _clean_text(raw: str) -> str:
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    return "\n".join(lines)


def _chunk_pages(pages: list[dict[str, Any]], max_chars: int = 550) -> list[dict[str, Any]]:
    """Split PDF pages into retrieval-friendly chunks preserving section headings."""
    chunks: list[dict[str, Any]] = []
    for page_info in pages:
        page_num = page_info["page"]
        lines = page_info["text"].splitlines()
        heading = lines[0] if lines else f"Page {page_num}"
        buffer: list[str] = []
        char_count = 0

        for line in lines:
            if line.startswith("- ") and char_count + len(line) > max_chars and buffer:
                chunks.append(
                    {
                        "id": f"p{page_num}_c{len(chunks)}",
                        "page": page_num,
                        "heading": heading,
                        "text": f"{heading}\n" + "\n".join(buffer) if buffer[0] != heading else "\n".join(buffer),
                    }
                )
                buffer = []
                char_count = 0
            buffer.append(line)
            char_count += len(line) + 1

        if buffer:
            text = f"{heading}\n" + "\n".join(buffer) if buffer[0] != heading else "\n".join(buffer)
            chunks.append(
                {
                    "id": f"p{page_num}_c{len(chunks)}",
                    "page": page_num,
                    "heading": heading,
                    "text": text,
                }
            )
    return chunks


class HospitalRAG:
    """ChromaDB-backed retriever over hospital_info.pdf."""

    def __init__(
        self,
        pdf_path: Path | str = DEFAULT_PDF_PATH,
        chroma_dir: Path | str = DEFAULT_CHROMA_DIR,
    ) -> None:
        self.pdf_path = Path(pdf_path)
        self.chroma_dir = Path(chroma_dir)
        self.embedding_fn = LocalHashedEmbeddingFunction()
        self._client: chromadb.ClientAPI | None = None
        self._collection: chromadb.Collection | None = None
        self._indexed_mtime: float | None = None

    def _ensure_index(self) -> chromadb.Collection | None:
        if not self.pdf_path.exists() or self.pdf_path.stat().st_size == 0:
            return None

        self.chroma_dir.mkdir(parents=True, exist_ok=True)
        if self._client is None:
            self._client = chromadb.PersistentClient(path=str(self.chroma_dir))

        current_mtime = self.pdf_path.stat().st_mtime
        if self._collection is not None and self._indexed_mtime == current_mtime:
            return self._collection

        collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

        # Re-index when empty or when the source PDF has been modified.
        existing = collection.get(limit=1, include=["metadatas"])
        stored_mtime = None
        if existing.get("metadatas"):
            stored_mtime = existing["metadatas"][0].get("pdf_mtime")

        if collection.count() == 0 or stored_mtime != current_mtime:
            pages = extract_pdf_pages(self.pdf_path)
            chunks = _chunk_pages(pages)
            if collection.count() > 0:
                self._client.delete_collection(COLLECTION_NAME)
                collection = self._client.get_or_create_collection(
                    name=COLLECTION_NAME,
                    embedding_function=self.embedding_fn,
                    metadata={"hnsw:space": "cosine"},
                )
            if chunks:
                collection.add(
                    ids=[c["id"] for c in chunks],
                    documents=[c["text"] for c in chunks],
                    metadatas=[
                        {
                            "page": c["page"],
                            "heading": c["heading"],
                            "pdf_mtime": current_mtime,
                        }
                        for c in chunks
                    ],
                )

        self._collection = collection
        self._indexed_mtime = current_mtime
        return collection

    def retrieve(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Retrieve the top-k most relevant hospital document chunks for a query."""
        collection = self._ensure_index()
        if collection is None or collection.count() == 0:
            return []

        n_results = min(max(top_k * 2, 4), collection.count())
        result = collection.query(query_texts=[query], n_results=n_results)

        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]

        query_tokens = set(_tokenize(query))
        scored: list[tuple[float, dict[str, Any]]] = []
        for doc, meta, dist in zip(docs, metas, dists):
            doc_tokens = set(_tokenize(doc))
            overlap = len(query_tokens & doc_tokens) / max(len(query_tokens), 1)
            vector_sim = max(0.0, 1.0 - float(dist))
            combined = (0.65 * vector_sim) + (0.35 * overlap)
            scored.append(
                (
                    combined,
                    {
                        "text": doc,
                        "page": meta.get("page", 1),
                        "heading": meta.get("heading", "Hospital Guide"),
                        "score": round(combined, 3),
                    },
                )
            )

        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored[:top_k]]

    def stats(self) -> dict[str, Any]:
        """Return index readiness and chunk count."""
        collection = self._ensure_index()
        return {
            "pdf_exists": self.pdf_path.exists() and self.pdf_path.stat().st_size > 0,
            "chunk_count": collection.count() if collection else 0,
            "collection": COLLECTION_NAME,
        }


_default_rag: HospitalRAG | None = None


def get_rag() -> HospitalRAG:
    """Return a shared HospitalRAG instance."""
    global _default_rag
    if _default_rag is None:
        _default_rag = HospitalRAG()
    return _default_rag


def retrieve_hospital_context(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """Convenience wrapper to retrieve hospital knowledge chunks."""
    return get_rag().retrieve(query, top_k=top_k)
