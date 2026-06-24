from __future__ import annotations

from pathlib import Path

from techdoc_wiki.export import export_jsonl
from techdoc_wiki.loader import load_documents
from techdoc_wiki.models import NormalizedDocument
from techdoc_wiki.normalizer import normalize_documents
from techdoc_wiki.terms import load_standard_terms


def build_wiki_docs(
    raw_dir: Path = Path("data/techdocs/raw"),
    terms_path: Path = Path("configs/techdoc_wiki/standard_terms.csv"),
) -> list[NormalizedDocument]:
    """원천 문서와 표준용어 사전을 읽어 LLM Wiki용 문서 목록을 만든다."""
    docs = load_documents(raw_dir)
    terms = load_standard_terms(terms_path)
    return normalize_documents(docs, terms)


def export_wiki_docs(output_path: Path = Path("data/techdocs/processed/normalized_docs.jsonl")) -> Path:
    docs = build_wiki_docs()
    return export_jsonl(docs, output_path)
