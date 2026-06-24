from __future__ import annotations

import csv
from pathlib import Path

from techdoc_wiki.models import StandardTerm


def load_standard_terms(path: Path = Path("configs/techdoc_wiki/standard_terms.csv")) -> list[StandardTerm]:
    """CSV 표준용어 사전을 읽는다."""
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        terms: list[StandardTerm] = []
        for row in reader:
            terms.append(
                StandardTerm(
                    canonical_term=row["canonical_term"],
                    term_type=row["term_type"],
                    definition=row["definition"],
                    synonyms=tuple(part.strip() for part in row["synonyms"].split("|") if part.strip()),
                    domain=row["domain"],
                    owner=row["owner"],
                    status=row["status"],
                )
            )
    return terms


def save_standard_terms(terms: list[StandardTerm], path: Path = Path("configs/techdoc_wiki/standard_terms.csv")) -> None:
    """Streamlit 화면에서 수정한 표준용어 사전을 CSV로 저장한다."""
    fieldnames = ["canonical_term", "term_type", "definition", "synonyms", "domain", "owner", "status"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for term in terms:
            writer.writerow(
                {
                    "canonical_term": term.canonical_term,
                    "term_type": term.term_type,
                    "definition": term.definition,
                    "synonyms": "|".join(term.synonyms),
                    "domain": term.domain,
                    "owner": term.owner,
                    "status": term.status,
                }
            )
