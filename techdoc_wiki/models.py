from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class StandardTerm:
    """사람과 AI가 함께 사용할 표준용어 사전의 한 항목."""

    canonical_term: str
    term_type: str
    definition: str
    synonyms: tuple[str, ...]
    domain: str
    owner: str
    status: str


@dataclass(frozen=True)
class RawDocument:
    """게시판/NAS/첨부에서 수집된 원천 문서."""

    source_id: str
    source_type: str
    title: str
    format: str
    path: str
    text: str
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class TermMatch:
    """문서에서 발견된 동의어와 연결된 표준용어."""

    canonical_term: str
    matched_text: str
    term_type: str
    domain: str
    count: int


@dataclass(frozen=True)
class NormalizedDocument:
    """필터와 표준용어 매핑을 거쳐 AI/사람이 읽기 쉬운 형태로 변환된 문서."""

    source_id: str
    source_type: str
    title: str
    format: str
    path: str
    original_text: str
    normalized_text: str
    summary: str
    term_matches: tuple[TermMatch, ...]
    metadata: dict[str, str] = field(default_factory=dict)
