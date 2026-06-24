from __future__ import annotations

import json
from pathlib import Path

from techdoc_wiki.models import NormalizedDocument


def export_jsonl(docs: list[NormalizedDocument], output_path: Path = Path("data/techdocs/processed/normalized_docs.jsonl")) -> Path:
    """향후 통합문서관리/온톨로지/RAG index로 넘길 수 있는 JSONL을 생성한다."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for doc in docs:
            handle.write(json.dumps(_to_record(doc), ensure_ascii=False) + "\n")
    return output_path


def _to_record(doc: NormalizedDocument) -> dict[str, object]:
    return {
        "source_id": doc.source_id,
        "source_type": doc.source_type,
        "title": doc.title,
        "format": doc.format,
        "path": doc.path,
        "original_text": doc.original_text,
        "normalized_text": doc.normalized_text,
        "summary": doc.summary,
        "standard_terms": [
            {
                "canonical_term": match.canonical_term,
                "matched_text": match.matched_text,
                "term_type": match.term_type,
                "domain": match.domain,
                "count": match.count,
            }
            for match in doc.term_matches
        ],
        "metadata": doc.metadata,
        "future_integration": {
            "document_management_key": doc.source_id,
            "ontology_candidate_node": "TechnicalDocument",
            "rag_chunk_ready": True,
        },
    }
