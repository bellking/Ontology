from __future__ import annotations

from pathlib import Path

from techdoc_wiki.models import RawDocument


SUPPORTED_EXTENSIONS = {".txt", ".md"}


def load_documents(raw_dir: Path = Path("data/techdocs/raw")) -> list[RawDocument]:
    """샘플 원천 문서 폴더를 읽어 RawDocument 목록으로 변환한다.

    실제 프로젝트에서는 이 위치에 게시판 API, NAS crawler, OCR/PDF/Word/PPT parser가
    연결된다. 이번 샘플은 추출된 텍스트 파일을 공통 RawDocument로 맞추는 데 집중한다.
    """
    docs: list[RawDocument] = []
    for path in sorted(raw_dir.iterdir()):
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS or path.name == "README.md":
            continue
        text = path.read_text(encoding="utf-8")
        metadata, body = _parse_metadata(text, path)
        docs.append(
            RawDocument(
                source_id=metadata.get("source_id", path.stem),
                source_type=metadata.get("source_type", "nas"),
                title=metadata.get("title", path.stem),
                format=metadata.get("format", path.suffix.lstrip(".").upper()),
                path=metadata.get("path", str(path)),
                text=body.strip(),
                metadata=metadata,
            )
        )
    return docs


def _parse_metadata(text: str, path: Path) -> tuple[dict[str, str], str]:
    """간단한 key:value 또는 markdown frontmatter 메타데이터를 파싱한다."""
    lines = text.splitlines()
    metadata: dict[str, str] = {}
    body_start = 0

    if lines and lines[0].strip() == "---":
        for idx, line in enumerate(lines[1:], start=1):
            if line.strip() == "---":
                body_start = idx + 1
                break
            _read_key_value(line, metadata)
        return metadata, "\n".join(lines[body_start:])

    for idx, line in enumerate(lines):
        if not line.strip():
            body_start = idx + 1
            break
        if ":" not in line:
            body_start = idx
            break
        _read_key_value(line, metadata)
    if "format" not in metadata:
        metadata["format"] = path.suffix.lstrip(".").upper()
    return metadata, "\n".join(lines[body_start:])


def _read_key_value(line: str, metadata: dict[str, str]) -> None:
    if ":" not in line:
        return
    key, value = line.split(":", 1)
    metadata[key.strip()] = value.strip()
