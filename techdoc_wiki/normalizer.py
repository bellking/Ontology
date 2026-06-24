from __future__ import annotations

import re

from techdoc_wiki.models import NormalizedDocument, RawDocument, StandardTerm, TermMatch


WHITESPACE_PATTERN = re.compile(r"\s+")


def normalize_documents(docs: list[RawDocument], terms: list[StandardTerm]) -> list[NormalizedDocument]:
    """원천 문서 목록을 표준용어가 반영된 NormalizedDocument로 변환한다."""
    return [normalize_document(doc, terms) for doc in docs]


def normalize_document(doc: RawDocument, terms: list[StandardTerm]) -> NormalizedDocument:
    """문서 하나를 정제하고 동의어를 표준용어로 표시한다."""
    cleaned = _clean_text(doc.text)
    normalized_text = cleaned
    matches: list[TermMatch] = []

    for term in terms:
        matched_texts = _find_term_mentions(cleaned, term)
        if not matched_texts:
            continue
        total_count = sum(count for _text, count in matched_texts)
        for matched_text, _count in matched_texts:
            normalized_text = _replace_case_insensitive(
                normalized_text,
                matched_text,
                f"{term.canonical_term}",
            )
        matches.append(
            TermMatch(
                canonical_term=term.canonical_term,
                matched_text=", ".join(text for text, _count in matched_texts),
                term_type=term.term_type,
                domain=term.domain,
                count=total_count,
            )
        )

    return NormalizedDocument(
        source_id=doc.source_id,
        source_type=doc.source_type,
        title=doc.title,
        format=doc.format,
        path=doc.path,
        original_text=cleaned,
        normalized_text=normalized_text,
        summary=_summarize(cleaned, matches),
        term_matches=tuple(sorted(matches, key=lambda item: item.canonical_term)),
        metadata=doc.metadata,
    )


def _clean_text(text: str) -> str:
    """문서 format별 parser가 만든 텍스트를 후처리하는 공통 필터."""
    text = text.replace("\ufeff", " ")
    text = text.replace("\u200b", " ")
    text = WHITESPACE_PATTERN.sub(" ", text)
    return text.strip()


def _find_term_mentions(text: str, term: StandardTerm) -> list[tuple[str, int]]:
    candidates = (term.canonical_term, *term.synonyms)
    found: list[tuple[str, int]] = []
    for candidate in candidates:
        count = len(re.findall(re.escape(candidate), text, flags=re.IGNORECASE))
        if count:
            found.append((candidate, count))
    return found


def _replace_case_insensitive(text: str, source: str, target: str) -> str:
    return re.sub(re.escape(source), target, text, flags=re.IGNORECASE)


def _summarize(text: str, matches: list[TermMatch]) -> str:
    """LLM 없이도 화면에서 빠르게 볼 수 있는 추출 요약을 만든다."""
    first_sentence = re.split(r"(?<=[.!?。])\s+", text)[0][:220]
    terms = ", ".join(match.canonical_term for match in matches[:6])
    if terms:
        return f"{first_sentence} / 표준용어: {terms}"
    return first_sentence
