from __future__ import annotations

from techdoc_wiki.models import NormalizedDocument


def search_documents(docs: list[NormalizedDocument], query: str) -> list[NormalizedDocument]:
    """정규화된 문서를 제목/본문/표준용어 기준으로 단순 검색한다."""
    query = query.strip().lower()
    if not query:
        return docs
    results: list[NormalizedDocument] = []
    for doc in docs:
        haystack = " ".join(
            [
                doc.title,
                doc.original_text,
                doc.normalized_text,
                " ".join(match.canonical_term for match in doc.term_matches),
                " ".join(match.matched_text for match in doc.term_matches),
            ]
        ).lower()
        if query in haystack:
            results.append(doc)
    return results


def document_rows(docs: list[NormalizedDocument]) -> list[dict[str, object]]:
    """Streamlit dataframe과 export에 사용할 row 목록을 만든다."""
    rows: list[dict[str, object]] = []
    for doc in docs:
        rows.append(
            {
                "source_id": doc.source_id,
                "source_type": doc.source_type,
                "format": doc.format,
                "title": doc.title,
                "standard_terms": ", ".join(match.canonical_term for match in doc.term_matches),
                "term_count": sum(match.count for match in doc.term_matches),
                "summary": doc.summary,
                "path": doc.path,
            }
        )
    return rows


def term_rows(docs: list[NormalizedDocument]) -> list[dict[str, object]]:
    """문서별 표준용어 매칭 결과를 row로 펼친다."""
    rows: list[dict[str, object]] = []
    for doc in docs:
        for match in doc.term_matches:
            rows.append(
                {
                    "source_id": doc.source_id,
                    "title": doc.title,
                    "canonical_term": match.canonical_term,
                    "matched_text": match.matched_text,
                    "term_type": match.term_type,
                    "domain": match.domain,
                    "count": match.count,
                }
            )
    return rows
