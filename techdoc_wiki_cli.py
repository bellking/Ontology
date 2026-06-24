from __future__ import annotations

"""TechDoc LLM Wiki 변환 CLI."""

import argparse
from pathlib import Path

from techdoc_wiki.pipeline import build_wiki_docs, export_wiki_docs
from techdoc_wiki.search import document_rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Build normalized technical document wiki data.")
    parser.add_argument("command", choices=("preview", "export"), nargs="?", default="preview")
    parser.add_argument("--output", default="data/techdocs/processed/normalized_docs.jsonl")
    args = parser.parse_args()

    if args.command == "export":
        output = export_wiki_docs(Path(args.output))
        print(f"Exported normalized tech docs to {output}")
        return

    docs = build_wiki_docs()
    for row in document_rows(docs):
        print(f"[{row['source_id']}] {row['title']} :: {row['standard_terms']}")


if __name__ == "__main__":
    main()
